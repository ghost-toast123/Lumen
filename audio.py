"""Audio: Systemton per WASAPI-Loopback abgreifen und in Frequenzbänder zerlegen."""
import threading
import time
import numpy as np

N_BANDS = 64
FFT_SIZE = 2048


class Analyzer:
    """Macht aus rohen Samples ein geglättetes 64-Band-Spektrum plus Bass/Mitten/Höhen/Beat."""

    def __init__(self, rate=48000):
        self.rate = rate
        self.window = np.hanning(FFT_SIZE).astype(np.float32)
        self._make_bands(rate)
        self.spectrum = np.zeros(N_BANDS, np.float32)
        self.history = np.zeros((64, N_BANDS), np.float32)
        self.bass = self.mid = self.high = self.level = 0.0
        self.beat = 0.0
        self.travel = 0.0
        self._bass_avg = 0.0
        self._bass_prev = 0.0
        self._bass_peak = 1e-6
        self._last_beat = 0.0
        self.beat_count = 0
        self.bpm = 0.0            # erkanntes Tempo (0 = unbekannt)
        self.bpm_conf = 0.0
        self.energy = 0.0         # durchschnittliche Lautheit der letzten ~10 s
        self._env = []            # (Zeit, Onset-Stärke) für die Tempo-Erkennung
        self._tempo_t = 0.0
        self._peak_db = -30.0
        self._hist_acc = 0.0
        self.sensitivity = 1.0  # 0.5 .. 2.0

    def _make_bands(self, rate):
        freqs = np.fft.rfftfreq(FFT_SIZE, 1.0 / rate)
        edges = np.geomspace(30.0, min(16000.0, rate / 2 - 1), N_BANDS + 1)
        self.band_idx = []
        for lo, hi in zip(edges[:-1], edges[1:]):
            i0 = int(np.searchsorted(freqs, lo))
            i1 = max(i0 + 1, int(np.searchsorted(freqs, hi)))
            self.band_idx.append((i0, i1))
        self.tilt = np.linspace(0.0, 14.0, N_BANDS).astype(np.float32)  # Höhen etwas anheben

    def _estimate_tempo(self, now):
        bpm, conf = _tempo_from_envelope(self._env, now)
        if bpm > 0 and conf > 1.3:
            # weich nachführen, Sprünge auf doppeltes/halbes Tempo vermeiden
            if self.bpm > 0 and abs(bpm - self.bpm) / self.bpm < 0.08:
                self.bpm += (bpm - self.bpm) * 0.3
            else:
                self.bpm = bpm
        self.bpm_conf = conf

    def set_rate(self, rate):
        if rate != self.rate:
            self.rate = rate
            self._make_bands(rate)

    def update(self, samples, dt, now):
        dt = max(1e-3, min(dt, 0.1))
        if samples is None or len(samples) < FFT_SIZE:
            target = np.zeros(N_BANDS, np.float32)
            bass_e = 0.0
        else:
            x = samples[-FFT_SIZE:] * self.window
            mag = np.abs(np.fft.rfft(x)) / (FFT_SIZE / 4.0)
            bands = np.array([mag[a:b].max() for a, b in self.band_idx], np.float32)
            bass_e = float((bands[:7] ** 2).sum())
            db = 20.0 * np.log10(bands + 1e-9) + self.tilt
            # automatische Verstärkung: leise Quellen werden angehoben
            frame_peak = float(db.max())
            if frame_peak > self._peak_db:
                self._peak_db += (frame_peak - self._peak_db) * min(1.0, dt * 8.0)
            else:
                self._peak_db += (frame_peak - self._peak_db) * min(1.0, dt * 0.25)
            gain = float(np.clip(-6.0 - self._peak_db, 0.0, 30.0))
            sens_db = 20.0 * np.log10(self.sensitivity)
            target = np.clip((db + gain + sens_db + 62.0) / 56.0, 0.0, 1.0).astype(np.float32)
            if frame_peak < -95.0:  # echte Stille
                target[:] = 0.0

        # Glättung: schnell hoch, langsam runter
        up = 1.0 - np.exp(-dt * 30.0)
        down = 1.0 - np.exp(-dt * 7.0)
        k = np.where(target > self.spectrum, up, down).astype(np.float32)
        self.spectrum += (target - self.spectrum) * k

        s = self.spectrum
        self.bass = float(s[:7].mean())
        self.mid = float(s[7:32].mean())
        self.high = float(s[32:].mean())
        self.level = float(s.mean())

        # Beat-Erkennung: plötzlicher Anstieg der Bass-Energie gegenüber dem Durchschnitt
        self._bass_peak = max(bass_e, self._bass_peak * float(np.exp(-dt * 0.3)), 1e-6)
        rising = bass_e > self._bass_prev
        # Tempo-Erkennung: Onset-Stärke sammeln und regelmässig auswerten
        onset = max(0.0, bass_e - self._bass_prev) / self._bass_peak
        self._env.append((now, onset))
        if self._env and now - self._env[0][0] > 10.0:
            self._env = [e for e in self._env if now - e[0] <= 8.0]
        if now - self._tempo_t > 1.5:
            self._tempo_t = now
            self._estimate_tempo(now)
        self.energy += (self.level - self.energy) * min(1.0, dt * 0.1)
        # Mindestabstand zwischen zwei Beats: aus dem Tempo, sonst 0.22 s
        min_gap = 0.22
        if self.bpm > 0 and self.bpm_conf > 1.6:
            min_gap = max(0.22, 0.55 * 60.0 / self.bpm)
        if (rising and bass_e > self._bass_avg * 1.8 and bass_e > self._bass_peak * 0.12
                and now - self._last_beat > min_gap):
            self.beat = 1.0
            self._last_beat = now
            self.beat_count += 1
        self._bass_avg += (bass_e - self._bass_avg) * min(1.0, dt * 3.0)
        self._bass_prev = bass_e
        self.beat *= float(np.exp(-dt * 5.0))

        self.travel += dt * (0.04 + 0.35 * self.bass + 0.25 * self.beat)

        # Verlauf (für die Voxel-Landschaft) ca. 20x pro Sekunde weiterschieben
        self._hist_acc += dt
        if self._hist_acc >= 0.05:
            self._hist_acc = 0.0
            self.history = np.roll(self.history, 1, axis=0)
            self.history[0] = self.spectrum


