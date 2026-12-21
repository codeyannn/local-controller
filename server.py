"""Local HTTP + WebSocket server for the Android PlayStation Controller PWA."""

from __future__ import annotations

import argparse
import json
import secrets
import socket
import sys
import time
from collections.abc import Callable
from pathlib import Path

from aiohttp import WSMsgType, web

from gamepad import VALID_MODES, VirtualController

STATIC_DIR = Path(__file__).resolve().parent / "static"


def get_local_ipv4_addresses() -> list[str]:
    """Return non-loopback IPv4 addresses on this machine for easy USB/LAN access."""
    ips: set[str] = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127."):
                ips.add(ip)
    except OSError:
        pass
    return sorted(ips)


def create_app(
    controller: VirtualController,
    *,
    controller_factory: Callable[[str], VirtualController] | None = None,
    initial_max_players: int = 1,
    pin: str | None = None,
    debug: bool = False,
) -> web.Application:
    app = web.Application()
    factory = controller_factory or (lambda m: VirtualController(mode=m))
    max_players = 2 if initial_max_players == 2 else 1
    default_mode = controller.mode
    failed_attempts: dict[str, list[float]] = {}
    max_pin_failures = 5
    pin_window_sec = 60.0

    # Slot 1 is always pre-initialized; Slot 2 is created lazily when 2P mode is used.
    controllers: dict[int, VirtualController | None] = {1: controller, 2: None}
    sockets: dict[int, web.WebSocketResponse | None] = {1: None, 2: None}
    ws_to_slot: dict[web.WebSocketResponse, int] = {}

    def get_or_create_controller(slot: int) -> VirtualController:
        ctrl = controllers[slot]
        if ctrl is None:
            ctrl = factory(default_mode)
            controllers[slot] = ctrl
        return ctrl

    async def broadcast_config() -> None:
        for slot, sock in list(sockets.items()):
            if sock is not None and not sock.closed:
                ctrl = controllers[slot]
                mode = ctrl.mode if ctrl is not None else default_mode
                await sock.send_json({"type": "config", "slot": slot, "max_players": max_players, "mode": mode})

    async def disable_slot_two() -> None:
        p2_ws = sockets[2]
        sockets[2] = None
        if p2_ws is not None:
            ws_to_slot.pop(p2_ws, None)
            if not p2_ws.closed:
                await p2_ws.close(code=1000, message=b"Switched to 1P mode")
        if controllers[2] is not None:
            controllers[2].close()
            controllers[2] = None

    async def index(_: web.Request) -> web.FileResponse:
        return web.FileResponse(STATIC_DIR / "index.html")

    async def ws_handler(request: web.Request) -> web.WebSocketResponse:
        nonlocal max_players
        ws = web.WebSocketResponse(heartbeat=15.0)
        await ws.prepare(request)

        if pin:
            client_ip = request.remote or "unknown"
            now = time.monotonic()
            recent = [t for t in failed_attempts.get(client_ip, []) if now - t < pin_window_sec]
            if len(recent) >= max_pin_failures:
                failed_attempts[client_ip] = recent
                await ws.close(code=4429, message=b"Too many failed PIN attempts")
                return ws

            provided = request.query.get("pin", "")
            if not secrets.compare_digest(provided, pin):
                if provided:
                    recent.append(now)
                    failed_attempts[client_ip] = recent
                reason = b"Invalid PIN" if provided else b"PIN required"
                await ws.close(code=4401, message=reason)
                return ws
            failed_attempts.pop(client_ip, None)

        # Auto-assign slot: P1 if free or in 1P mode, else P2 if available.
        if max_players == 1:
            slot = 1
        elif sockets[1] is None or sockets[1].closed:
            slot = 1
        else:
            slot = 2

        prev_ws = sockets[slot]
        if prev_ws is not None:
            ws_to_slot.pop(prev_ws, None)
            if not prev_ws.closed:
                await prev_ws.close(code=1000, message=b"Replaced by new controller")
        sockets[slot] = ws
        ws_to_slot[ws] = slot
        ctrl = get_or_create_controller(slot)

        if debug:
            print(f"[WS] P{slot} connected from {request.remote} (mode={ctrl.mode}, max_players={max_players})")
        await ws.send_json({"type": "ready", "mode": ctrl.mode, "slot": slot, "max_players": max_players})

        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                cur_slot = ws_to_slot.get(ws)
                if cur_slot is None:
                    break
                cur_ctrl = get_or_create_controller(cur_slot)

                try:
                    data = json.loads(msg.data)
                except json.JSONDecodeError:
                    continue
                if not isinstance(data, dict):
                    continue

                msg_type = data.get("type")
                if msg_type == "state":
                    if debug:
                        print(f"[P{cur_slot}] mode={cur_ctrl.mode} btns={data.get('buttons')} axes={data.get('axes')}")
                    cur_ctrl.apply_state(data)
                elif msg_type == "ping":
                    await ws.send_json({"type": "pong", "t": data.get("t", 0)})
                elif msg_type == "mode":
                    requested = data.get("mode")
                    if requested in VALID_MODES:
                        active = cur_ctrl.switch_mode(requested)
                        if debug:
                            print(f"[P{cur_slot}] Switched to {active}")
                        await ws.send_json({"type": "mode", "mode": active})
                elif msg_type == "players":
                    req_max = 2 if data.get("max_players") == 2 else 1
                    if req_max != max_players:
                        max_players = req_max
                        if max_players == 1:
                            await disable_slot_two()
                            if cur_slot == 2:
                                break
                        if debug:
                            print(f"[CONFIG] max_players={max_players}")
                        await broadcast_config()
                elif msg_type == "slot" and max_players == 2:
                    target = data.get("slot")
                    if target in (1, 2) and target != cur_slot:
                        cur_ctrl.reset()
                        other_ws = sockets[target]
                        if other_ws is not None and not other_ws.closed:
                            sockets[cur_slot] = other_ws
                            ws_to_slot[other_ws] = cur_slot
                            if controllers[target] is not None:
                                controllers[target].reset()
                        else:
                            sockets[cur_slot] = None
                        sockets[target] = ws
                        ws_to_slot[ws] = target
                        get_or_create_controller(target)
                        # If slot 2 is now empty after moving P2 -> P1, unplug P2 cleanly.
                        if sockets[2] is None and controllers[2] is not None:
                            controllers[2].close()
                            controllers[2] = None
                        if debug:
                            print(f"[SLOT] Moved client P{cur_slot} -> P{target}")
                        await broadcast_config()
        finally:
            final_slot = ws_to_slot.pop(ws, None)
            if final_slot is not None and sockets[final_slot] is ws:
                sockets[final_slot] = None
                if final_slot == 2:
                    if controllers[2] is not None:
                        controllers[2].close()
                        controllers[2] = None
                elif controllers[1] is not None:
                    controllers[1].reset()
                if debug:
                    print(f"[WS] P{final_slot} disconnected")

        return ws

    async def on_shutdown(_: web.Application) -> None:
        await disable_slot_two()
        if controllers[1] is not None:
            controllers[1].reset()

    app.on_shutdown.append(on_shutdown)
    app.router.add_get("/", index)
    app.router.add_get("/ws", ws_handler)
    app.router.add_static("/static", STATIC_DIR, show_index=False)
    return app


