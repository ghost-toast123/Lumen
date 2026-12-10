"""Windows-Tricks: ein Fenster hinter die Desktop-Icons setzen (wie Wallpaper Engine / Lively)."""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

GWL_STYLE = -16
GWL_EXSTYLE = -20
WS_CHILD = 0x40000000
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_EX_LAYERED = 0x00080000
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_NOACTIVATE = 0x08000000
LWA_ALPHA = 0x2
SWP_NOACTIVATE = 0x0010
SWP_NOMOVE = 0x0002
SWP_NOSIZE = 0x0001
SWP_SHOWWINDOW = 0x0040
SMTO_NORMAL = 0x0
SPI_GETDESKWALLPAPER = 0x0073
SPI_SETDESKWALLPAPER = 0x0014
SPIF_UPDATEINIFILE = 0x01
SPIF_SENDCHANGE = 0x02

LONG_PTR = ctypes.c_ssize_t
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND
user32.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
                                       wintypes.UINT, wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SendMessageTimeoutW.restype = wintypes.LPARAM
user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
user32.SetParent.restype = wintypes.HWND
user32.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongPtrW.restype = LONG_PTR
user32.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, LONG_PTR]
user32.SetWindowLongPtrW.restype = LONG_PTR
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SetLayeredWindowAttributes.argtypes = [wintypes.HWND, wintypes.COLORREF, wintypes.BYTE, wintypes.DWORD]
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]
user32.SetWindowPos.restype = wintypes.BOOL
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.IsIconic.argtypes = [wintypes.HWND]


def make_dpi_aware():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def screen_rect(all_monitors=False):
    """(x, y, w, h) in Bildschirmkoordinaten."""
    if all_monitors:
        return (user32.GetSystemMetrics(76), user32.GetSystemMetrics(77),
                user32.GetSystemMetrics(78), user32.GetSystemMetrics(79))
    return (0, 0, user32.GetSystemMetrics(0), user32.GetSystemMetrics(1))


def primary_in_window(x, y, w, h):
    """Rechteck des Hauptbildschirms relativ zum Wallpaper-Fenster (Pixel)."""
    pw, ph = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    px, py = -x, -y
    px, py = max(0, min(px, w - 1)), max(0, min(py, h - 1))
    return (px, py, min(pw, w - px), min(ph, h - py))


def virtual_origin():
    return user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)


def _find_legacy_workerw():
    """Vor Win11 24H2: der WorkerW direkt hinter dem Fenster mit den Desktop-Icons."""
    result = []

    def cb(hwnd, _):
        if user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None):
            w = user32.FindWindowExW(None, hwnd, "WorkerW", None)
            if w:
                result.append(w)
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return result[0] if result else None


def attach_to_desktop(hwnd, x, y, w, h):
    """Setzt das Fenster hinter die Desktop-Icons. Gibt True zurück, wenn es geklappt hat."""
    progman = user32.FindWindowW("Progman", None)
    if not progman:
        return False
    res = ctypes.c_size_t()
    # Undokumentierte Nachricht: Explorer legt einen WorkerW hinter den Icons an
    user32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, SMTO_NORMAL, 1000, ctypes.byref(res))
    user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, SMTO_NORMAL, 1000, ctypes.byref(res))

    # Fensterstil: Kind-Fenster ohne Rahmen, taucht nicht in der Taskleiste/Alt-Tab auf
    style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    style = (style & ~(WS_POPUP | WS_CAPTION | WS_THICKFRAME)) | WS_CHILD | WS_VISIBLE
    user32.SetWindowLongPtrW(hwnd, GWL_STYLE, style)
    ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    ex = (ex & ~WS_EX_APPWINDOW) | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE

    vx, vy = virtual_origin()
    px, py = x - vx, y - vy  # Position relativ zum Desktop-Elternfenster

    workerw = user32.FindWindowExW(progman, None, "WorkerW", None)
    if workerw:
        # Windows 11 24H2 und neuer: WorkerW und Icons sind Kinder von Progman
        defview = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
        ex |= WS_EX_LAYERED
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex)
        user32.SetLayeredWindowAttributes(hwnd, 0, 255, LWA_ALPHA)
        user32.SetParent(hwnd, progman)
        # Reihenfolge: Icons (DefView) > unser Fenster > WorkerW
        user32.SetWindowPos(hwnd, defview, px, py, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        user32.SetWindowPos(workerw, hwnd, 0, 0, 0, 0, SWP_NOACTIVATE | SWP_NOMOVE | SWP_NOSIZE)
        return True

    workerw = _find_legacy_workerw()
    if workerw:
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex)
        user32.SetParent(hwnd, workerw)
        user32.SetWindowPos(hwnd, None, px, py, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        return True
    return False


def refresh_wallpaper():
    """Normales Hintergrundbild nach dem Beenden wiederherstellen."""
    buf = ctypes.create_unicode_buffer(520)
    user32.SystemParametersInfoW(SPI_GETDESKWALLPAPER, 520, buf, 0)
    user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, buf, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)


