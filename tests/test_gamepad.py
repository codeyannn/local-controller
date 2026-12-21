"""Unit tests for VirtualController using a lightweight mock vgamepad module."""

from __future__ import annotations

import asyncio
import unittest
from types import SimpleNamespace

from aiohttp.test_utils import TestClient, TestServer

from gamepad import VirtualController
from server import create_app


class FakePad:
    def __init__(self, kind: str) -> None:
        self.kind = kind
        self.pressed: set[str] = set()
        self.special_pressed: set[str] = set()
        self.dpad: str | None = None
        self.left_stick: tuple[float, float] = (0.0, 0.0)
        self.right_stick: tuple[float, float] = (0.0, 0.0)
        self.left_trigger: float = 0.0
        self.right_trigger: float = 0.0
        self.updates: int = 0

    def reset(self) -> None:
        self.pressed.clear()
        self.special_pressed.clear()
        self.dpad = None
        self.left_stick = (0.0, 0.0)
        self.right_stick = (0.0, 0.0)
        self.left_trigger = 0.0
        self.right_trigger = 0.0

    def press_button(self, button: str) -> None:
        self.pressed.add(button)

    def press_special_button(self, special_button: str) -> None:
        self.special_pressed.add(special_button)

    def directional_pad(self, direction: str) -> None:
        self.dpad = direction

    def left_joystick_float(self, x_value_float: float, y_value_float: float) -> None:
        self.left_stick = (x_value_float, y_value_float)

    def right_joystick_float(self, x_value_float: float, y_value_float: float) -> None:
        self.right_stick = (x_value_float, y_value_float)

    def left_trigger_float(self, value_float: float) -> None:
        self.left_trigger = value_float

    def right_trigger_float(self, value_float: float) -> None:
        self.right_trigger = value_float

    def update(self) -> None:
        self.updates += 1


def make_fake_vg() -> SimpleNamespace:
    created: list[FakePad] = []

    def make_ds4() -> FakePad:
        pad = FakePad("ds4")
        created.append(pad)
        return pad

    def make_xbox() -> FakePad:
        pad = FakePad("xbox")
        created.append(pad)
        return pad

    return SimpleNamespace(
        created=created,
        VDS4Gamepad=make_ds4,
        VX360Gamepad=make_xbox,
        DS4_BUTTONS=SimpleNamespace(
            DS4_BUTTON_CROSS="DS4_CROSS",
            DS4_BUTTON_CIRCLE="DS4_CIRCLE",
            DS4_BUTTON_SQUARE="DS4_SQUARE",
            DS4_BUTTON_TRIANGLE="DS4_TRIANGLE",
            DS4_BUTTON_SHOULDER_LEFT="DS4_L1",
            DS4_BUTTON_SHOULDER_RIGHT="DS4_R1",
            DS4_BUTTON_TRIGGER_LEFT="DS4_L2",
            DS4_BUTTON_TRIGGER_RIGHT="DS4_R2",
            DS4_BUTTON_SHARE="DS4_SHARE",
            DS4_BUTTON_OPTIONS="DS4_OPTIONS",
            DS4_BUTTON_THUMB_LEFT="DS4_L3",
            DS4_BUTTON_THUMB_RIGHT="DS4_R3",
        ),
        DS4_SPECIAL_BUTTONS=SimpleNamespace(DS4_SPECIAL_BUTTON_PS="DS4_PS"),
        DS4_DPAD_DIRECTIONS=SimpleNamespace(
            DS4_BUTTON_DPAD_NONE="NONE",
            DS4_BUTTON_DPAD_NORTH="N",
            DS4_BUTTON_DPAD_NORTHEAST="NE",
            DS4_BUTTON_DPAD_EAST="E",
            DS4_BUTTON_DPAD_SOUTHEAST="SE",
            DS4_BUTTON_DPAD_SOUTH="S",
            DS4_BUTTON_DPAD_SOUTHWEST="SW",
            DS4_BUTTON_DPAD_WEST="W",
            DS4_BUTTON_DPAD_NORTHWEST="NW",
        ),
        XUSB_BUTTON=SimpleNamespace(
            XUSB_GAMEPAD_A="X_A",
            XUSB_GAMEPAD_B="X_B",
            XUSB_GAMEPAD_X="X_X",
            XUSB_GAMEPAD_Y="X_Y",
            XUSB_GAMEPAD_LEFT_SHOULDER="X_LB",
            XUSB_GAMEPAD_RIGHT_SHOULDER="X_RB",
            XUSB_GAMEPAD_BACK="X_BACK",
            XUSB_GAMEPAD_START="X_START",
            XUSB_GAMEPAD_GUIDE="X_GUIDE",
            XUSB_GAMEPAD_LEFT_THUMB="X_L3",
            XUSB_GAMEPAD_RIGHT_THUMB="X_R3",
            XUSB_GAMEPAD_DPAD_UP="X_UP",
            XUSB_GAMEPAD_DPAD_DOWN="X_DOWN",
            XUSB_GAMEPAD_DPAD_LEFT="X_LEFT",
            XUSB_GAMEPAD_DPAD_RIGHT="X_RIGHT",
        ),
    )