def _tempo_from_envelope(env, now, fs=50.0, span=8.0):
    """Schätzt das Tempo (BPM) per Autokorrelation der Onset-Stärke. Gibt (bpm, Sicherheit) zurück."""
    if len(env) < 40:
        return 0.0, 0.0
    n = int(span * fs)
    grid = np.zeros(n, np.float32)
    t0 = now - span
    for t, o in env:
        i = int((t - t0) * fs)
        if 0 <= i < n:
            grid[i] = max(grid[i], o)
    if grid.max() <= 0:
        return 0.0, 0.0
    g = grid - grid.mean()
    ac = np.correlate(g, g, mode="full")[n - 1:]
    lo, hi = int(fs * 60 / 190), int(fs * 60 / 60)
    lags = np.arange(lo, hi)
    bpms = 60.0 * fs / lags
    weight = np.exp(-0.5 * (np.log2(bpms / 120.0) / 0.9) ** 2)   # bevorzugt übliche Tempi um 120
    score = ac[lo:hi] * weight
    k = int(np.argmax(score))
    conf = float(score[k] / (np.mean(np.abs(score)) + 1e-9))
    return float(bpms[k]), conf


class LoopbackCapture:
    """Liest den Systemton (alles was aus den Lautsprechern kommt) per WASAPI-Loopback."""

    def __init__(self):
        self.buffer = np.zeros(FFT_SIZE * 2, np.float32)
        self.lock = threading.Lock()
        self.rate = 48000
        self.device_name = None
        self.last_data = 0.0
        self._pa = None
        self._stream = None
        self._stop = False
        self._thread = threading.Thread(target=self._watch, daemon=True)

    def start(self):
        self._thread.start()

    def stop(self):
        self._stop = True
        self._close()
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                pass

    def get_samples(self):
        with self.lock:
            if time.time() - self.last_data > 0.25:
                return None  # nichts läuft gerade
            return self.buffer.copy()

    def _callback(self, in_data, frame_count, time_info, status):
        import pyaudiowpatch as pyaudio
        data = np.frombuffer(in_data, dtype=np.float32)
        ch = self._channels
        if ch > 1:
            data = data.reshape(-1, ch).mean(axis=1)
        n = len(data)
        with self.lock:
            if n >= len(self.buffer):
                self.buffer[:] = data[-len(self.buffer):]
            else:
                self.buffer = np.roll(self.buffer, -n)
                self.buffer[-n:] = data
            self.last_data = time.time()
        return (None, pyaudio.paContinue)

    def _close(self):
        if self._stream is not None:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                pass
            self._stream = None

    def _open(self):
        import pyaudiowpatch as pyaudio
        if self._pa is None:
            self._pa = pyaudio.PyAudio()
        dev = self._pa.get_default_wasapi_loopback()
        self._channels = int(dev["maxInputChannels"]) or 2
        self.rate = int(dev["defaultSampleRate"])
        self._stream = self._pa.open(
            format=pyaudio.paFloat32,
            channels=self._channels,
            rate=self.rate,
            frames_per_buffer=512,
            input=True,
            input_device_index=dev["index"],
            stream_callback=self._callback,
        )
        self.last_data = max(self.last_data, time.time() - 0.3)
        if dev["name"] != self.device_name:
            print(f"[Audio] Höre auf: {dev['name']} ({self.rate} Hz, {self._channels} Kanäle)")
        self.device_name = dev["name"]

    def _watch(self):
        while not self._stop:
            try:
                if self._stream is None:
                    self._open()
                elif time.time() - self.last_data > 5.0:
                    # Seit 5 s kein Ton: evtl. wurde das Ausgabegerät gewechselt
                    # (z.B. Kopfhörer eingesteckt). Neu verbinden -> nimmt das aktuelle Standardgerät.
                    self._close()
                    if self._pa is not None:
                        self._pa.terminate()
                        self._pa = None
                    self._open()
            except Exception as e:
                print("[Audio] Fehler:", e)
                self._close()
                if self._pa is not None:
                    try:
                        self._pa.terminate()
                    except Exception:
                        pass
                    self._pa = None
            for _ in range(30):
                if self._stop:
                    return
                time.sleep(0.1)
