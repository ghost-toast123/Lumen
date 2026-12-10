"""Erkennt, welcher Song gerade läuft – über die Windows-Mediensteuerung (SMTC).

Funktioniert mit allem, was in Windows das Medien-Popup (Lautstärke-Overlay) füllt:
Spotify, Apple Music, YouTube/SoundCloud im Browser, VLC usw.
"""
import asyncio
import datetime
import threading
import time

try:
    from winrt.windows.media.control import (
        GlobalSystemMediaTransportControlsSessionManager as MediaManager,
    )
    AVAILABLE = True
except Exception as _e:  # Paket fehlt oder kein Windows
    MediaManager = None
    AVAILABLE = False
    print("[Medien] Songerkennung nicht verfügbar:", _e)

PLAYING = 4


async def _read_thumbnail(ref):
    """Liest das Albumcover (IRandomAccessStreamReference) als Bytes."""
    from winrt.windows.storage.streams import Buffer, DataReader, InputStreamOptions
    stream = await ref.open_read_async()
    size = int(stream.size)
    if size <= 0 or size > 20_000_000:
        return None
    buf = Buffer(size)
    await stream.read_async(buf, size, InputStreamOptions.READ_AHEAD)
    n = int(buf.length)
    try:
        return bytes(memoryview(buf))[:n]
    except Exception:
        pass
    reader = DataReader.from_buffer(buf)
    try:
        arr = bytearray(n)
        reader.read_bytes(arr)
        return bytes(arr)
    except Exception:
        return bytes(reader.read_bytes(n))


def _seconds(td):
    if td is None:
        return 0.0
    if isinstance(td, datetime.timedelta):
        return td.total_seconds()
    # ältere winrt-Versionen: TimeSpan mit .duration in 100-ns-Einheiten
    return getattr(td, "duration", 0) / 1e7


class MediaWatcher:
    def __init__(self):
        self._lock = threading.Lock()
        self.title = self.artist = self.album = ""
        self.duration = 0.0
        self.playing = False
        self.app = ""
        self.has_timeline = False
        self._pos = 0.0          # zuletzt gemeldete Position
        self._pos_clock = 0.0    # time.monotonic(), zu der _pos galt
        self._last_reported = None
        self._stop = False
        self._started = False
        self._cmds = []
        self.thumb_id = 0
        self.thumb_data = None
        self._thumb_tries = 0

    def start(self):
        if AVAILABLE and not self._started:
            self._started = True
            threading.Thread(target=lambda: asyncio.run(self._loop()), daemon=True).start()

    def stop(self):
        self._stop = True

    @property
    def track_key(self):
        with self._lock:
            if not self.title:
                return None
            return f"{self.artist}|{self.title}"

    def control(self, cmd):
        """Wiedergabe steuern: 'playpause', 'next' oder 'prev' (wirkt auf Spotify, YouTube usw.)."""
        if cmd in ("playpause", "next", "prev"):
            with self._lock:
                self._cmds.append(cmd)

    def thumbnail(self):
        with self._lock:
            return self.thumb_id, self.thumb_data

    def snapshot(self):
        with self._lock:
            return {
                "title": self.title, "artist": self.artist, "album": self.album,
                "duration": self.duration, "playing": self.playing, "app": self.app,
            }

    def position(self):
        """Aktuelle Wiedergabeposition in Sekunden (zwischen den Meldungen hochgerechnet)."""
        with self._lock:
            if self.playing:
                return self._pos + (time.monotonic() - self._pos_clock)
            return self._pos

    async def _loop(self):
        manager = None
        props_t = 0.0
        while not self._stop:
            try:
                if manager is None:
                    manager = await MediaManager.request_async()
                session = manager.get_current_session()
                with self._lock:
                    cmds, self._cmds = self._cmds, []
                if session is not None:
                    for cmd in cmds:
                        try:
                            if cmd == "playpause":
                                await session.try_toggle_play_pause_async()
                            elif cmd == "next":
                                await session.try_skip_next_async()
                            elif cmd == "prev":
                                await session.try_skip_previous_async()
                        except Exception as e:
                            print("[Medien] Steuerung fehlgeschlagen:", e)
                if session is None:
                    with self._lock:
                        self.title = ""
                        self.playing = False
                else:
                    now = time.monotonic()
                    if now - props_t > 1.0:
                        props_t = now
                        props = await session.try_get_media_properties_async()
                        title = props.title or ""
                        artist = props.artist or ""
                        album = props.album_title or ""
                        with self._lock:
                            if title != self.title or artist != self.artist:
                                # neuer Song: eigene Uhr starten, falls die App keine Zeit meldet
                                self._pos = 0.0
                                self._pos_clock = time.monotonic()
                                self._last_reported = None
                                self._thumb_tries = 0
                                self.thumb_data = None
                                self.thumb_id += 1
                            self.title, self.artist, self.album = title, artist, album
                            self.app = session.source_app_user_model_id or ""
                            tries = self._thumb_tries
                        # Cover laden; manche Apps liefern es erst nach ein paar Sekunden,
                        # deshalb einige Male nachfragen (beim 4. Mal nochmals, falls es sich geändert hat)
                        if title and tries < 6:
                            data = None
                            if self.thumb_data is None or tries == 3:
                                try:
                                    data = await _read_thumbnail(props.thumbnail) if props.thumbnail else None
                                except Exception as e:
                                    print("[Medien] Cover nicht lesbar:", e)
                            with self._lock:
                                self._thumb_tries += 1
                                if data and data != self.thumb_data:
                                    self.thumb_data = data
                                    self.thumb_id += 1

                    info = session.get_playback_info()
                    playing = info is not None and int(info.playback_status) == PLAYING
                    tl = session.get_timeline_properties()
                    end = _seconds(tl.end_time) - _seconds(tl.start_time) if tl else 0.0
                    with self._lock:
                        if playing != self.playing:
                            # Uhr beim Pausieren/Fortsetzen anhalten bzw. weiterlaufen lassen
                            self._pos = self.position_unlocked()
                            self._pos_clock = time.monotonic()
                            self.playing = playing
                        self.duration = end if end > 0 else 0.0
                        self.has_timeline = end > 0
                        if tl and end > 0:
                            reported = _seconds(tl.position)
                            updated = tl.last_updated_time
                            stamp = (reported, str(updated))
                            if stamp != self._last_reported:
                                self._last_reported = stamp
                                pos = reported
                                if playing and isinstance(updated, datetime.datetime):
                                    age = (datetime.datetime.now(datetime.timezone.utc) - updated).total_seconds()
                                    if 0 <= age < 30:
                                        pos += age
                                # nur übernehmen, wenn es merklich abweicht (verhindert Zittern)
                                if abs(pos - self.position_unlocked()) > 0.35:
                                    self._pos = pos
                                    self._pos_clock = time.monotonic()
            except Exception as e:
                print("[Medien] Fehler:", e)
                manager = None
                await asyncio.sleep(2.0)
            await asyncio.sleep(0.25)

    def position_unlocked(self):
        if self.playing:
            return self._pos + (time.monotonic() - self._pos_clock)
        return self._pos