def main() -> None:
    parser = argparse.ArgumentParser(description="Local PlayStation Controller Server")
    parser.add_argument("--host", default="0.0.0.0", help="Host interface to bind (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="Port to listen on (default: 8765)")
    parser.add_argument("--mode", choices=VALID_MODES, default="ds4", help="Initial controller mode")
    parser.add_argument("--players", type=int, choices=(1, 2), default=1, help="Initial player mode: 1 or 2")
    parser.add_argument(
        "--pin",
        nargs="?",
        const="auto",
        default=None,
        help="Require a PIN to connect (omit value to auto-generate a random 4-digit PIN)",
    )
    parser.add_argument("--debug", action="store_true", help="Print incoming controller events to console")
    args = parser.parse_args()

    active_pin = f"{secrets.randbelow(10000):04d}" if args.pin == "auto" else args.pin

    try:
        controller = VirtualController(mode=args.mode)
    except Exception as exc:
        print(
            "\n[ERROR] Gagal menginisialisasi virtual gamepad (ViGEmBus).\n"
            f"Detail: {exc}\n"
            "Pastikan driver ViGEmBus sudah terinstall di Windows (jalankan sebagai Administrator):\n"
            r"  .\.venv\Lib\site-packages\vgamepad\win\vigem\install\x64\ViGEmBusSetup_x64.msi"
            "\nAtau download resmi: https://github.com/nefarius/ViGEmBus/releases\n",
            file=sys.stderr,
        )
        sys.exit(1)

    print("=" * 60)
    print(f"PlayStation Controller Server aktif (mode: {controller.mode.upper()}, {args.players}P)")
    if active_pin:
        print(f"PIN Koneksi   : {active_pin}")
    print("Buka salah satu URL berikut di Chrome HP Android:")
    print(f"  - ADB Reverse : http://localhost:{args.port}")
    for ip in get_local_ipv4_addresses():
        print(f"  - USB / LAN   : http://{ip}:{args.port}")
    print("Tekan Ctrl+C untuk berhenti.")
    print("=" * 60)

    try:
        web.run_app(
            create_app(controller, initial_max_players=args.players, pin=active_pin, debug=args.debug),
            host=args.host,
            port=args.port,
            print=None,
        )
    finally:
        controller.close()


if __name__ == "__main__":
    main()
