"""RGB-Sync: Tastatur, Maus, LED-Streifen und Lampen leuchten im Takt und in den Cover-Farben.

Unterstützt:
- OpenRGB (fast alle RGB-Hardware: Corsair, ASUS, MSI, Logitech, LED-Streifen …) – OpenRGB muss laufen,
  mit eingeschaltetem "SDK Server" (Standard-Port 6742).
- Razer Chroma (Razer Synapse muss installiert sein).
- Philips Hue (Bridge im selben Netz, einmal den Knopf auf der Bridge drücken).
"""
import json
import os
import threading
import time
import urllib.request

import paths

HUE_FILE = os.path.join(paths.DATA_DIR, "hue.json")


def _clamp(v):
    return max(0.0, min(1.0, v))


def _http(method, url, body=None, timeout=3):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def rgb_to_xy(r, g, b):
    """Farbe für Philips Hue (CIE xy, mit Gamma-Korrektur)."""
    def lin(c):
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92
    r, g, b = lin(r), lin(g), lin(b)
    X = r * 0.664511 + g * 0.154324 + b * 0.162028
    Y = r * 0.283881 + g * 0.668433 + b * 0.047685
    Z = r * 0.000088 + g * 0.072310 + b * 0.986039
    s = X + Y + Z
    if s <= 0:
        return [0.3227, 0.329]
    return [round(X / s, 4), round(Y / s, 4)]


# ---------------------------------------------------------------- Geräte

class OpenRGBBackend:
    name = "OpenRGB"

    def __init__(self):
        self.client = None
        self.devices = []
        self.status = "nicht verbunden"
        self._retry = 0.0

    def connect(self):
        if time.time() < self._retry:
            return False
        try:
            from openrgb import OpenRGBClient
            self.client = OpenRGBClient("127.0.0.1", 6742, "Lumen")
            self.devices = list(self.client.devices)
            for d in self.devices:
                try:
                    d.set_mode("direct")
                except Exception:
                    pass
            self.status = f"verbunden – {len(self.devices)} Gerät(e)"
            return True
        except Exception:
            self.client = None
            self.status = "OpenRGB nicht gefunden (läuft es mit SDK-Server?)"
            self._retry = time.time() + 10
            return False

    def send(self, frame):
        from openrgb.utils import RGBColor
        if self.client is None and not self.connect():
            return
        try:
            for d in self.devices:
                n = max(1, len(d.leds))
                cols = []
                for i in range(n):
                    c = frame.color_at(i / n)
                    cols.append(RGBColor(int(c[0] * 255), int(c[1] * 255), int(c[2] * 255)))
                d.set_colors(cols, fast=True)
        except Exception:
            self.client = None
            self.status = "Verbindung zu OpenRGB verloren"
            self._retry = time.time() + 5

    def close(self):
        try:
            if self.client:
                self.client.disconnect()
        except Exception:
            pass
        self.client = None


class RazerBackend:
    name = "Razer Chroma"
    DEVICES = ("keyboard", "mouse", "mousepad", "headset", "chromalink")

    def __init__(self):
        self.uri = None
        self.status = "nicht verbunden"
        self._retry = 0.0
        self._beat = 0.0

    def connect(self):
        if time.time() < self._retry:
            return False
        try:
            res = _http("POST", "http://localhost:54235/razer/chromasdk", {
                "title": "Lumen", "description": "Musikreaktives Live-Wallpaper",
                "author": {"name": "Lumen", "contact": "github.com"},
                "device_supported": list(self.DEVICES), "category": "application"})
            self.uri = res["uri"]
            time.sleep(1.0)   # Chroma braucht nach dem Anmelden einen Moment
            self.status = "verbunden"
            return True
        except Exception:
            self.uri = None
            self.status = "Razer Synapse / Chroma nicht gefunden"
            self._retry = time.time() + 15
            return False

    def send(self, frame):
        if self.uri is None and not self.connect():
            return
        c = frame.color_at(0.5)
        bgr = (int(c[2] * 255) << 16) | (int(c[1] * 255) << 8) | int(c[0] * 255)
        try:
            for dev in self.DEVICES:
                _http("PUT", f"{self.uri}/{dev}", {"effect": "CHROMA_STATIC", "param": {"color": bgr}}, timeout=1)
            if time.time() - self._beat > 5:
                self._beat = time.time()
                _http("PUT", f"{self.uri}/heartbeat", timeout=1)
        except Exception:
            self.uri = None
            self.status = "Verbindung zu Razer Chroma verloren"
            self._retry = time.time() + 5

    def close(self):
        if self.uri:
            try:
                _http("DELETE", self.uri, timeout=1)
            except Exception:
                pass
        self.uri = None


