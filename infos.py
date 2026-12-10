"""Desktop-Infos im Lumen-Stil: Wetter (Open-Meteo, ohne Konto) und ein Countdown."""
import datetime
import json
import threading
import time
import urllib.parse
import urllib.request

WMO = {0: "klar", 1: "meist klar", 2: "leicht bewölkt", 3: "bewölkt", 45: "Nebel", 48: "Raureif-Nebel",
       51: "Nieselregen", 53: "Nieselregen", 55: "starker Niesel", 56: "gefrierender Niesel", 57: "gefrierender Niesel",
       61: "leichter Regen", 63: "Regen", 65: "starker Regen", 66: "Eisregen", 67: "Eisregen",
       71: "leichter Schnee", 73: "Schnee", 75: "starker Schnee", 77: "Schneegriesel",
       80: "Regenschauer", 81: "Regenschauer", 82: "heftige Schauer", 85: "Schneeschauer", 86: "Schneeschauer",
       95: "Gewitter", 96: "Gewitter mit Hagel", 99: "Gewitter mit Hagel"}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Lumen"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read().decode("utf-8"))


class Weather:
    def __init__(self):
        self.city = ""
        self.text = ""
        self.status = ""
        self._loc = None
        self._next = 0.0
        self._busy = False

    def set_city(self, city):
        city = (city or "").strip()
        if city != self.city:
            self.city, self._loc, self.text, self._next = city, None, "", 0.0

    def tick(self):
        if not self.city or self._busy or time.time() < self._next:
            return
        self._busy = True
        threading.Thread(target=self._fetch, daemon=True).start()

    def _fetch(self):
        try:
            if self._loc is None:
                q = urllib.parse.urlencode({"name": self.city, "count": 1, "language": "de"})
                res = _get(f"https://geocoding-api.open-meteo.com/v1/search?{q}").get("results") or []
                if not res:
                    self.status = f"Ort «{self.city}» nicht gefunden"
                    self._next = time.time() + 600
                    return
                r0 = res[0]
                self._loc = (r0["latitude"], r0["longitude"], r0.get("name", self.city))
            lat, lon, name = self._loc
            q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "timezone": "auto",
                                        "current": "temperature_2m,weather_code"})
            cur = _get(f"https://api.open-meteo.com/v1/forecast?{q}")["current"]
            self.text = f"{name}  {round(cur['temperature_2m'])}°  {WMO.get(cur['weather_code'], '')}"
            self.status = "ok"
            self._next = time.time() + 20 * 60
        except Exception as e:
            self.status = "Wetter nicht erreichbar"
            print("[Wetter]", e)
            self._next = time.time() + 300
        finally:
            self._busy = False


def countdown_text(name, when, now=None):
    """'Match in 3 Tagen 4 Std' – when: 'JJJJ-MM-TT' oder 'JJJJ-MM-TTTHH:MM'."""
    if not name or not when:
        return ""
    try:
        target = datetime.datetime.fromisoformat(when)
    except ValueError:
        return ""
    now = now or datetime.datetime.now()
    if "T" not in when and " " not in when:          # nur Datum: in Kalendertagen zählen
        days = (target.date() - now.date()).days
        if days < 0:
            return ""
        return f"{name} heute!" if days == 0 else (f"{name} morgen" if days == 1 else f"{name} in {days} Tagen")
    d = target - now
    secs = int(d.total_seconds())
    if secs <= 0:
        return f"{name}: jetzt!" if secs > -6 * 3600 else ""
    days, rest = divmod(secs, 86400)
    hours, rest = divmod(rest, 3600)
    mins = rest // 60
    if days >= 2:
        return f"{name} in {days} Tagen"
    if days == 1:
        return f"{name} in 1 Tag {hours} Std"
    if hours >= 1:
        return f"{name} in {hours} Std {mins} Min"
    return f"{name} in {mins} Min"
