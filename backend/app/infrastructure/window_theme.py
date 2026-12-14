"""Window colours for the theme (ADR 0028): whether Windows apps are dark, and the title bar's
dark mode. main.py applies them to the pywebview window."""

import ctypes
import logging
import winreg
from ctypes import wintypes

from app.domain.settings import Theme

log = logging.getLogger(__name__)

_PERSONALIZE = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
# DWMWA_USE_IMMERSIVE_DARK_MODE: documented from Windows 11 build 22000. Where it is not
# supported the call fails and the title bar stays light.
_DARK_MODE = 20


def system_is_dark() -> bool:
    """Windows' "app mode" (the same value pywebview reads); light when it can't be read."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _PERSONALIZE) as key:
            return bool(winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0)
    except OSError:
        log.info("could not read Windows' app mode; using light", exc_info=True)
        return False


def is_dark(theme: Theme) -> bool:
    return system_is_dark() if theme is Theme.SYSTEM else theme is Theme.DARK


def set_title_bar(hwnd: int, dark: bool) -> None:
    """Never raises: a title bar in the wrong colour must not stop the app."""
    value = wintypes.BOOL(dark)
    try:
        set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
        set_attribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
        set_attribute.restype = ctypes.c_long
        result = set_attribute(hwnd, _DARK_MODE, ctypes.byref(value), ctypes.sizeof(value))
    except (OSError, AttributeError):
        log.warning("could not set the title bar", exc_info=True)
        return
    if result:
        log.warning("could not set the title bar to dark=%s: 0x%08X", dark, result & 0xFFFFFFFF)
