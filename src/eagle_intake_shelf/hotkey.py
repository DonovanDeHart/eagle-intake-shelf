"""
Global show/hide hotkey.

Best-effort: tries the `keyboard` library first, then a pywin32 RegisterHotKey thread.
If neither is available, the app still works via the tray icon (hotkey is optional).
The callback is invoked from a background thread, so callers must marshal back to the
Qt thread (the app uses a queued signal for this).
"""
from __future__ import annotations

import threading
from typing import Callable, Optional

from .log import get_logger

log = get_logger("hotkey")


class GlobalHotkey:
    def __init__(self, hotkey: str, callback: Callable[[], None]):
        self.hotkey = hotkey
        self.callback = callback
        self._backend: Optional[str] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()

    def start(self) -> bool:
        if self._try_keyboard():
            self._backend = "keyboard"
            log.info("Global hotkey '%s' via keyboard lib", self.hotkey)
            return True
        if self._try_win32():
            self._backend = "win32"
            log.info("Global hotkey '%s' via win32 RegisterHotKey", self.hotkey)
            return True
        log.warning("No global hotkey backend available; use the tray icon.")
        return False

    def stop(self) -> None:
        self._stop.set()
        if self._backend == "keyboard":
            try:
                import keyboard
                keyboard.remove_hotkey(self.hotkey)
            except Exception:
                pass

    # -- backends ------------------------------------------------------------
    def _try_keyboard(self) -> bool:
        try:
            import keyboard
        except Exception:
            return False
        try:
            keyboard.add_hotkey(self.hotkey, self._fire)
            return True
        except Exception as e:
            log.warning("keyboard.add_hotkey failed: %s", e)
            return False

    def _try_win32(self) -> bool:
        try:
            import win32con  # noqa: F401
            import win32gui  # noqa: F401
        except Exception:
            return False
        mods, vk = _parse_hotkey_win32(self.hotkey)
        if vk is None:
            return False
        self._thread = threading.Thread(
            target=self._win32_loop, args=(mods, vk), daemon=True
        )
        self._thread.start()
        return True

    def _win32_loop(self, mods: int, vk: int) -> None:
        import win32con
        import win32gui
        HOTKEY_ID = 1
        if not _register_hotkey(HOTKEY_ID, mods, vk):
            return
        try:
            while not self._stop.is_set():
                rc, msg = _peek_message()
                if msg and msg[1] == win32con.WM_HOTKEY:
                    self._fire()
                self._stop.wait(0.02)
        finally:
            _unregister_hotkey(HOTKEY_ID)

    def _fire(self) -> None:
        try:
            self.callback()
        except Exception as e:  # pragma: no cover
            log.error("Hotkey callback error: %s", e)


def _parse_hotkey_win32(hotkey: str):
    """Translate 'ctrl+alt+e' -> (modifiers, vk). Returns (mods, None) on failure."""
    try:
        import win32con
    except Exception:
        return 0, None
    mod_map = {
        "ctrl": win32con.MOD_CONTROL,
        "control": win32con.MOD_CONTROL,
        "alt": win32con.MOD_ALT,
        "shift": win32con.MOD_SHIFT,
        "win": win32con.MOD_WIN,
    }
    parts = [p.strip().lower() for p in hotkey.split("+") if p.strip()]
    mods = 0
    key = None
    for p in parts:
        if p in mod_map:
            mods |= mod_map[p]
        else:
            key = p
    if not key or len(key) != 1:
        return mods, None
    return mods, ord(key.upper())


# win32 message helpers kept thin and isolated.
def _register_hotkey(hid, mods, vk) -> bool:
    try:
        import win32gui
        return bool(win32gui.RegisterHotKey(None, hid, mods, vk))
    except Exception as e:
        log.warning("RegisterHotKey failed: %s", e)
        return False


def _unregister_hotkey(hid) -> None:
    try:
        import win32gui
        win32gui.UnregisterHotKey(None, hid)
    except Exception:
        pass


def _peek_message():
    try:
        import win32gui
        return True, win32gui.PeekMessage(None, 0, 0, 1)  # PM_REMOVE
    except Exception:
        return False, None
