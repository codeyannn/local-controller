"""Virtual PlayStation (DS4) and Xbox 360 gamepad wrapper over ViGEmBus."""

from __future__ import annotations

from typing import Any

VALID_MODES = ("ds4", "xbox")

# Canonical button names sent by the web controller client.
DPAD_KEYS = ("up", "down", "left", "right")


def _clamp(value: Any, low: float, high: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return 0.0
    if num != num:  # NaN guard
        return 0.0
    return max(low, min(high, num))


class VirtualController:
    """Manages a single ViGEmBus virtual controller with live DS4/Xbox switching."""

    def __init__(self, mode: str = "ds4", vg_module: Any = None) -> None:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode: {mode!r}. Expected one of {VALID_MODES}.")
        if vg_module is None:
            import vgamepad as vg_module  # Lazy import allows unit tests without ViGEmBus driver.
        self._vg = vg_module
        self._mode: str = ""
        self._pad: Any = None
        self._ds4_buttons = {
            "cross": self._vg.DS4_BUTTONS.DS4_BUTTON_CROSS,
            "circle": self._vg.DS4_BUTTONS.DS4_BUTTON_CIRCLE,
            "square": self._vg.DS4_BUTTONS.DS4_BUTTON_SQUARE,
            "triangle": self._vg.DS4_BUTTONS.DS4_BUTTON_TRIANGLE,
            "l1": self._vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_LEFT,
            "r1": self._vg.DS4_BUTTONS.DS4_BUTTON_SHOULDER_RIGHT,
            "l2": self._vg.DS4_BUTTONS.DS4_BUTTON_TRIGGER_LEFT,
            "r2": self._vg.DS4_BUTTONS.DS4_BUTTON_TRIGGER_RIGHT,
            "share": self._vg.DS4_BUTTONS.DS4_BUTTON_SHARE,
            "options": self._vg.DS4_BUTTONS.DS4_BUTTON_OPTIONS,
            "l3": self._vg.DS4_BUTTONS.DS4_BUTTON_THUMB_LEFT,
            "r3": self._vg.DS4_BUTTONS.DS4_BUTTON_THUMB_RIGHT,
        }
        self._ds4_special = {
            "ps": self._vg.DS4_SPECIAL_BUTTONS.DS4_SPECIAL_BUTTON_PS,
        }
        dpad = self._vg.DS4_DPAD_DIRECTIONS
        self._ds4_dpad = {
            (False, False, False, False): dpad.DS4_BUTTON_DPAD_NONE,
            (True, False, False, False): dpad.DS4_BUTTON_DPAD_NORTH,
            (True, False, False, True): dpad.DS4_BUTTON_DPAD_NORTHEAST,
            (False, False, False, True): dpad.DS4_BUTTON_DPAD_EAST,
            (False, True, False, True): dpad.DS4_BUTTON_DPAD_SOUTHEAST,
            (False, True, False, False): dpad.DS4_BUTTON_DPAD_SOUTH,
            (False, True, True, False): dpad.DS4_BUTTON_DPAD_SOUTHWEST,
            (False, False, True, False): dpad.DS4_BUTTON_DPAD_WEST,
            (True, False, True, False): dpad.DS4_BUTTON_DPAD_NORTHWEST,
        }
        self._xbox_buttons = {
            "cross": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_A,
            "circle": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_B,
            "square": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_X,
            "triangle": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_Y,
            "l1": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_SHOULDER,
            "r1": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_SHOULDER,
            "share": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_BACK,
            "options": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_START,
            "ps": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_GUIDE,
            "l3": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_LEFT_THUMB,
            "r3": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_RIGHT_THUMB,
            "up": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_UP,
            "down": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_DOWN,
            "left": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_LEFT,
            "right": self._vg.XUSB_BUTTON.XUSB_GAMEPAD_DPAD_RIGHT,
        }
        self.switch_mode(mode)

    @property
    def mode(self) -> str:
        return self._mode

    def switch_mode(self, mode: str) -> str:
        if mode not in VALID_MODES:
            raise ValueError(f"Unsupported mode: {mode!r}. Expected one of {VALID_MODES}.")
        if mode == self._mode and self._pad is not None:
            return self._mode
        if self._pad is not None:
            self.reset()
            self._pad = None
        self._pad = self._vg.VDS4Gamepad() if mode == "ds4" else self._vg.VX360Gamepad()
        self._mode = mode
        return self._mode

    def reset(self) -> None:
        if self._pad is None:
            return
        self._pad.reset()
        self._pad.update()

    def close(self) -> None:
        """Reset and unplug this virtual controller from ViGEmBus."""
        if self._pad is None:
            return
        self.reset()
        self._pad = None

    def apply_state(self, state: dict[str, Any]) -> None:
        """Apply a complete controller snapshot from the client and push one HID report."""
        if self._pad is None or not isinstance(state, dict):
            return

        raw_buttons = state.get("buttons", ())
        pressed = set(raw_buttons) if isinstance(raw_buttons, (list, set, tuple)) else set()
        axes = state.get("axes") if isinstance(state.get("axes"), dict) else {}
        triggers = state.get("triggers") if isinstance(state.get("triggers"), dict) else {}

        # Screen coordinates from client: lx/rx in [-1, 1] (right=+), ly/ry in [-1, 1] (down=+).
        lx = _clamp(axes.get("lx", 0.0), -1.0, 1.0)
        ly = _clamp(axes.get("ly", 0.0), -1.0, 1.0)
        rx = _clamp(axes.get("rx", 0.0), -1.0, 1.0)
        ry = _clamp(axes.get("ry", 0.0), -1.0, 1.0)

        l2 = _clamp(triggers.get("l2", 1.0 if "l2" in pressed else 0.0), 0.0, 1.0)
        r2 = _clamp(triggers.get("r2", 1.0 if "r2" in pressed else 0.0), 0.0, 1.0)

        self._pad.reset()

        if self._mode == "ds4":
            for name, btn in self._ds4_buttons.items():
                if name in pressed:
                    self._pad.press_button(button=btn)
            for name, btn in self._ds4_special.items():
                if name in pressed:
                    self._pad.press_special_button(special_button=btn)

            # Cancel opposing D-Pad directions so invalid combos never happen.
            up = "up" in pressed and "down" not in pressed
            down = "down" in pressed and "up" not in pressed
            left = "left" in pressed and "right" not in pressed
            right = "right" in pressed and "left" not in pressed
            self._pad.directional_pad(direction=self._ds4_dpad[(up, down, left, right)])

            # VDS4Gamepad maps y=+1.0 to down (0xFF), matching browser screen Y-axis directly.
            self._pad.left_joystick_float(x_value_float=lx, y_value_float=ly)
            self._pad.right_joystick_float(x_value_float=rx, y_value_float=ry)
        else:
            for name, btn in self._xbox_buttons.items():
                if name in pressed:
                    self._pad.press_button(button=btn)

            # VX360Gamepad maps y=+1.0 to up, so invert browser screen Y-axis.
            self._pad.left_joystick_float(x_value_float=lx, y_value_float=-ly)
            self._pad.right_joystick_float(x_value_float=rx, y_value_float=-ry)

        self._pad.left_trigger_float(value_float=l2)
        self._pad.right_trigger_float(value_float=r2)
        self._pad.update()
