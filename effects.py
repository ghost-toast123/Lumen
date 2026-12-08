"""Zusätzliche Logik für einzelne Szenen (z.B. wann Feuerwerksraketen zünden)."""
import random

import numpy as np

MAX_BURSTS = 8


class Fireworks:
    def __init__(self, aspect=16 / 9):
        self.aspect = aspect
        self.bursts = []          # [x, y, t0, farbe, grösse, typ]
        self.last = -10.0

    def update(self, t, beat_now, level, bass):
        """beat_now: True im Frame, in dem ein Beat erkannt wurde."""
        quiet_gap = 1.3 if level > 0.05 else 3.0
        if (beat_now and t - self.last > 0.14) or t - self.last > quiet_gap:
            self.last = t
            x = random.uniform(-0.42, 0.42) * self.aspect
            y = random.uniform(0.02, 0.33)
            self.bursts.append([x, y, t, random.random(), 0.8 + 0.6 * bass + random.uniform(0, 0.3),
                                1.0 if random.random() < 0.3 else 0.0])
            self.bursts = self.bursts[-MAX_BURSTS:]

    def uniforms(self):
        a = np.zeros((MAX_BURSTS, 4), np.float32)
        b = np.zeros((MAX_BURSTS, 4), np.float32)
        a[:, 2] = -100.0          # leere Plätze: lange vorbei
        for i, (x, y, t0, hue, size, typ) in enumerate(self.bursts):
            a[i] = (x, y, t0, hue)
            b[i] = (size, typ, 0, 0)
        return {"uBursts": a, "uBurstsB": b}
