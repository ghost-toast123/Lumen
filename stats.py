"""Hör-Statistik: welche Songs und Künstler du am meisten hörst (wie "Wrapped", nur lokal auf deinem PC)."""
import json
import os
import threading
import time
from collections import Counter, defaultdict

import paths

STATS_FILE = os.path.join(paths.DATA_DIR, "statistik.jsonl")
MIN_SECONDS = 30          # erst ab 30 s Hören zählt ein Song


class StatsTracker:
    def __init__(self):
        self.key = None
        self.title = self.artist = ""
        self.seconds = 0.0
        self.lock = threading.Lock()

    def update(self, key, title, artist, playing, dt):
        if key != self.key:
            self._flush()
            self.key, self.title, self.artist, self.seconds = key, title, artist, 0.0
        if key and playing:
            self.seconds += max(0.0, min(dt, 1.0))

    def _flush(self):
        if self.key and self.seconds >= MIN_SECONDS and self.title:
            rec = {"ts": int(time.time()), "title": self.title, "artist": self.artist,
                   "seconds": int(self.seconds)}
            try:
                os.makedirs(paths.DATA_DIR, exist_ok=True)
                with self.lock, open(STATS_FILE, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            except Exception as e:
                print("[Statistik]", e)

    def close(self):
        self._flush()
        self.key = None


def summary(period="week", now=None):
    now = now or time.time()
    since = {"week": now - 7 * 86400, "month": now - 30 * 86400, "year": now - 365 * 86400}.get(period, 0)
    songs, artists, secs_song, secs_artist = Counter(), Counter(), defaultdict(int), defaultdict(int)
    days = defaultdict(int)
    total = plays = 0
    try:
        with open(STATS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    r = json.loads(line)
                except Exception:
                    continue
                if r.get("ts", 0) < since:
                    continue
                k = (r.get("title", ""), r.get("artist", ""))
                songs[k] += 1
                secs_song[k] += r.get("seconds", 0)
                if r.get("artist"):
                    artists[r["artist"]] += 1
                    secs_artist[r["artist"]] += r.get("seconds", 0)
                total += r.get("seconds", 0)
                plays += 1
                days[time.strftime("%Y-%m-%d", time.localtime(r["ts"]))] += r.get("seconds", 0)
    except FileNotFoundError:
        pass
    return {
        "period": period, "plays": plays, "minutes": round(total / 60),
        "songs": [{"title": t, "artist": a, "plays": n, "minutes": round(secs_song[(t, a)] / 60)}
                  for (t, a), n in songs.most_common(10)],
        "artists": [{"artist": a, "plays": n, "minutes": round(secs_artist[a] / 60)} for a, n in artists.most_common(10)],
        "days": sorted(days.items())[-30:],
    }