def desktop_covered(sx, sy, sw, sh):
    """True, wenn das Vordergrundfenster unseren Bildschirm fast ganz verdeckt (dann sparen wir GPU)."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd or user32.IsIconic(hwnd):
        return False
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    if cls.value in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return False
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    ix = max(0, min(r.right, sx + sw) - max(r.left, sx))
    iy = max(0, min(r.bottom, sy + sh) - max(r.top, sy))
    return ix * iy >= 0.9 * sw * sh


AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(enabled, command):
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if enabled:
            winreg.SetValueEx(k, "Lumen", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(k, "Lumen")
            except FileNotFoundError:
                pass


def take_over_old_autostart(command):
    """Alter Autostart-Eintrag 'PulseWall' -> durch 'Lumen' ersetzen."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0,
                            winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
            winreg.QueryValueEx(k, "PulseWall")
            winreg.DeleteValue(k, "PulseWall")
    except OSError:
        return
    set_autostart(True, command)


def get_autostart_command():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY) as k:
            return winreg.QueryValueEx(k, "Lumen")[0]
    except OSError:
        return None


def get_autostart():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY) as k:
            winreg.QueryValueEx(k, "Lumen")
            return True
    except OSError:
        return False


# ---------------------------------------------------------------- Bildschirme

def monitors():
    """Alle Bildschirme als Liste (x, y, w, h, ist_haupt) in Bildschirmkoordinaten."""
    out = []
    MONITORENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC,
                                         ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    def cb(hmon, hdc, rect, lparam):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        user32.GetMonitorInfoW(hmon, ctypes.byref(mi))
        r = mi.rcMonitor
        out.append((r.left, r.top, r.right - r.left, r.bottom - r.top, bool(mi.dwFlags & 1)))
        return True

    user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.c_void_p]
    user32.EnumDisplayMonitors.argtypes = [wintypes.HDC, ctypes.c_void_p, MONITORENUMPROC, wintypes.LPARAM]
    proc = MONITORENUMPROC(cb)
    user32.EnumDisplayMonitors(None, None, proc, 0)
    return out


def make_topmost(hwnd):
    user32.SetWindowPos(hwnd, wintypes.HWND(-1), 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)


# ---------------------------------------------------------------- Bildschirmschoner

DESKTOP_KEY = r"Control Panel\Desktop"


def screensaver_path():
    import os
    import sys
    p = os.path.join(os.path.dirname(sys.executable), "Lumen.scr")
    return p if os.path.exists(p) else None


def get_screensaver():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DESKTOP_KEY) as k:
            val = winreg.QueryValueEx(k, "SCRNSAVE.EXE")[0]
            active = winreg.QueryValueEx(k, "ScreenSaveActive")[0]
            timeout = int(winreg.QueryValueEx(k, "ScreenSaveTimeOut")[0])
        return val.lower().endswith("lumen.scr") and str(active) == "1", timeout // 60
    except OSError:
        return False, 10


def set_screensaver(on, minutes=10):
    import winreg
    path = screensaver_path()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, DESKTOP_KEY, 0,
                        winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
        if on:
            if not path:
                raise RuntimeError("Bildschirmschoner gibt es nur in der installierten App")
            winreg.SetValueEx(k, "SCRNSAVE.EXE", 0, winreg.REG_SZ, path)
            winreg.SetValueEx(k, "ScreenSaveActive", 0, winreg.REG_SZ, "1")
            winreg.SetValueEx(k, "ScreenSaveTimeOut", 0, winreg.REG_SZ, str(int(minutes) * 60))
        else:
            try:
                cur = winreg.QueryValueEx(k, "SCRNSAVE.EXE")[0]
            except OSError:
                cur = ""
            if cur.lower().endswith("lumen.scr"):
                winreg.DeleteValue(k, "SCRNSAVE.EXE")
                winreg.SetValueEx(k, "ScreenSaveActive", 0, winreg.REG_SZ, "0")
    # Windows sofort Bescheid geben
    user32.SystemParametersInfoW(0x0011, 1 if on else 0, None, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)
    if on:
        user32.SystemParametersInfoW(0x000F, int(minutes) * 60, None, SPIF_UPDATEINIFILE | SPIF_SENDCHANGE)