class HueBackend:
    name = "Philips Hue"

    def __init__(self):
        self.ip = None
        self.user = None
        self.lights = []
        self.status = "nicht verbunden"
        self._i = 0
        self._last_list = 0.0
        self._load()

    def _load(self):
        try:
            with open(HUE_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
            self.ip, self.user = d.get("ip"), d.get("user")
            if self.ip and self.user:
                self.status = f"Bridge {self.ip}"
        except Exception:
            pass

    @property
    def paired(self):
        return bool(self.ip and self.user)

    def pair(self, seconds=30):
        """Sucht die Bridge und wartet, bis der Knopf darauf gedrückt wird."""
        self.status = "Suche Hue Bridge …"
        try:
            found = _http("GET", "https://discovery.meethue.com/", timeout=5) or []
            ip = found[0]["internalipaddress"] if found else None
        except Exception:
            ip = None
        if not ip:
            self.status = "Keine Hue Bridge im Netz gefunden"
            return False
        self.status = "Drück jetzt den runden Knopf auf der Hue Bridge …"
        end = time.time() + seconds
        while time.time() < end:
            try:
                res = _http("POST", f"http://{ip}/api", {"devicetype": "lumen#pc"})
                if res and "success" in res[0]:
                    self.ip, self.user = ip, res[0]["success"]["username"]
                    os.makedirs(paths.DATA_DIR, exist_ok=True)
                    with open(HUE_FILE, "w", encoding="utf-8") as f:
                        json.dump({"ip": self.ip, "user": self.user}, f)
                    self.status = f"Verbunden mit Bridge {ip}"
                    return True
            except Exception:
                pass
            time.sleep(1.0)
        self.status = "Knopf nicht gedrückt – nochmals versuchen"
        return False

    def unpair(self):
        self.ip = self.user = None
        self.lights = []
        try:
            os.remove(HUE_FILE)
        except OSError:
            pass
        self.status = "nicht verbunden"

    def send(self, frame):
        if not self.paired:
            return
        try:
            if not self.lights or time.time() - self._last_list > 120:
                self._last_list = time.time()
                lights = _http("GET", f"http://{self.ip}/api/{self.user}/lights") or {}
                self.lights = [k for k, v in lights.items()
                               if v.get("state", {}).get("reachable", True) and "xy" in v.get("state", {})]
                self.status = f"verbunden – {len(self.lights)} Lampe(n)"
            if not self.lights:
                return
            # Lampen nacheinander (die Bridge verträgt ca. 10 Befehle pro Sekunde)
            lid = self.lights[self._i % len(self.lights)]
            pos = (self._i % len(self.lights)) / len(self.lights)
            self._i += 1
            c = frame.color_at(pos)
            bri = int(40 + 214 * _clamp(max(c)))
            _http("PUT", f"http://{self.ip}/api/{self.user}/lights/{lid}/state",
                  {"on": True, "xy": rgb_to_xy(*c), "bri": bri, "transitiontime": 1}, timeout=1)
        except Exception:
            self.status = f"Bridge {self.ip} nicht erreichbar"
            self.lights = []

    def close(self):
        pass


# ---------------------------------------------------------------- Farbberechnung

class Frame:
    """Ein Moment der Musik: Farben aus dem Cover, Helligkeit aus Bass, Spektrum und Beat."""

    def __init__(self, colors, spectrum, bass, beat, t, brightness):
        self.colors, self.spectrum, self.bass, self.beat, self.t = colors, spectrum, bass, beat, t
        self.brightness = brightness

    def color_at(self, x):
        """x: 0..1 entlang des Geräts (z.B. von links nach rechts über die Tastatur)."""
        cols = self.colors
        ph = (x + self.t * 0.05) % 1.0 * 3.0
        i = int(ph) % 3
        f = ph - int(ph)
        a, b = cols[i], cols[(i + 1) % 3]
        c = [a[k] + (b[k] - a[k]) * f for k in range(3)]
        n = len(self.spectrum)
        band = float(self.spectrum[min(n - 1, int(x * (n - 1)))]) if n else 0.0
        level = 0.25 + 0.45 * self.bass + 0.3 * band
        c = [v * level for v in c]
        if self.beat > 0.05:   # kurzer heller Blitz auf dem Beat
            c = [v + (1.0 - v) * self.beat * 0.45 for v in c]
        return [_clamp(v * self.brightness) for v in c]


class RGBSync:
    def __init__(self):
        self.backends = {"openrgb": OpenRGBBackend(), "razer": RazerBackend(), "hue": HueBackend()}
        self.enabled = {"openrgb": False, "razer": False, "hue": False}
        self.brightness = 1.0
        self._frame = None
        self._lock = threading.Lock()
        self._stop = False
        self._threads = {}
        self.pairing = False

    def set_enabled(self, name, on):
        on = bool(on)
        if self.enabled.get(name) == on:
            return
        self.enabled[name] = on
        if on and name not in self._threads:
            th = threading.Thread(target=self._loop, args=(name,), daemon=True)
            self._threads[name] = th
            th.start()

    def update(self, colors, spectrum, bass, beat, t):
        with self._lock:
            self._frame = Frame(colors, list(spectrum), bass, beat, t, self.brightness)

    def pair_hue(self):
        if self.pairing:
            return
        self.pairing = True

        def run():
            try:
                self.backends["hue"].pair()
            finally:
                self.pairing = False
        threading.Thread(target=run, daemon=True).start()

    def status(self):
        return {k: {"enabled": self.enabled[k], "status": b.status if self.enabled[k] or k == "hue" else "aus",
                    **({"paired": b.paired, "pairing": self.pairing} if k == "hue" else {})}
                for k, b in self.backends.items()}

    def _loop(self, name):
        b = self.backends[name]
        rate = {"openrgb": 1 / 30, "razer": 1 / 15, "hue": 0.12}[name]
        while not self._stop:
            if not self.enabled[name]:
                if name in self._threads:
                    b.close()
                    del self._threads[name]
                return
            with self._lock:
                fr = self._frame
            if fr is not None:
                try:
                    b.send(fr)
                except Exception as e:
                    b.status = f"Fehler: {e}"
            time.sleep(rate)

    def stop(self):
        self._stop = True
        for b in self.backends.values():
            try:
                b.close()
            except Exception:
                pass

