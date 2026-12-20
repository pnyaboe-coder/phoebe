"""Start-with-Windows switch (per-user, no admin needed)."""
import sys

KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def _command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    import os
    return f'"{sys.executable}" "{os.path.abspath(sys.argv[0])}" --minimized'


def set_autostart(enabled):
    if sys.platform != "win32":
        return False
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, "Phoebe", 0, winreg.REG_SZ, _command())
        else:
            try:
                winreg.DeleteValue(k, "Phoebe")
            except FileNotFoundError:
                pass
    return True
