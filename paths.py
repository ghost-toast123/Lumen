"""Pfade – funktionieren sowohl beim Start mit Python als auch in der fertigen Lumen.exe."""
import os
import sys

FROZEN = getattr(sys, "frozen", False)
# Mitgelieferte Dateien (Shader, App-Fenster, Icon)
RES_DIR = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
# Einstellungen, Cache, Log
DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Lumen")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
INSTANCE_FILE = os.path.join(DATA_DIR, "instance.json")
LOG_PATH = os.path.join(DATA_DIR, "lumen.log")
LYRICS_CACHE = os.path.join(DATA_DIR, "lyrics_cache")
VERSION = "2.4.1"


def launch_command():
    """Befehl, mit dem Windows Lumen startet (für 'Mit Windows starten')."""
    if FROZEN:
        return f'"{sys.executable}"'
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        cand = exe[:-10] + "pythonw.exe"
        if os.path.exists(cand):
            exe = cand
    return f'"{exe}" "{os.path.join(RES_DIR, "lumen.py")}"'


def migrate_old_data():
    """Übernimmt Einstellungen und Songtext-Cache aus der Zeit, als die App noch 'PulseWall' hiess."""
    import shutil
    old = os.path.join(os.path.dirname(DATA_DIR), "PulseWall")
    if not os.path.isdir(old) or os.path.exists(CONFIG_PATH):
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        if os.path.exists(os.path.join(old, "config.json")):
            shutil.copy2(os.path.join(old, "config.json"), CONFIG_PATH)
        if os.path.isdir(os.path.join(old, "lyrics_cache")) and not os.path.exists(LYRICS_CACHE):
            shutil.copytree(os.path.join(old, "lyrics_cache"), LYRICS_CACHE)
    except Exception:
        pass
