"""Globale Tastenkürzel (funktionieren überall in Windows, auch wenn Lumen im Hintergrund ist)."""
import ctypes
import threading
from ctypes import wintypes

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012

# (Taste, virtueller Tastencode, Aktion, Beschreibung)
HOTKEYS = [
    ("→", 0x27, "next_scene", "Nächste Szene"),
    ("←", 0x25, "prev_scene", "Vorherige Szene"),
    ("↑", 0x26, "next_theme", "Nächste Farbe"),
    ("↓", 0x28, "next_style", "Nächster Schrift-Stil"),
    ("L", 0x4C, "toggle_lyrics", "Songtext an/aus"),
    ("P", 0x50, "pause", "Pause"),
    ("W", 0x57, "open_ui", "Lumen-Fenster öffnen"),
]


def describe():
    return [{"keys": f"Strg + Alt + {k}", "action": d} for k, _, _, d in HOTKEYS]


class Hotkeys:
    def __init__(self, callback):
        self.callback = callback
        self._tid = None
        self.failed = []
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        if self._tid:
            ctypes.windll.user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)

    def _run(self):
        user32 = ctypes.windll.user32
        self._tid = ctypes.windll.kernel32.GetCurrentThreadId()
        ids = {}
        for i, (k, vk, action, desc) in enumerate(HOTKEYS, start=1):
            if user32.RegisterHotKey(None, i, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, vk):
                ids[i] = action
            else:
                self.failed.append(f"Strg+Alt+{k}")
        if self.failed:
            print("[Tasten] Schon von einem anderen Programm belegt:", ", ".join(self.failed))
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and msg.wParam in ids:
                try:
                    self.callback(ids[msg.wParam])
                except Exception as e:
                    print("[Tasten] Fehler:", e)
        for i in ids:
            user32.UnregisterHotKey(None, i)
