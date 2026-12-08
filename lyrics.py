"""Songtexte: zeitlich passende (synchronisierte) Texte von LRCLIB holen und parsen.

LRCLIB (https://lrclib.net) ist eine freie Datenbank für synchronisierte Songtexte.
Die Texte werden zur Laufzeit geladen und lokal zwischengespeichert.
"""
import hashlib
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request

import paths

API = "https://lrclib.net/api"
USER_AGENT = "Lumen/1.0 (private desktop wallpaper)"
CACHE_DIR = paths.LYRICS_CACHE

_TIME = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
_WORDTAG = re.compile(r"<\d+:\d+(?:[.:]\d+)?>")
_OFFSET = re.compile(r"\[offset:\s*([+-]?\d+)\]", re.I)
_JUNK = re.compile(
    r"\s*[\(\[][^\)\]]*(official|video|audio|lyric|lyrics|visualizer|hd|4k|remaster|mv|clip|live)[^\)\]]*[\)\]]",
    re.I)


def parse_lrc(text):
    """LRC-Text -> sortierte Liste von (sekunden, zeile)."""
    if not text:
        return []
    offset = 0.0
    m = _OFFSET.search(text)
    if m:
        offset = int(m.group(1)) / 1000.0
    out = []
    for raw in text.splitlines():
        stamps = _TIME.findall(raw)
        if not stamps:
            continue
        line = _TIME.sub("", raw)
        line = _WORDTAG.sub("", line).strip()
        for mm, ss in stamps:
            t = int(mm) * 60 + float(ss.replace(":", "."))
            out.append((max(0.0, t - offset), line))
    out.sort(key=lambda x: x[0])
    return out


_SUFFIX = re.compile(r"\b(remaster(ed)?|live|version|edit|mix|remix|radio|mono|stereo|acoustic|instrumental)\b", re.I)
BROWSERS = ("chrome", "msedge", "firefox", "opera", "brave", "vivaldi", "arc")


def clean_track(title, artist, app=""):
    """Räumt typische YouTube-/Browser-Titel auf: 'Artist - Song (Official Video)' usw."""
    title = (title or "").strip()
    artist = (artist or "").strip()
    from_browser = any(b in (app or "").lower() for b in BROWSERS)
    artist = re.sub(r"\s*-\s*Topic$", "", artist)
    artist = re.sub(r"VEVO$", "", artist).strip()
    title = _JUNK.sub("", title).strip()
    title = re.sub(r"\s*\|.*$", "", title).strip()          # "Song | Channel"
    if " - " in title:
        left, right = title.split(" - ", 1)
        if _SUFFIX.search(right):
            title = left.strip()                              # "Song - Remastered 2011"
        elif (not artist or from_browser
              or artist.lower().replace(" ", "") in left.lower().replace(" ", "")):
            artist, title = left.strip(), right.strip()       # YouTube: "Künstler - Song"
    title = re.sub(r"\s*[\(\[]?\s*(feat\.?|ft\.?)\s.*$", "", title, flags=re.I).strip()
    artist = re.split(r"\s*(?:,| feat\.? | ft\.? )\s*", artist, flags=re.I)[0].strip()
    return title, artist


def _get(path, params):
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def fetch_lyrics(title, artist, album="", duration=0.0, app=""):
    """Gibt (zeilen, quelle) zurück. zeilen ist [] wenn nichts Synchronisiertes gefunden wurde."""
    title, artist = clean_track(title, artist, app)
    if not title:
        return []
    key = hashlib.sha1(f"{artist}|{title}".lower().encode()).hexdigest()
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_file = os.path.join(CACHE_DIR, key + ".json")
    try:
        with open(cache_file, "r", encoding="utf-8") as f:
            c = json.load(f)
        # "nichts gefunden" nur einen Tag merken, dann erneut versuchen
        if c.get("synced") or time.time() - c.get("ts", 0) < 86400:
            return parse_lrc(c.get("synced"))
    except Exception:
        pass

    synced = None
    attempts = []
    if artist:
        p = {"track_name": title, "artist_name": artist}
        if album:
            p["album_name"] = album
        if duration > 0:
            p["duration"] = int(round(duration))
        attempts.append(("get", p))
        attempts.append(("get", {"track_name": title, "artist_name": artist}))
    for path, params in attempts:
        res = _get(path, params)
        if res and res.get("syncedLyrics"):
            synced = res["syncedLyrics"]
            break
    if not synced:
        q = {"track_name": title}
        if artist:
            q["artist_name"] = artist
        res = _get("search", q) or []
        if not res and artist:
            res = _get("search", {"q": f"{artist} {title}"}) or []
        cands = [r for r in res if r.get("syncedLyrics")]
        if duration > 0:
            cands.sort(key=lambda r: abs((r.get("duration") or 0) - duration))
        if cands and (duration <= 0 or abs((cands[0].get("duration") or 0) - duration) < 8):
            synced = cands[0]["syncedLyrics"]

    try:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump({"synced": synced, "ts": time.time(), "title": title, "artist": artist}, f)
    except Exception:
        pass
    return parse_lrc(synced)


class LyricsManager:
    """Lädt Songtexte im Hintergrund, damit das Wallpaper nie ruckelt."""

    def __init__(self):
        self.lines = []
        self.track_key = None
        self.status = "idle"  # idle | loading | ok | none | error
        self._lock = threading.Lock()

    def request(self, key, title, artist, album, duration, app=""):
        with self._lock:
            self.track_key = key
            self.lines = []
            self.status = "loading"
        threading.Thread(target=self._load, args=(key, title, artist, album, duration, app), daemon=True).start()

    def _load(self, key, title, artist, album, duration, app):
        try:
            lines = fetch_lyrics(title, artist, album, duration, app)
            status = "ok" if lines else "none"
        except Exception as e:
            print("[Songtext] Fehler:", e)
            lines, status = [], "error"
        with self._lock:
            if key == self.track_key:  # Song hat sich inzwischen nicht geändert
                self.lines = lines
                self.status = status
                print(f"[Songtext] {title} – {artist}: {status} ({len(lines)} Zeilen)")

    def get(self):
        with self._lock:
            return self.lines, self.status