class VirtualControllerTests(unittest.TestCase):
    def test_ds4_buttons_dpad_and_axes(self) -> None:
        vg = make_fake_vg()
        ctrl = VirtualController(mode="ds4", vg_module=vg)
        pad = vg.created[-1]

        ctrl.apply_state(
            {
                "buttons": ["cross", "r1", "ps", "down", "right", "r2"],
                "axes": {"lx": 0.5, "ly": -0.75, "rx": 2.5, "ry": -9.0},
            }
        )

        self.assertEqual(pad.pressed, {"DS4_CROSS", "DS4_R1", "DS4_R2"})
        self.assertEqual(pad.special_pressed, {"DS4_PS"})
        self.assertEqual(pad.dpad, "SE")
        self.assertEqual(pad.left_stick, (0.5, -0.75))
        self.assertEqual(pad.right_stick, (1.0, -1.0))  # clamped
        self.assertEqual(pad.right_trigger, 1.0)
        self.assertEqual(pad.left_trigger, 0.0)
        self.assertEqual(pad.updates, 1)

    def test_ds4_opposing_dpad_cancels_out(self) -> None:
        vg = make_fake_vg()
        ctrl = VirtualController(mode="ds4", vg_module=vg)
        pad = vg.created[-1]

        ctrl.apply_state({"buttons": ["up", "down", "left"]})
        self.assertEqual(pad.dpad, "W")

    def test_xbox_mode_inverts_y_axis_and_maps_buttons(self) -> None:
        vg = make_fake_vg()
        ctrl = VirtualController(mode="ds4", vg_module=vg)
        old_pad = vg.created[-1]

        ctrl.switch_mode("xbox")
        self.assertEqual(ctrl.mode, "xbox")
        self.assertEqual(old_pad.updates, 1)  # reset pushed before swap

        pad = vg.created[-1]
        ctrl.apply_state(
            {
                "buttons": ["cross", "triangle", "up"],
                "axes": {"lx": -0.25, "ly": 0.8, "rx": 0.1, "ry": -0.6},
                "triggers": {"l2": 0.7, "r2": 1.5},
            }
        )

        self.assertEqual(pad.pressed, {"X_A", "X_Y", "X_UP"})
        self.assertEqual(pad.left_stick, (-0.25, -0.8))
        self.assertEqual(pad.right_stick, (0.1, 0.6))
        self.assertEqual(pad.left_trigger, 0.7)
        self.assertEqual(pad.right_trigger, 1.0)

    def test_invalid_inputs_are_sanitized(self) -> None:
        vg = make_fake_vg()
        ctrl = VirtualController(mode="ds4", vg_module=vg)
        pad = vg.created[-1]

        ctrl.apply_state(
            {
                "buttons": ["unknown_btn"],
                "axes": {"lx": "bad", "ly": float("nan")},
                "triggers": {"l2": -3.0, "r2": "oops"},
            }
        )
        self.assertEqual(pad.pressed, set())
        self.assertEqual(pad.left_stick, (0.0, 0.0))
        self.assertEqual(pad.left_trigger, 0.0)
        self.assertEqual(pad.right_trigger, 0.0)


class ServerIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_http_and_websocket_flow(self) -> None:
        vg = make_fake_vg()
        ctrl = VirtualController(mode="ds4", vg_module=vg)
        app = create_app(ctrl)

        async with TestClient(TestServer(app)) as client:
            resp = await client.get("/")
            self.assertEqual(resp.status, 200)
            body = await resp.text()
            self.assertIn("PS Local Controller", body)

            async with client.ws_connect("/ws") as ws:
                ready = await ws.receive_json()
                self.assertEqual(ready, {"type": "ready", "mode": "ds4", "slot": 1, "max_players": 1})

                await ws.send_json({"type": "ping", "t": 42})
                pong = await ws.receive_json()
                self.assertEqual(pong, {"type": "pong", "t": 42})

                await ws.send_json({"type": "state", "buttons": ["cross", "l1"], "axes": {"lx": 0.5, "ly": -0.5}})
                await ws.send_json({"type": "mode", "mode": "xbox"})
                switched = await ws.receive_json()
                self.assertEqual(switched, {"type": "mode", "mode": "xbox"})
                self.assertEqual(ctrl.mode, "xbox")

                await ws.send_json({"type": "state", "buttons": ["triangle"]})
                await asyncio.sleep(0.02)
                self.assertIn("X_Y", vg.created[-1].pressed)

            # After WS closes, controller must reset so no button stays stuck.
            await asyncio.sleep(0.02)
            self.assertEqual(vg.created[-1].pressed, set())

    async def test_two_player_mode_and_slot_swap(self) -> None:
        vg = make_fake_vg()
        ctrl1 = VirtualController(mode="ds4", vg_module=vg)
        app = create_app(ctrl1, controller_factory=lambda m: VirtualController(mode=m, vg_module=vg))

        async with TestClient(TestServer(app)) as client:
            async with client.ws_connect("/ws") as ws1:
                ready1 = await ws1.receive_json()
                self.assertEqual(ready1["slot"], 1)
                self.assertEqual(ready1["max_players"], 1)

                # Switch to 2P mode from P1.
                await ws1.send_json({"type": "players", "max_players": 2})
                cfg1 = await ws1.receive_json()
                self.assertEqual(cfg1, {"type": "config", "slot": 1, "max_players": 2, "mode": "ds4"})

                # Second phone connects and automatically gets P2.
                async with client.ws_connect("/ws") as ws2:
                    ready2 = await ws2.receive_json()
                    self.assertEqual(ready2, {"type": "ready", "mode": "ds4", "slot": 2, "max_players": 2})
                    self.assertEqual(len(vg.created), 2)

                    pad1, pad2 = vg.created[0], vg.created[1]
                    await ws1.send_json({"type": "state", "buttons": ["cross"]})
                    await ws2.send_json({"type": "state", "buttons": ["circle"]})
                    await asyncio.sleep(0.02)
                    self.assertEqual(pad1.pressed, {"DS4_CROSS"})
                    self.assertEqual(pad2.pressed, {"DS4_CIRCLE"})

                    # Swap P1 <-> P2 live.
                    await ws1.send_json({"type": "slot", "slot": 2})
                    swapped1 = await ws1.receive_json()
                    swapped2 = await ws2.receive_json()
                    self.assertEqual(swapped1["slot"], 2)
                    self.assertEqual(swapped2["slot"], 1)

                    await ws1.send_json({"type": "state", "buttons": ["triangle"]})
                    await ws2.send_json({"type": "state", "buttons": ["square"]})
                    await asyncio.sleep(0.02)
                    self.assertEqual(pad2.pressed, {"DS4_TRIANGLE"})
                    self.assertEqual(pad1.pressed, {"DS4_SQUARE"})

                    # Switch back to 1P mode: disconnects P2 and resets pad2 cleanly.
                    await ws2.send_json({"type": "players", "max_players": 1})
                    back1 = await ws2.receive_json()
                    self.assertEqual(back1["max_players"], 1)
                    await asyncio.sleep(0.02)
                    self.assertEqual(pad2.pressed, set())

    async def test_pin_auth_and_rate_limit(self) -> None:
        vg = make_fake_vg()
        ctrl = VirtualController(mode="ds4", vg_module=vg)
        app = create_app(ctrl, pin="4829")

        async with TestClient(TestServer(app)) as client:
            # Missing PIN is rejected with 4401 (does not count as a failed guess).
            async with client.ws_connect("/ws") as ws:
                msg = await ws.receive()
                self.assertEqual(ws.close_code, 4401)
                self.assertEqual(msg.extra, "PIN required")

            # 5 wrong guesses trigger rate limit on the 6th attempt.
            for _ in range(5):
                async with client.ws_connect("/ws?pin=0000") as ws:
                    await ws.receive()
                    self.assertEqual(ws.close_code, 4401)

            async with client.ws_connect("/ws?pin=4829") as ws:
                await ws.receive()
                self.assertEqual(ws.close_code, 4429)

        # Fresh app instance: valid PIN succeeds immediately.
        app2 = create_app(ctrl, pin="4829")
        async with TestClient(TestServer(app2)) as client:
            async with client.ws_connect("/ws?pin=4829") as ws:
                ready = await ws.receive_json()
                self.assertEqual(ready["type"], "ready")
                self.assertEqual(ready["slot"], 1)


if __name__ == "__main__":
    unittest.main()
