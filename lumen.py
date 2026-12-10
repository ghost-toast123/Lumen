"""Lumen – musikreaktives Live-Wallpaper für Windows.

Start:  Lumen.exe  bzw.  pythonw lumen.py   (Wallpaper + Symbol im Infobereich)
        lumen.py --window                     (Testmodus im normalen Fenster)
        lumen.py --ui                         (nur das App-Fenster öffnen)
"""
import io
import json
import os
import random
import sys
import threading
import time

import paths

paths.migrate_old_data()
os.makedirs(paths.DATA_DIR, exist_ok=True)
# Ohne Konsole (pythonw / .exe) -> Ausgaben in eine Logdatei
if sys.stdout is None or sys.stderr is None or paths.FROZEN:
    _side = ("--quit" in sys.argv or "--ui" in sys.argv or "--cleanup" in sys.argv or sys.argv[0].lower().endswith(".scr")
             or any(a.lower().startswith(("/s", "/c", "/p")) for a in sys.argv[1:]))   # Hilfsaufrufe überschreiben das Log nicht
    _log = open(paths.LOG_PATH + (".helper" if _side else ""), "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = _log

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
import numpy as np
import pygame
import moderngl

import desktop
import hotkeys
from audio import Analyzer, LoopbackCapture
from cover import Cover
from effects import Fireworks
from lyrics import LyricsManager
from lyricscenes import KineticLyrics, TunnelLyrics, STYLES, current_index
from media import MediaWatcher
from overlay import LyricsOverlay
from renderer import Renderer, SCENES, THEMES, LYRIC_SCENES
from server import ControlServer, signal_running_instance
from updater import Updater, load_build_info
from server import RemoteServer
from miniplayer import MiniPlayer
from rgb import RGBSync
from stats import StatsTracker
from infos import Weather, countdown_text
from userbg import UserBackground
import userbg

DEFAULTS = {
    "scene": "voxels",
    "auto_cycle": False,
    "cycle_minutes": 5,
    "theme": "Cover",
    "quality": 1.0,              # Render-Auflösung (1.0 / 0.75 / 0.5)
    "fps": 60,
    "sensitivity": 1.0,
    "all_monitors": False,
    "pause_when_covered": True,
    "lyrics": True,
    "lyrics_position": "auto",   # auto / center / bottom
    "lyrics_offset": 0.0,        # Sekunden, positiv = Text früher
    "lyric_style": "kinetic",
    "first_run_done": False,
    "auto_update": True,
    "stage_bg": "concert",
    "stack_clock": True,
    "sepia_second": True,
    "star_bg": "clouds",
    # 2.5
    "miniplayer": True,
    "miniplayer_pos": None,
    "remote_enabled": False,
    "second_scene": "same",       # Szene für weitere Bildschirme ("same" = alles eine Szene)
    "rgb_openrgb": False,
    "rgb_razer": False,
    "rgb_hue": False,
    "rgb_brightness": 1.0,
    "auto_scene": False,
    "weather_city": "",
    "countdown_name": "",
    "countdown_date": "",
    "show_infos": True,
    "screensaver_scene": "kinetic",
}

# Hintergründe der Szene "Songtext: Bühne" (Reihenfolge = uBgMode im Shader)
STAGE_BGS = [
    ("flow", "Fliessendes Cover"),
    ("concert", "Konzertbühne"),
    ("mosaic", "Cover-Mosaik"),
    ("vinyl", "Schallplatte"),
    ("kaleido", "Kaleidoskop"),
]

# erlaubte Werte für Einstellungen aus dem App-Fenster
VALID = {
    "scene": lambda v: v in dict(SCENES),
    "auto_cycle": lambda v: isinstance(v, bool),
    "cycle_minutes": lambda v: isinstance(v, (int, float)) and 1 <= v <= 120,
    "theme": lambda v: v in THEMES,
    "quality": lambda v: v in (0.5, 0.75, 1.0),
    "fps": lambda v: v in (30, 60, 120, 144),
    "sensitivity": lambda v: isinstance(v, (int, float)) and 0.2 <= v <= 4.0,
    "all_monitors": lambda v: isinstance(v, bool),
    "pause_when_covered": lambda v: isinstance(v, bool),
    "lyrics": lambda v: isinstance(v, bool),
    "lyrics_position": lambda v: v in ("auto", "center", "bottom"),
    "lyrics_offset": lambda v: isinstance(v, (int, float)) and -5 <= v <= 5,
    "lyric_style": lambda v: v in dict(STYLES),
    "auto_update": lambda v: isinstance(v, bool),
    "stage_bg": lambda v: v in dict(STAGE_BGS),
    "stack_clock": lambda v: isinstance(v, bool),
    "sepia_second": lambda v: isinstance(v, bool),
    "star_bg": lambda v: v in ("clouds", "cover"),
    "miniplayer": lambda v: isinstance(v, bool),
    "miniplayer_pos": lambda v: v is None or (isinstance(v, list) and len(v) == 2),
    "remote_enabled": lambda v: isinstance(v, bool),
    "second_scene": lambda v: v == "same" or (v in dict(SCENES) and v not in LYRIC_SCENES),
    "rgb_openrgb": lambda v: isinstance(v, bool),
    "rgb_razer": lambda v: isinstance(v, bool),
    "rgb_hue": lambda v: isinstance(v, bool),
    "rgb_brightness": lambda v: isinstance(v, (int, float)) and 0.1 <= v <= 1.0,
    "auto_scene": lambda v: isinstance(v, bool),
    "weather_city": lambda v: isinstance(v, str) and len(v) <= 80,
    "countdown_name": lambda v: isinstance(v, str) and len(v) <= 40,
    "countdown_date": lambda v: isinstance(v, str) and len(v) <= 20,
    "show_infos": lambda v: isinstance(v, bool),
    "screensaver_scene": lambda v: v in dict(SCENES),
}

# Szenen, die "Szene passend zur Musik" wählt
CALM_SCENES = ["kinetic", "ocean", "galaxy", "blob", "stars", "synthwave"]
ENERGY_SCENES = ["kinetic", "fireworks", "rings", "voxels", "tunnel", "synthwave", "stars"]
READONLY = False   # im Bildschirmschoner werden keine Einstellungen gespeichert


def load_config():
    cfg = dict(DEFAULTS)
    try:
        with open(paths.CONFIG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    for k, check in VALID.items():
        if not check(cfg.get(k)):
            cfg[k] = DEFAULTS[k]
    return cfg


def save_config(cfg):
    if READONLY:
        return
    try:
        with open(paths.CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception as e:
        print("Konnte Einstellungen nicht speichern:", e)


def desktop_safe(fn):
    """Windows-Funktion aufrufen, ohne dass ein Fehler das App-Fenster stört."""
    try:
        return fn()
    except Exception:
        return None


def hexcol(c):
    return "#%02x%02x%02x" % tuple(int(max(0, min(1, v)) * 255) for v in c)


class App:
    def __init__(self, window_mode=False, screensaver=False):
        self.window_mode = window_mode or screensaver
        self.screensaver = screensaver
        self.cfg = load_config()
        self.running = True
        self.paused = False
        self.covered = False
        self.restart = False
        self.lock = threading.Lock()
        self.fade = 0.0
        self.pending_scene = None
        self.last_cycle = time.time()
        self.thumbs = {}
        self.gpu = ""
        self.resolution = (0, 0)
        self.open_ui_request = False
        self.icon = None
        self.analyzer = None
        self.media = None
        self.lyrics = None
        self.server = None
        self.hk = None
        self._ui_line = ""
        self.updater = Updater(load_build_info().get("repo"), paths.VERSION)
        self.remote = None
        self.mini = None
        self.rgb = RGBSync()
        self.stats = StatsTracker()
        self.weather = Weather()
        self.cover_palette = None
        self.screensaver_info = (False, 10)
        self._auto = {"key": None, "at": 0.0}
        self.user_bg_version = 0

    # ---------- Steuerung (Menü, Tastenkürzel, App-Fenster) ----------
    def set_scene(self, key):
        if key != self.cfg["scene"]:
            self.pending_scene = key
        self.last_cycle = time.time()

    def step_scene(self, d):
        keys = [k for k, _ in SCENES]
        cur = self.pending_scene or self.cfg["scene"]
        self.set_scene(keys[(keys.index(cur) + d) % len(keys)])

    def _cycle(self, key, values):
        with self.lock:
            cur = self.cfg[key]
            i = values.index(cur) if cur in values else -1
            self.cfg[key] = values[(i + 1) % len(values)]
        save_config(self.cfg)

    def set_option(self, key, value):
        if key == "autostart":
            try:
                desktop.set_autostart(bool(value), paths.launch_command())
                return None
            except Exception as e:
                return str(e)
        if key == "paused":
            self.paused = bool(value)
            return None
        if key == "screensaver":
            try:
                on, minutes = bool(value.get("on")), int(value.get("minutes", 10))
                desktop.set_screensaver(on, max(1, min(120, minutes)))
                self.screensaver_info = desktop.get_screensaver()
                return None
            except Exception as e:
                return str(e)
        if key not in VALID:
            return "unbekannt"
        if isinstance(value, float) and value.is_integer() and key in ("fps", "cycle_minutes"):
            value = int(value)
        if not VALID[key](value):
            return "ungültig"
        if key == "scene":
            self.set_scene(value)
            return None
        with self.lock:
            changed = self.cfg.get(key) != value
            self.cfg[key] = value
            if key == "auto_cycle":
                self.last_cycle = time.time()
        save_config(self.cfg)
        if key in ("all_monitors",) and changed:
            self.restart = True
        if key == "second_scene" and changed:
            self.restart = True
        self._apply_runtime_options()
        return None

    def _apply_runtime_options(self):
        """Einstellungen, die sofort wirken (ohne Neustart der Anzeige)."""
        c = self.cfg
        if self.mini:
            self.mini.set_enabled(c["miniplayer"])
        for k in ("openrgb", "razer", "hue"):
            self.rgb.set_enabled(k, c["rgb_" + k] and not self.screensaver)
        self.rgb.brightness = c["rgb_brightness"]
        self.weather.set_city(c["weather_city"])
        if not self.screensaver:
            if c["remote_enabled"] and self.remote is None:
                try:
                    self.remote = RemoteServer(self)
                except Exception as e:
                    print("[Handy] konnte nicht starten:", e)
            elif not c["remote_enabled"] and self.remote is not None:
                self.remote.stop()
                self.remote = None

    def action(self, name):
        if name == "next_scene":
            self.step_scene(1)
        elif name == "prev_scene":
            self.step_scene(-1)
        elif name == "next_theme":
            self._cycle("theme", list(THEMES))
        elif name == "next_style":
            self._cycle("lyric_style", [k for k, _ in STYLES])
        elif name == "toggle_lyrics":
            self.set_option("lyrics", not self.cfg["lyrics"])
        elif name == "pause":
            self.paused = not self.paused
        elif name == "open_ui":
            self.open_ui_request = True
        elif name == "quit":
            self.running = False
        elif name == "clear_cache":
            import shutil
            shutil.rmtree(paths.LYRICS_CACHE, ignore_errors=True)
        elif name == "check_update":
            self.updater.check_async()
        elif name == "install_update":
            self.updater.install_async(lambda: self.action("quit"))
        elif name == "open_folder":
            os.startfile(paths.DATA_DIR)
        elif name == "media_playpause":
            self.media.control("playpause")
        elif name == "media_next":
            self.media.control("next")
        elif name == "media_prev":
            self.media.control("prev")
        elif name == "hue_pair":
            self.rgb.pair_hue()
        elif name == "hue_unpair":
            self.rgb.backends["hue"].unpair()
        elif name == "remote_new_code":
            import server as _srv
            _srv.remote_token(renew=True)
            if self.remote is not None:
                self.remote.stop()
                self.remote = None
            self._apply_runtime_options()
        elif name == "remove_bg":
            p = userbg.saved_file()
            if p:
                os.remove(p)

    def cover_bytes(self):
        return self.media.thumbnail()[1] if self.media else None

    def get_state(self):
        a = self.analyzer
        s = self.media.snapshot() if self.media else {}
        _, status = self.lyrics.get() if self.lyrics else ([], "idle")
        key = self.media.track_key if self.media else None
        if self.lyrics and self.lyrics.track_key != key:
            status = "idle"
        spec = [round(float(v), 3) for v in a.spectrum.reshape(32, 2).mean(axis=1)] if a else []
        tid = self.media.thumbnail()[0] if self.media else 0
        try:
            autostart = desktop.get_autostart()
        except Exception:
            autostart = False
        return {
            "version": paths.VERSION,
            "cfg": self.cfg,
            "pending_scene": self.pending_scene,
            "scenes": [{"id": k, "name": n, "lyric": k in LYRIC_SCENES} for k, n in SCENES],
            "styles": [{"id": k, "name": n} for k, n in STYLES],
            "stage_bgs": [{"id": k, "name": n} for k, n in STAGE_BGS],
            "themes": [{"id": k, "name": "Aus dem Albumcover" if k == "Cover" else k,
                        "colors": [hexcol(c) for c in v]} for k, v in THEMES.items()],
            "cover_palette": [hexcol(c) for c in self.cover_palette] if getattr(self, "cover_palette", None) else None,
            "now": {
                "title": s.get("title", ""), "artist": s.get("artist", ""),
                "playing": s.get("playing", False), "cover_id": tid if self.cover_bytes() else 0,
                "lyrics_status": status, "line": self._ui_line,
            },
            "audio": {"level": round(a.level, 3) if a else 0, "beat": round(a.beat, 3) if a else 0,
                      "spec": spec},
            "paused": self.paused, "covered": self.covered,
            "autostart": autostart,
            "hotkeys": hotkeys.describe(),
            "hotkeys_failed": self.hk.failed if self.hk else [],
            "gpu": self.gpu, "resolution": list(self.resolution),
            "update": self.updater.state(),
            "remote": {"enabled": self.remote is not None, "url": self.remote.url if self.remote else ""},
            "rgb": self.rgb.status(),
            "tempo": {"bpm": round(a.bpm) if a and a.bpm else 0, "energy": round(a.energy, 3) if a else 0},
            "screensaver": {"available": bool(desktop_safe(desktop.screensaver_path)),
                            "on": self.screensaver_info[0], "minutes": self.screensaver_info[1]},
            "user_bg": {"has": bool(userbg.saved_file()), "version": self.user_bg_version},
            "weather": {"text": self.weather.text, "status": self.weather.status},
            "countdown": countdown_text(self.cfg["countdown_name"], self.cfg["countdown_date"]),
            "monitors": len(desktop_safe(desktop.monitors) or [1]),
        }

    # ---------- Infobereich-Symbol ----------
    def build_tray(self):
        import pystray
        from PIL import Image

        img = Image.open(os.path.join(paths.RES_DIR, "icon.png"))
        M = pystray.MenuItem
        menu = pystray.Menu(
            M("Lumen öffnen", lambda: self.action("open_ui"), default=True),
            pystray.Menu.SEPARATOR,
            M("Nächste Szene", lambda: self.action("next_scene")),
            M("Songtext anzeigen", lambda: self.action("toggle_lyrics"),
              checked=lambda _: self.cfg["lyrics"]),
            M("Pause", lambda: self.action("pause"), checked=lambda _: self.paused),
            pystray.Menu.SEPARATOR,
            M("Beenden", lambda: self.action("quit")),
        )
        self.icon = pystray.Icon("Lumen", img, "Lumen", menu)
        self.icon.run_detached()

    # ---------- Hauptschleife ----------
    def run(self):
        desktop.make_dpi_aware()
        capture = LoopbackCapture()
        capture.start()
        self.analyzer = Analyzer()
        self.media = MediaWatcher()
        self.media.start()
        self.lyrics = LyricsManager()
        if self.screensaver:
            self._apply_runtime_options()
            try:
                while self.running:
                    self.restart = False
                    self._run_display(capture)
            finally:
                capture.stop()
                self.media.stop()
            return
        self.server = ControlServer(self)
        self.server.start()
        self.screensaver_info = desktop_safe(desktop.get_screensaver) or (False, 10)
        self.mini = MiniPlayer(self._mini_state, self.media.control, self._save_mini_pos,
                               self.cfg.get("miniplayer_pos"))
        self.mini.set_enabled(self.cfg["miniplayer"])
        self.mini.start()
        self._apply_runtime_options()
        if not self.window_mode:
            try:
                self.build_tray()
            except Exception as e:
                print("Infobereich-Symbol nicht verfügbar:", e)
            self.hk = hotkeys.Hotkeys(self.action)
            self.hk.start()
        # "Mit Windows starten" auf den aktuellen Programmpfad umbiegen (z.B. nach der Installation als App)
        try:
            desktop.take_over_old_autostart(paths.launch_command())
            cmd = desktop.get_autostart_command()
            if cmd and cmd != paths.launch_command():
                desktop.set_autostart(True, paths.launch_command())
        except Exception:
            pass
        threading.Thread(target=self._update_loop, daemon=True).start()
        if not self.cfg["first_run_done"]:
            self.open_ui_request = True
            self.cfg["first_run_done"] = True
            save_config(self.cfg)

        try:
            while self.running:
                self.restart = False
                self._run_display(capture)
        finally:
            capture.stop()
            self.media.stop()
            self.stats.close()
            self.rgb.stop()
            if self.mini:
                self.mini.stop()
            if self.remote:
                self.remote.stop()
            if self.hk:
                self.hk.stop()
            self.server.stop()
            if self.icon:
                try:
                    self.icon.stop()
                except Exception:
                    pass
            if not self.window_mode:
                desktop.refresh_wallpaper()

    def _mini_state(self):
        s = self.media.snapshot()
        tid, data = self.media.thumbnail()
        return {"title": s["title"], "artist": s["artist"], "playing": s["playing"],
                "pos": self.media.position(), "duration": s["duration"], "cover_id": tid,
                "cover_bytes": data, "accent": getattr(self, "_accent", None)}

    def _save_mini_pos(self, pos):
        self.cfg["miniplayer_pos"] = [int(pos[0]), int(pos[1])]
        save_config(self.cfg)

    def _auto_scene(self, key, now, analyzer):
        """Szene passend zur Musik: kurz nach Songbeginn nach Tempo und Energie wählen."""
        a = self._auto
        if key != a["key"]:
            a["key"], a["at"] = key, now + 10.0
            return
        if not key or a["at"] <= 0 or now < a["at"]:
            return
        a["at"] = 0
        e = min(1.0, max(0.0, (analyzer.energy - 0.12) / 0.3))
        b = min(1.0, max(0.0, (analyzer.bpm - 85) / 70)) if analyzer.bpm else 0.5
        energetic = 0.6 * e + 0.4 * b > 0.5
        pool = [k for k in (ENERGY_SCENES if energetic else CALM_SCENES) if k != self.cfg["scene"]]
        choice = random.choice(pool)
        if choice == "kinetic":
            style = random.choice(["kinetic", "stack", "bigword", "decode"]) if energetic else "constellation"
            self.cfg["lyric_style"] = style
        print(f"[Auto] {'energiegeladen' if energetic else 'ruhig'} ({analyzer.bpm:.0f} BPM) -> {choice}")
        self.set_scene(choice)

    def _update_loop(self):
        """Prüft kurz nach dem Start und danach alle 6 Stunden auf Updates."""
        time.sleep(20)
        while self.running:
            if self.cfg.get("auto_update") and self.updater.supported:
                self.updater.check()
            for _ in range(6 * 3600):
                if not self.running:
                    return
                time.sleep(1)

    def _render_thumbs(self, ctx, renderer):
        """Vorschaubilder aller Szenen fürs App-Fenster."""
        from PIL import Image
        tw = 384
        th = int(tw * renderer.height / renderer.width)
        fbo = ctx.simple_framebuffer((tw, th))
        spec = np.clip(np.abs(np.sin(np.linspace(0, 7, 64))) * 0.85 * np.linspace(1, 0.55, 64), 0, 1).astype("f4")
        hist = (np.tile(spec, (64, 1)) * np.linspace(1, 0.4, 64)[:, None]).astype("f4")
        fw = Fireworks(renderer.width / renderer.height)
        for i in range(5):
            fw.update(8.0 + i * 0.4, True, 0.5, 0.6)
        u = dict(time=10.0, bass=0.6, mid=0.45, high=0.35, level=0.5, beat=0.35, travel=2.0, hue=0.0)
        demo = Cover(ctx)
        demo.update(-1, _demo_cover_png())
        for i, (bg, _) in enumerate(STAGE_BGS):
            try:
                renderer.render("kinetic", u, spec, hist, demo.palette or THEMES["Neon"], target=fbo,
                                cover=demo, extra={"uBgMode": float(i)}, out_size=(tw, th))
                img = Image.frombytes("RGB", (tw, th), fbo.read(components=3)).transpose(Image.FLIP_TOP_BOTTOM)
                buf = io.BytesIO()
                img.save(buf, "PNG")
                self.thumbs["kinetic_" + bg] = buf.getvalue()
            except Exception as e:
                print("[Vorschau] Bühne", bg, e)
        for key, _ in SCENES:
            extra = fw.uniforms() if key == "fireworks" else {"uCam": (0.0, 0.0, 0.0), "uFocal": 1.2, "uScroll": 0.0,
                                                              "uBgMode": 1.0}
            try:
                renderer.render(key, u, spec, hist, THEMES["Neon"], target=fbo, extra=extra, out_size=(tw, th))
                img = Image.frombytes("RGB", (tw, th), fbo.read(components=3)).transpose(Image.FLIP_TOP_BOTTOM)
                buf = io.BytesIO()
                img.save(buf, "PNG")
                self.thumbs[key] = buf.getvalue()
            except Exception as e:
                print("[Vorschau]", key, e)
        fbo.release()

    def _render_thumb(self, ctx, renderer, key, user_bg=None):
        """Vorschaubild einer einzelnen Szene neu rendern (z.B. nach dem Hochladen eines eigenen Bildes)."""
        from PIL import Image
        tw = 384
        th = int(tw * renderer.height / renderer.width)
        fbo = ctx.simple_framebuffer((tw, th))
        spec = np.clip(np.abs(np.sin(np.linspace(0, 7, 64))) * 0.7, 0, 1).astype("f4")
        hist = np.tile(spec, (64, 1)).astype("f4")
        u = dict(time=10.0, bass=0.5, mid=0.4, high=0.3, level=0.4, beat=0.2, travel=2.0, hue=0.0)
        extra = {"uImgAspect": user_bg.aspect if user_bg else 1.0, "uHasImg": 1.0 if user_bg and user_bg.has else 0.0}
        try:
            renderer.render(key, u, spec, hist, THEMES["Neon"], target=fbo, extra=extra, out_size=(tw, th),
                            user_tex=user_bg.texture_at(0) if user_bg else None)
            img = Image.frombytes("RGB", (tw, th), fbo.read(components=3)).transpose(Image.FLIP_TOP_BOTTOM)
            buf = io.BytesIO()
            img.save(buf, "PNG")
            self.thumbs[key] = buf.getvalue()
        except Exception as e:
            print("[Vorschau]", key, e)
        fbo.release()

    def _scene_extra(self, scene, fireworks, user_bg, t):
        """Zusätzliche Shader-Werte für Szenen, die mehr brauchen als Musik und Farben."""
        if scene == "fireworks":
            return fireworks.uniforms(), None
        if scene == "userimage":
            return ({"uImgAspect": user_bg.aspect, "uHasImg": 1.0 if user_bg.has else 0.0},
                    user_bg.texture_at(t))
        return None, None

    def _run_display(self, capture):
        analyzer = self.analyzer
        ss = self.screensaver
        if ss:
            x, y, w, h = desktop.screen_rect(True)
        elif self.window_mode:
            x, y, w, h = 100, 100, 1280, 720
        else:
            x, y, w, h = desktop.screen_rect(self.cfg["all_monitors"])
        os.environ["SDL_VIDEO_WINDOW_POS"] = f"{x},{y}"
        pygame.init()
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
        flags = pygame.OPENGL | pygame.DOUBLEBUF
        if not self.window_mode or ss:
            flags |= pygame.NOFRAME
        try:
            pygame.display.set_mode((w, h), flags, vsync=1)
        except pygame.error:
            pygame.display.set_mode((w, h), flags)
        pygame.display.set_caption("Lumen")
        hwnd = pygame.display.get_wm_info().get("window")

        if ss:
            pygame.mouse.set_visible(False)
            desktop_safe(lambda: desktop.make_topmost(hwnd))
        elif not self.window_mode:
            if not desktop.attach_to_desktop(hwnd, x, y, w, h):
                print("Konnte nicht hinter die Desktop-Icons gelangen – laufe als normales Fenster.")

        ctx = moderngl.create_context()

        # Bereiche: Hauptbildschirm und (optional) weitere Bildschirme mit eigener Szene
        area = (0, 0, w, h)
        if not self.window_mode or ss:
            area = desktop_safe(lambda: desktop.primary_in_window(x, y, w, h)) or area
        seconds = []
        split = False
        if (not self.window_mode and self.cfg["all_monitors"] and self.cfg["second_scene"] != "same"):
            mons = desktop_safe(desktop.monitors) or []
            others = [m for m in mons if not m[4]]
            if others:
                split = True
                for mx, my, mw, mh, _ in others:
                    wx, wy = mx - x, my - y
                    seconds.append((Renderer(ctx, mw, mh, self.cfg["quality"]), (wx, h - wy - mh, mw, mh)))
        if split:
            ax, ay, aw, ah = area
            mw_, mh_ = aw, ah
            main_tex = ctx.texture((aw, ah), 3)
            main_tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
            main_target = ctx.framebuffer(color_attachments=[main_tex])
            main_dst = (ax, h - ay - ah, aw, ah)
            area_local = (0, 0, aw, ah)
        else:
            mw_, mh_ = w, h
            main_tex = None
            main_target = ctx.screen
            area_local = area

        renderer = Renderer(ctx, mw_, mh_, self.cfg["quality"])
        overlay = LyricsOverlay(ctx, mw_, mh_)
        kinetic = KineticLyrics(ctx, mw_, mh_)
        kinetic.area = area_local
        tunnel = TunnelLyrics(ctx, mw_, mh_)
        cover = Cover(ctx)
        fireworks = Fireworks(mw_ / mh_)
        user_bg = UserBackground(ctx)
        user_bg.refresh()
        colors = np.array(THEMES["Neon"], np.float32)
        fb = {"key": None, "start": 0.0, "lines": [], "klines": []}   # Ersatz-"Songtext" (Titel/Künstler)
        self.gpu = ctx.info["GL_RENDERER"]
        self.resolution = (w, h)
        print(f"[GPU] {self.gpu}  {w}x{h}" + (f"  ({len(seconds)} weitere Bildschirm(e) mit eigener Szene)" if split else ""))
        if not self.thumbs and not ss:
            self._render_thumbs(ctx, renderer)
            self._render_thumb(ctx, renderer, "userimage", user_bg)

        clock = pygame.time.Clock()
        t0 = time.perf_counter()
        last = t0
        cover_check = 0.0
        bg_check = 0.0
        bg_mtime = user_bg.loaded_mtime
        beat_seen = analyzer.beat_count
        mouse0 = None
        ss_start = time.perf_counter()

        while self.running and not self.restart:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.running = False
                elif ss:
                    # Bildschirmschoner: jede Eingabe beendet ihn (kurz nach dem Start ignorieren)
                    if time.perf_counter() - ss_start < 1.0:
                        continue
                    if ev.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                        self.running = False
                    elif ev.type == pygame.MOUSEMOTION:
                        if mouse0 is None:
                            mouse0 = ev.pos
                        elif abs(ev.pos[0] - mouse0[0]) + abs(ev.pos[1] - mouse0[1]) > 12:
                            self.running = False
                elif ev.type == pygame.KEYDOWN and self.window_mode:
                    if ev.key == pygame.K_ESCAPE:
                        self.running = False
                    elif ev.key in (pygame.K_SPACE, pygame.K_RIGHT):
                        self.action("next_scene")
                    elif ev.key == pygame.K_LEFT:
                        self.action("prev_scene")
                    elif ev.key == pygame.K_t:
                        self.action("next_theme")
                    elif ev.key == pygame.K_s:
                        self.action("next_style")
                    elif ev.key == pygame.K_l:
                        self.action("toggle_lyrics")
                    elif ev.key == pygame.K_w:
                        self.action("open_ui")

            if self.open_ui_request and self.server:
                self.open_ui_request = False
                self.server.open_window()

            now = time.perf_counter()
            dt = now - last
            last = now

            # GPU sparen, wenn ein Vollbild-/maximiertes Fenster den Desktop verdeckt
            if not self.window_mode and self.cfg["pause_when_covered"]:
                cover_check += dt
                if cover_check > 0.5:
                    cover_check = 0.0
                    self.covered = desktop.desktop_covered(x, y, w, h)
            else:
                self.covered = False

            # eigenes Hintergrundbild neu laden, wenn es sich geändert hat
            bg_check += dt
            if bg_check > 1.0:
                bg_check = 0.0
                user_bg.refresh()
                if user_bg.loaded_mtime != bg_mtime:
                    bg_mtime = user_bg.loaded_mtime
                    self.user_bg_version += 1
                    if not ss:
                        self._render_thumb(ctx, renderer, "userimage", user_bg)

            key = self.media.track_key
            s = self.media.snapshot()
            self.stats.update(key, s["title"], s["artist"], s["playing"], dt)

            if (self.paused or self.covered) and not ss:
                analyzer.update(capture.get_samples(), dt, now)   # fürs App-Fenster weiter messen
                clock.tick(5)
                continue

            if not ss and self.cfg["auto_cycle"] and time.time() - self.last_cycle > self.cfg["cycle_minutes"] * 60:
                keys = [k for k, _ in SCENES if k != "userimage" or user_bg.has]
                self.set_scene(random.choice([k for k in keys if k != self.cfg["scene"]]))
            if not ss and self.cfg["auto_scene"]:
                self._auto_scene(key, now, analyzer)

            # Überblendung über Schwarz
            if self.pending_scene:
                self.fade -= dt * 2.5
                if self.fade <= 0.0:
                    self.fade = 0.0
                    self.cfg["scene"] = self.pending_scene
                    self.pending_scene = None
                    save_config(self.cfg)
            else:
                self.fade = min(1.0, self.fade + dt * 2.0)

            if abs(renderer.scale - self.cfg["quality"]) > 1e-3:
                renderer.set_scale(self.cfg["quality"])
                for r2, _ in seconds:
                    r2.set_scale(self.cfg["quality"])

            analyzer.sensitivity = self.cfg["sensitivity"]
            analyzer.set_rate(capture.rate)
            analyzer.update(capture.get_samples(), dt, now)
            beat_now = analyzer.beat_count != beat_seen
            beat_seen = analyzer.beat_count
            t = now - t0

            u = {
                "time": t, "bass": analyzer.bass, "mid": analyzer.mid, "high": analyzer.high,
                "level": analyzer.level, "beat": analyzer.beat, "travel": analyzer.travel,
                "hue": 0.0,
            }
            scene = self.cfg["screensaver_scene"] if ss else self.cfg["scene"]
            lyric_scene = scene in LYRIC_SCENES

            # Albumcover und Farben (Theme "Cover" nimmt die Farben aus dem Cover, weich überblendet)
            cover.update(*self.media.thumbnail())
            self.cover_palette = cover.palette
            if self.cfg["theme"] == "Cover" and cover.palette:
                target_cols = np.array(cover.palette, np.float32)
            else:
                name = self.cfg["theme"] if self.cfg["theme"] != "Cover" else "Neon"
                target_cols = np.array(THEMES[name], np.float32)
            colors += (target_cols - colors) * min(1.0, dt * 2.0)
            cols = tuple(tuple(float(v) for v in c) for c in colors)
            self._accent = cols[0]
            self.rgb.update(cols, analyzer.spectrum, analyzer.bass, analyzer.beat, t)
            self.weather.tick()

            # Songtext laden
            want_lyrics = self.cfg["lyrics"] or lyric_scene
            if key and want_lyrics and self.lyrics.track_key != key:
                self.lyrics.request(key, s["title"], s["artist"], s["album"], s["duration"], s["app"])
            lines, status = self.lyrics.get()
            if self.lyrics.track_key != key:
                lines, status = [], "idle"
            pos = self.media.position() + self.cfg["lyrics_offset"] + 0.15
            if key != fb["key"]:
                fb.update(key=key, start=now,
                          lines=[(0.0, s["title"]), (1e6, s["artist"])] if key else [],
                          klines=[(0.0, s["title"])] if key else [])
            card_key = key if (s["playing"] or lines) else None
            if lines:
                i = current_index(lines, pos)
                self._ui_line = lines[i][1] if i >= 0 else ""
            else:
                self._ui_line = ""

            if scene == "fireworks" or self.cfg["second_scene"] == "fireworks":
                fireworks.update(t, beat_now, analyzer.level, analyzer.bass)
            extra, user_tex = self._scene_extra(scene, fireworks, user_bg, t)
            if scene == "kinetic":
                if self.cfg["lyric_style"] == "stack":
                    extra = {"uBgMode": 5.0}      # schlichter Hintergrund mit Leuchtrand
                elif self.cfg["lyric_style"] == "constellation":
                    ax, ay, aw, ah = kinetic.area
                    extra = {"uBgMode": 7.0 if self.cfg["star_bg"] == "clouds" else 6.0,
                             "uCam": kinetic.cam_uniform(),
                             "uSepia": 1.0 if (self.cfg["sepia_second"] and (aw < mw_ or ah < mh_)) else 0.0,
                             "uPrimary": (ax / mw_, 1.0 - (ay + ah) / mh_, (ax + aw) / mw_, 1.0 - ay / mh_)}
                else:
                    extra = {"uBgMode": float([k for k, _ in STAGE_BGS].index(self.cfg["stage_bg"]))}
            if lyric_scene:
                # Ohne Songtext zeigen die Songtext-Szenen Titel und Künstler
                if status == "ok" and lines:
                    show_lines, show_pos = lines, pos
                elif key:
                    show_lines, show_pos = fb["lines"], now - fb["start"]
                else:
                    show_lines, show_pos = [], 0.0
                if scene == "tunnel":
                    extra = tunnel.update(show_lines, show_pos, analyzer.beat, analyzer.bass, t, dt)

            renderer.render(scene, u, analyzer.spectrum, analyzer.history, cols,
                            fade=self.fade, cover=cover, extra=extra, target=main_target, user_tex=user_tex)

            card_y = mh_ * (0.93 if scene == "kinetic" and self.cfg["lyric_style"] in ("stack", "constellation")
                            else 0.1)
            if lyric_scene:
                if scene == "kinetic":
                    kinetic.show_clock = self.cfg["stack_clock"]
                    kinetic.draw(main_target, lines=fb["klines"] if show_lines is fb["lines"] else show_lines,
                                 pos=show_pos, playing=s["playing"], beat=analyzer.beat,
                                 bass=analyzer.bass, colors=cols, t=t, dt=dt,
                                 style=self.cfg["lyric_style"], spectrum=analyzer.spectrum)
                else:
                    tunnel.draw(main_target, lines=show_lines, pos=show_pos, playing=s["playing"],
                                beat=analyzer.beat, colors=cols, t=t)
                overlay.draw(main_target, lines=[], status="idle", pos=pos, playing=s["playing"],
                             track_key=card_key, title=s["title"], artist=s["artist"],
                             beat=analyzer.beat, col_a=cols[0], col_b=cols[2], t=t, dt=dt,
                             cover=cover, card_y=card_y)
            elif self.cfg["lyrics"]:
                posmode = self.cfg["lyrics_position"]
                if posmode == "auto":
                    posmode = "bottom" if scene in ("rings", "blob", "synthwave", "fireworks", "userimage") else "center"
                overlay.draw(main_target, lines=lines, status=status, pos=pos,
                             playing=s["playing"], track_key=card_key,
                             title=s["title"], artist=s["artist"], beat=analyzer.beat,
                             col_a=cols[0], col_b=cols[2], t=t, dt=dt, position=posmode,
                             cover=cover)
            if self.cfg["show_infos"]:
                infos = [self.weather.text, countdown_text(self.cfg["countdown_name"], self.cfg["countdown_date"])]
                overlay.draw_info(main_target, infos, kinetic.area, cols[0], cols[2], t)

            if split:
                ctx.screen.use()
                ctx.viewport = (0, 0, w, h)
                ctx.clear(0.0, 0.0, 0.0)
                renderer.blit_texture(main_tex, main_dst)
                sc2 = self.cfg["second_scene"]
                ex2, ut2 = self._scene_extra(sc2, fireworks, user_bg, t)
                for r2, dst in seconds:
                    r2.render(sc2, u, analyzer.spectrum, analyzer.history, cols, fade=1.0, cover=cover,
                              extra=ex2, target=ctx.screen, user_tex=ut2, dst=dst)
            pygame.display.flip()
            clock.tick(self.cfg["fps"])

        ctx.release()
        pygame.display.quit()
        pygame.quit()


def _demo_cover_png():
    """Ein gemaltes Beispiel-Cover für die Vorschaubilder im App-Fenster."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (400, 400))
    d = ImageDraw.Draw(img)
    for y in range(400):
        d.line([(0, y), (400, y)], fill=(int(40 + 190 * y / 400), 20, int(150 - 100 * y / 400)))
    d.ellipse((100, 80, 300, 280), fill=(255, 175, 45))
    d.rectangle((0, 290, 400, 400), fill=(12, 30, 95))
    d.polygon([(0, 290), (140, 200), (260, 290)], fill=(25, 10, 45))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def single_instance():
    """True, wenn noch keine Lumen läuft."""
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    single_instance.handle = k32.CreateMutexW(None, False, "Lumen_SingleInstance")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def screensaver_args(argv):
    """Windows ruft Bildschirmschoner mit /s (starten), /c (Einstellungen) oder /p (Vorschau) auf."""
    is_scr = argv[0].lower().endswith(".scr")
    flags = [a.lower() for a in argv[1:]]
    for f in flags:
        if f.startswith("/s") or f.startswith("-s"):
            return "run"
        if f.startswith("/p") or f.startswith("-p"):
            return "preview"
        if f.startswith("/c") or f.startswith("-c"):
            return "config"
    return "config" if is_scr else None


if __name__ == "__main__":
    mode = screensaver_args(sys.argv)
    if mode == "preview":
        sys.exit(0)                      # kleines Vorschaufenster in den Windows-Einstellungen: nicht unterstützt
    if mode == "config":
        # Einstellungen = App-Fenster öffnen (Lumen notfalls starten)
        if not signal_running_instance("open_ui"):
            import subprocess
            exe = os.path.join(os.path.dirname(sys.executable), "Lumen.exe")
            if os.path.exists(exe):
                subprocess.Popen([exe])
        sys.exit(0)
    if mode == "run":
        READONLY = True
        App(screensaver=True).run()
        sys.exit(0)
    window_mode = "--window" in sys.argv
    if "--cleanup" in sys.argv:          # beim Deinstallieren: Bildschirmschoner-Eintrag entfernen
        desktop_safe(lambda: desktop.set_screensaver(False))
        sys.exit(0)
    if "--quit" in sys.argv:
        signal_running_instance("quit")
        sys.exit(0)
    if "--ui" in sys.argv:
        if not signal_running_instance("open_ui"):
            print("Lumen läuft nicht.")
        sys.exit(0)
    if not window_mode and not single_instance():
        # läuft schon -> nur das App-Fenster öffnen
        signal_running_instance("open_ui")
        sys.exit(0)
    # Läuft noch die alte Version unter dem Namen "PulseWall"? Dann beenden.
    old_inst = os.path.join(os.path.dirname(paths.DATA_DIR), "PulseWall", "instance.json")
    if not window_mode and os.path.exists(old_inst):
        if signal_running_instance("quit", old_inst, "X-PulseWall-Token"):
            time.sleep(1.5)
    App(window_mode=window_mode).run()
