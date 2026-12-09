"""Songtext-Szenen: 'Kinetic' (fliegende Wörter + Voxel-Zerfall) und '3D-Tunnel'."""
import math
import random
import time

import numpy as np
import moderngl
from PIL import Image, ImageDraw, ImageFilter

from overlay import load_font, FONTS_BOLD, FONTS_SEMI, TextTex


def ease_out_back(k):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (k - 1) ** 3 + c1 * (k - 1) ** 2


def ease_out_cubic(k):
    return 1 - (1 - k) ** 3


def current_index(lines, pos):
    idx = -1
    for i, (ts, _) in enumerate(lines):
        if ts <= pos:
            idx = i
        else:
            break
    return idx


# ---------------------------------------------------------------- Wort-Texturen

class WordTex:
    """Ein einzelnes Wort als Textur (r = Schrift, g = Glow) plus Würfelraster für den Zerfall."""

    def __init__(self, ctx, word, font, blur, block):
        asc, desc = font.getmetrics()
        pad = int(blur * 3) + 2
        tw = int(font.getlength(word)) + 1
        w, h = tw + 2 * pad, asc + desc + 2 * pad
        img = Image.new("L", (w, h), 0)
        ImageDraw.Draw(img).text((pad, pad), word, font=font, fill=255)
        mask = np.asarray(img, np.uint8)
        glow = np.clip(np.asarray(img.filter(ImageFilter.GaussianBlur(blur)), np.float32) * 2.4, 0, 255)
        data = np.dstack([mask, glow.astype(np.uint8)])
        self.tex = ctx.texture((w, h), 2, np.ascontiguousarray(data).tobytes())
        self.tex.build_mipmaps()
        self.tex.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        self.w, self.h = w, h
        self.ink_h = asc + desc
        # Würfelraster: Mittelpunkte der Blöcke, die Schrift enthalten (relativ zur Texturmitte)
        b = max(2, int(block))
        hh, ww = (h // b) * b, (w // b) * b
        cells = mask[:hh, :ww].reshape(hh // b, b, ww // b, b).mean(axis=(1, 3))
        ys, xs = np.nonzero(cells > 70)
        pts = np.stack([(xs + 0.5) * b - w / 2, (ys + 0.5) * b - h / 2], axis=1).astype(np.float32)
        if len(pts) > 700:
            pts = pts[np.random.choice(len(pts), 700, replace=False)]
        self.blocks = pts
        self.block = b
        self.used = time.time()

    def release(self):
        self.tex.release()


WORD_VERT = """
#version 330
uniform vec2 uCenter;   // Pixel, y von oben
uniform vec2 uSize;     // Pixel
uniform float uRot;
uniform vec2 uScreen;
out vec2 vUv;
void main() {
    vec2 c = vec2(gl_VertexID & 1, (gl_VertexID >> 1) & 1);
    vUv = c;
    vec2 l = (c - 0.5) * uSize;
    float cs = cos(uRot), sn = sin(uRot);
    vec2 px = uCenter + vec2(cs * l.x - sn * l.y, sn * l.x + cs * l.y);
    gl_Position = vec4(px.x / uScreen.x * 2.0 - 1.0, 1.0 - px.y / uScreen.y * 2.0, 0.0, 1.0);
}
"""

WORD_FRAG = """
#version 330
in vec2 vUv;
uniform sampler2D uTex;
uniform float uAlpha, uSplit, uFlash, uGlow, uTint;
uniform vec3 uCol;
out vec4 fragColor;
void main() {
    float mR = texture(uTex, vUv + vec2(uSplit, 0.0)).r;
    float mG = texture(uTex, vUv).r;
    float mB = texture(uTex, vUv - vec2(uSplit, 0.0)).r;
    float g = texture(uTex, vUv).g;
    vec3 tint = mix(vec3(1.0), uCol, uTint);
    vec3 col = vec3(mR, mG, mB) * tint;
    col = mix(col, vec3(mG) * 1.3, uFlash);
    float a = max(mR, max(mG, mB));
    // Glow bei hellen Farben schwächer, dafür dunkler Schein hinter der Schrift (Lesbarkeit)
    float lum = dot(uCol, vec3(0.299, 0.587, 0.114));
    vec3 glow = uCol * g * uGlow * mix(0.65, 0.3, lum);
    fragColor = vec4((col + glow) * uAlpha, clamp(a + g * 0.75, 0.0, 1.0) * uAlpha);
}
"""

PART_VERT = """
#version 330
in vec2 iPos;
in vec2 iVel;
in float iSize;
in float iSpin;
in vec3 iCol;
in float iDelay;
uniform float uAge;
uniform vec2 uScreen;
uniform float uScale;   // Bildschirmhöhe / 1080
out vec3 vCol;
out vec2 vUv;
out float vA;
void main() {
    vec2 c = vec2(gl_VertexID & 1, (gl_VertexID >> 1) & 1);
    vUv = c;
    float t = max(uAge - iDelay, 0.0);
    float life = clamp(t / 1.4, 0.0, 1.0);
    vec2 pos = iPos + iVel * t + vec2(0.0, 260.0 * uScale * t * t)
             + vec2(sin(t * 3.0 + iSpin * 7.0), cos(t * 2.3 + iSpin * 5.0)) * 18.0 * uScale * t;
    float size = iSize * (1.0 - 0.55 * life) * (1.0 + 0.25 * step(0.001, t));
    float ang = iSpin * t * 6.0;
    vec2 l = (c - 0.5) * size;
    float cs = cos(ang), sn = sin(ang);
    vec2 px = pos + vec2(cs * l.x - sn * l.y, sn * l.x + cs * l.y);
    vCol = iCol;
    vA = 1.0 - smoothstep(0.45, 1.0, life);
    gl_Position = vec4(px.x / uScreen.x * 2.0 - 1.0, 1.0 - px.y / uScreen.y * 2.0, 0.0, 1.0);
}
"""

PART_FRAG = """
#version 330
in vec3 vCol;
in vec2 vUv;
in float vA;
out vec4 fragColor;
void main() {
    float edge = max(abs(vUv.x - 0.5), abs(vUv.y - 0.5)) * 2.0;
    vec3 c = vCol * (edge > 0.7 ? 1.6 : 0.9);    // helle Kanten = Würfel-Look
    fragColor = vec4(c * vA, vA);
}
"""


# ---------------------------------------------------------------- Bühne (Kinetic + weitere Stile)

STYLES = [
    ("kinetic", "Kinetic – fliegende Wörter"),
    ("decode", "Decode – Buchstabensalat"),
    ("neon", "Neonröhre"),
    ("bigword", "Ein Wort, ganzer Bildschirm"),
    ("bounce", "Hüpfende Buchstaben"),
    ("stack", "Stapel – wie ein Sperrbildschirm"),
    ("constellation", "Sternbild – Wörter als Sterne"),
]

SHAPE_FRAG = """
#version 330
in vec2 vUv;
uniform vec3 uCol;
uniform float uAlpha;
uniform float uMode;     // 0 Linie, 1 Fadenkreuz-Kreis, 2 Stern
uniform float uGrow;     // 0..1 (Linie wächst / Kreis öffnet sich)
out vec4 fragColor;
void main() {
    vec2 q = vUv - 0.5;
    float a = 0.0;
    if (uMode < 0.5) {
        if (vUv.x > uGrow) discard;
        a = smoothstep(0.5, 0.0, abs(q.y)) ;
    } else if (uMode < 1.5) {
        float r = length(q) * 2.0;
        float R = 0.82 * uGrow;
        a = smoothstep(0.035, 0.0, abs(r - R));
        float cross = smoothstep(0.012, 0.0, min(abs(q.x), abs(q.y))) * step(0.18, r) * step(r, 0.62 * uGrow);
        a = max(a, cross * 0.8);
        float star = pow(max(0.0, 1.0 - abs(q.x) * 40.0), 2.0) * smoothstep(0.25, 0.0, abs(q.y))
                   + pow(max(0.0, 1.0 - abs(q.y) * 40.0), 2.0) * smoothstep(0.25, 0.0, abs(q.x));
        a = max(a, star + 0.6 * exp(-r * r * 300.0));
    } else {
        float r = length(q) * 2.0;
        float star = pow(max(0.0, 1.0 - abs(q.x) * 18.0), 2.0) * smoothstep(0.5, 0.0, abs(q.y))
                   + pow(max(0.0, 1.0 - abs(q.y) * 18.0), 2.0) * smoothstep(0.5, 0.0, abs(q.x));
        a = star * 0.7 + exp(-r * r * 60.0);
    }
    a = clamp(a, 0.0, 1.0) * uAlpha;
    fragColor = vec4(uCol * a, a);
}
"""
WEEKDAYS = ["Mo.", "Di.", "Mi.", "Do.", "Fr.", "Sa.", "So."]
MONTHS = ["Jan.", "Feb.", "März", "Apr.", "Mai", "Juni", "Juli", "Aug.", "Sep.", "Okt.", "Nov.", "Dez."]

BOX_VERT = WORD_VERT
BOX_FRAG = """
#version 330
in vec2 vUv;
uniform vec3 uCol;
uniform float uAlpha;
uniform vec2 uSize;     // Pixel
out vec4 fragColor;
void main() {
    vec2 q = abs(vUv - 0.5) * uSize;
    float r = min(uSize.x, uSize.y) * 0.12;
    vec2 dq = max(q - (uSize * 0.5 - r), 0.0);
    float a = (1.0 - smoothstep(r - 1.2, r, length(dq))) * uAlpha;
    fragColor = vec4(uCol * a, a);
}
"""
SCRAMBLE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#$%&@*+=?<>/"


def ease_out_bounce(k):
    n1, d1 = 7.5625, 2.75
    if k < 1 / d1:
        return n1 * k * k
    if k < 2 / d1:
        k -= 1.5 / d1
        return n1 * k * k + 0.75
    if k < 2.5 / d1:
        k -= 2.25 / d1
        return n1 * k * k + 0.9375
    k -= 2.625 / d1
    return n1 * k * k + 0.984375


class KineticLyrics:
    def __init__(self, ctx, width, height):
        self.ctx = ctx
        self.W, self.H = width, height
        self.fs = max(24, int(height * 0.075))
        self.font = load_font(FONTS_BOLD, self.fs)
        self.font_neon = load_font(FONTS_SEMI, int(self.fs * 1.05))
        self.font_big = load_font(FONTS_BOLD, max(40, int(height * 0.2)))
        self.wprog = ctx.program(vertex_shader=WORD_VERT, fragment_shader=WORD_FRAG)
        self.wvao = ctx.vertex_array(self.wprog, [])
        self.pprog = ctx.program(vertex_shader=PART_VERT, fragment_shader=PART_FRAG)
        self.cache = {}
        self.batches = []        # Voxel-Partikel, die gerade zerfallen
        self.line_key = None     # (lines-Objekt, Index, Stil) der angezeigten Zeile
        self.layout = []         # Wörter (bzw. Buchstaben) der aktuellen Zeile
        self.line_t = (0.0, 1.0)
        self.last_state = []     # zuletzt gezeichnete Elemente (für den Zerfall)
        self.big_idx = -1
        # Stil "Stapel"
        self.font_stack = load_font(FONTS_BOLD, max(40, int(height * 0.115)))
        self.font_clock = load_font(["seguisl.ttf", "segoeuil.ttf", "segoeui.ttf"] + FONTS_SEMI, max(30, int(height * 0.085)))
        self.font_date = load_font(FONTS_SEMI, max(12, int(height * 0.022)))
        self.bprog = ctx.program(vertex_shader=BOX_VERT, fragment_shader=BOX_FRAG)
        self.bvao = ctx.vertex_array(self.bprog, [])
        self.stream_ref = None
        self.stream = []
        self.s_pos = -1.0
        self.show_clock = True
        # Stil "Sternbild"
        self.font_star = load_font(FONTS_BOLD, max(30, int(height * 0.075)))
        self.font_star_small = load_font(FONTS_SEMI, max(11, int(height * 0.022)))
        self.sprog = ctx.program(vertex_shader=WORD_VERT, fragment_shader=SHAPE_FRAG)
        self.svao = ctx.vertex_array(self.sprog, [])
        self.area = (0, 0, width, height)     # Bereich (Hauptbildschirm), in dem die Wörter liegen
        self.cam = [0.0, 0.0]
        self.star_ref = None
        self.star_pos = []
        self.star_seen = {}

    # ---- Texturen
    def _tex(self, kind, s):
        key = (kind, s)
        t = self.cache.get(key)
        if t is None:
            if kind == "word":
                t = WordTex(self.ctx, s, self.font, self.fs * 0.22, self.fs * 0.065)
            elif kind == "neon":
                t = WordTex(self.ctx, s, self.font_neon, self.fs * 0.38, self.fs * 0.065)
            elif kind == "stack":
                fs = self.font_stack.size
                t = WordTex(self.ctx, s, self.font_stack, fs * 0.12, fs * 0.05)
            elif kind == "star":
                t = WordTex(self.ctx, s, self.font_star, self.font_star.size * 0.14, 999)
            elif kind == "starsmall":
                t = WordTex(self.ctx, s, self.font_star_small, self.font_star_small.size * 0.12, 999)
            elif kind == "clock":
                t = WordTex(self.ctx, s, self.font_clock, self.font_clock.size * 0.08, 999)
            elif kind == "date":
                t = WordTex(self.ctx, s, self.font_date, self.font_date.size * 0.1, 999)
            elif kind == "big":
                fs = self.font_big.size
                t = WordTex(self.ctx, s, self.font_big, fs * 0.16, fs * 0.05)
            else:  # einzelner Buchstabe
                t = WordTex(self.ctx, s, self.font, self.fs * 0.22, self.fs * 0.065)
            self.cache[key] = t
        t.used = time.time()
        return t

    def _gc(self):
        if len(self.cache) > 160:
            now = time.time()
            for k in [k for k, t in self.cache.items() if now - t.used > 10]:
                self.cache.pop(k).release()

    @staticmethod
    def _ink_w(tex, size=1.0):
        return (tex.w - (tex.h - tex.ink_h)) * size

    # ---- Layouts
    def _words_timed(self, text, t_start, t_end, colors, kind="word", uniform=False):
        words = text.upper().split()
        if not words:
            return []
        rnd = random.Random(sum(ord(c) * (i + 1) for i, c in enumerate(text)))
        dur = max(0.6, min(t_end - t_start, 8.0)) * 0.8
        weights = [len(w) + 1.5 for w in words]
        total = sum(weights)
        items, acc = [], 0.0
        for i, w in enumerate(words):
            L = len(w)
            if uniform:
                size = 1.0
            else:
                size = 1.35 if L >= 7 else 1.1 if L >= 5 else 0.72 if L <= 2 else 0.9
                if rnd.random() < 0.18 and L >= 3:
                    size *= 1.25
            items.append({
                "word": w, "tex": self._tex(kind, w), "size": size,
                "t": t_start + acc / total * dur,
                "rot0": rnd.uniform(-0.5, 0.5), "dir": rnd.uniform(0, 2 * math.pi),
                "col": colors[rnd.randrange(3)], "seed": rnd.random() * 100,
            })
            acc += weights[i]
        return items

    def _place(self, items, gap_f=0.28, leading=0.86):
        """Bricht Elemente in Reihen um und zentriert sie (setzt x, y)."""
        max_w = self.W * 0.8
        gap = self.fs * gap_f
        rows, cur, cur_w = [], [], 0.0
        for it in items:
            it["iw"] = self._ink_w(it["tex"], it["size"])
            if cur and cur_w + gap + it["iw"] > max_w:
                rows.append((cur, cur_w))
                cur, cur_w = [], 0.0
            cur_w = cur_w + (gap if cur else 0) + it["iw"]
            cur.append(it)
        if cur:
            rows.append((cur, cur_w))
        row_h = [max(it["tex"].ink_h * it["size"] for it in r) * leading for r, _ in rows]
        y = self.H * 0.5 - sum(row_h) / 2
        for (r, rw), rh in zip(rows, row_h):
            x = self.W / 2 - rw / 2
            for it in r:
                it["x"] = x + it["iw"] / 2
                it["y"] = y + rh / 2
                x += it["iw"] + gap
            y += rh
        return items

    def _chars(self, text, t_start, t_end, colors, spread):
        """Buchstaben-Layout: Wörter werden umgebrochen, jeder Buchstabe bekommt eine Zeit."""
        words = text.upper().split()
        if not words:
            return []
        dur = max(0.6, min(t_end - t_start, 8.0)) * spread
        n_total = sum(len(w) for w in words)
        word_items = []
        for w in words:
            glyphs = [self._tex("char", ch) for ch in w]
            adv = [self.font.getlength(ch) for ch in w]
            word_items.append({"tex": glyphs[0], "glyphs": glyphs, "adv": adv, "word": w, "size": 1.0})
        # Platz pro Wort = Summe der Vorschübe
        for it in word_items:
            it["iw_override"] = sum(it["adv"])
        max_w = self.W * 0.8
        gap = self.fs * 0.35
        rows, cur, cur_w = [], [], 0.0
        for it in word_items:
            ww = it["iw_override"]
            if cur and cur_w + gap + ww > max_w:
                rows.append((cur, cur_w))
                cur, cur_w = [], 0.0
            cur_w = cur_w + (gap if cur else 0) + ww
            cur.append(it)
        if cur:
            rows.append((cur, cur_w))
        rh = self.font.getmetrics()[0] * 1.15
        y = self.H * 0.5 - rh * len(rows) / 2 + rh / 2
        out, idx = [], 0
        for r, rw in rows:
            x = self.W / 2 - rw / 2
            for it in r:
                for g, a, ch in zip(it["glyphs"], it["adv"], it["word"]):
                    out.append({"tex": g, "ch": ch, "x": x + a / 2, "y": y, "i": idx,
                                "t": t_start + idx / max(1, n_total) * dur,
                                "col": colors[min(2, int(idx / max(1, n_total) * 3))]})
                    x += a
                    idx += 1
                x += gap
            y += rh
        for c in out:
            c["n"] = idx
        return out

    def _build(self, style, text, t_start, t_end, colors):
        if style == "kinetic":
            return self._place(self._words_timed(text, t_start, t_end, colors))
        if style == "neon":
            return self._place(self._words_timed(text, t_start, t_end, colors, "neon", uniform=True),
                               gap_f=0.4, leading=1.0)
        if style == "bigword":
            items = self._words_timed(text, t_start, t_end, colors, "big", uniform=True)
            for it in items:
                it["x"], it["y"] = self.W / 2, self.H / 2
            return items
        if style == "decode":
            return self._chars(text, t_start, t_end, colors, 0.65)
        return self._chars(text, t_start, t_end, colors, 0.45)  # bounce

    # ---- Partikel
    def _dissolve(self, drawn, bass, stagger=0.22):
        """Verwandelt die gezeichneten Elemente in fliegende Würfel."""
        if not drawn:
            return
        cx = sum(d[1] for d in drawn) / len(drawn)
        cy = sum(d[2] for d in drawn) / len(drawn)
        parts = []
        sc = self.H / 1080.0
        for tex, x, y, scale, rot, col in drawn:
            pts = tex.blocks * scale
            if len(pts) == 0:
                continue
            cs, sn = math.cos(rot), math.sin(rot)
            px = x + cs * pts[:, 0] - sn * pts[:, 1]
            py = y + sn * pts[:, 0] + cs * pts[:, 1]
            n = len(px)
            dx, dy = px - cx, py - cy
            dist = np.sqrt(dx * dx + dy * dy) + 1.0
            speed = (np.random.uniform(60, 380, n) + 250 * bass) * sc
            vx = dx / dist * speed + np.random.normal(0, 70, n) * sc
            vy = dy / dist * speed * 0.6 + np.random.normal(-120, 80, n) * sc
            size = np.full(n, tex.block * scale * 0.92)
            spin = np.random.uniform(-1, 1, n)
            delay = (px / self.W) * stagger + np.random.uniform(0, stagger * 0.35, n)
            c = np.tile(np.array(col, np.float32), (n, 1)) * np.random.uniform(0.7, 1.2, (n, 1))
            parts.append(np.column_stack([px, py, vx, vy, size, spin, c, delay]).astype(np.float32))
        if not parts:
            return
        arr = np.concatenate(parts)
        if len(arr) > 6000:
            arr = arr[np.random.choice(len(arr), 6000, replace=False)]
        vbo = self.ctx.buffer(arr.tobytes())
        vao = self.ctx.vertex_array(self.pprog, [
            (vbo, "2f 2f 1f 1f 3f 1f /i", "iPos", "iVel", "iSize", "iSpin", "iCol", "iDelay")])
        self.batches.append({"vbo": vbo, "vao": vao, "n": len(arr), "t0": time.perf_counter()})

    # ---- Zeichnen
    def _quad(self, tex, x, y, scale, rot, alpha, split, flash, glow, col, tint=0.35):
        p = self.wprog
        p["uCenter"].value = (x, y)
        p["uSize"].value = (tex.w * scale, tex.h * scale)
        p["uRot"].value = rot
        p["uAlpha"].value = max(0.0, min(1.0, alpha))
        p["uSplit"].value = split
        p["uFlash"].value = flash
        p["uGlow"].value = glow
        p["uCol"].value = col
        p["uTint"].value = tint
        tex.tex.use(0)
        self.wvao.render(moderngl.TRIANGLE_STRIP, vertices=4)

    def draw(self, target, *, lines, pos, playing, beat, bass, colors, t, dt,
             style="kinetic", spectrum=None):
        ctx = self.ctx
        if style == "stack":
            return self._draw_stack(target, lines, pos, playing, beat, bass, colors, t, dt)
        if style == "constellation":
            return self._draw_constellation(target, lines, pos, playing, beat, bass, colors, t, dt)
        idx = current_index(lines, pos) if lines else -1
        key = (id(lines), idx, style)
        if key != self.line_key:
            # Zeilenwechsel: alte Elemente zerfallen, neue werden vorbereitet
            self._dissolve(self.last_state, bass)
            self.last_state = []
            self.line_key = key
            self.big_idx = -1
            if 0 <= idx < len(lines):
                t_end = lines[idx + 1][0] if idx + 1 < len(lines) else lines[idx][0] + 4.0
                self.line_t = (lines[idx][0], t_end)
                self.layout = self._build(style, lines[idx][1], lines[idx][0], t_end, colors)
            else:
                self.layout = []

        target.use()
        ctx.viewport = (0, 0, self.W, self.H)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)

        # Partikel
        now = time.perf_counter()
        self.pprog["uScreen"].value = (self.W, self.H)
        self.pprog["uScale"].value = self.H / 1080.0
        alive = []
        for b in self.batches:
            age = now - b["t0"]
            if age > 2.2:
                b["vao"].release()
                b["vbo"].release()
                continue
            self.pprog["uAge"].value = age
            b["vao"].render(moderngl.TRIANGLE_STRIP, vertices=4, instances=b["n"])
            alive.append(b)
        self.batches = alive

        p = self.wprog
        p["uScreen"].value = (self.W, self.H)
        p["uTex"].value = 0
        dim = 1.0 if playing else 0.6
        fn = getattr(self, "_draw_" + style, self._draw_kinetic)
        self.last_state = fn(pos, beat, bass, t, dim, spectrum)
        ctx.disable(moderngl.BLEND)
        self._gc()

    def _draw_kinetic(self, pos, beat, bass, t, dim, spectrum):
        punch = 1.0 + 0.05 * beat
        sway = math.sin(t * 0.4) * 0.025
        cxs, cys = self.W / 2, self.H / 2
        drawn = []
        latest = max((i for i, it in enumerate(self.layout) if pos >= it["t"]), default=-1)
        for i, it in enumerate(self.layout):
            k = (pos - it["t"]) / 0.24
            if k <= 0:
                continue
            k = min(k, 1.0)
            e = ease_out_cubic(k)
            scale = it["size"] * (2.3 + (1.0 - 2.3) * ease_out_back(k)) * punch
            off = (1 - e) * self.fs * 1.6
            rx, ry = it["x"] - cxs, it["y"] - cys
            cs, sn = math.cos(sway), math.sin(sway)
            x = cxs + (cs * rx - sn * ry) * punch + math.cos(it["dir"]) * off
            y = cys + (sn * rx + cs * ry) * punch + math.sin(it["dir"]) * off
            rot = it["rot0"] * (1 - e) + sway
            hot = i == latest
            self._quad(it["tex"], x, y, scale, rot, min(1.0, k * 2.5) * dim,
                       (0.03 * (1 - k) + 0.012 * beat) * (1.0 if hot else 0.6), (1 - k) ** 2,
                       (0.8 if hot else 0.4) + 0.5 * beat, it["col"])
            drawn.append((it["tex"], x, y, scale, rot, it["col"]))
        return drawn

    def _draw_neon(self, pos, beat, bass, t, dim, spectrum):
        drawn = []
        for it in self.layout:
            age = pos - it["t"]
            if age < 0:
                continue
            seed = it["seed"]
            if age < 0.55:
                # Einschalt-Flackern wie bei einer echten Röhre
                on = 1.0 if math.sin(math.floor(age * 28) * 12.9898 + seed) * 43758.5 % 1.0 > 0.45 else 0.08
                on = max(on, age / 0.55 * 0.5)
            else:
                on = 1.0
                if (math.sin(math.floor(pos * 11) * 78.233 + seed) * 43758.5) % 1.0 > 0.985:
                    on = 0.35   # gelegentliches Aussetzen
            on *= 0.93 + 0.07 * math.sin(pos * 110 + seed)
            glow = (1.6 + 1.2 * beat) * on
            self._quad(it["tex"], it["x"], it["y"], it["size"] * (1.0 + 0.02 * beat), 0.0,
                       on * dim, 0.002, 0.12 * on, glow, it["col"], tint=0.6)
            drawn.append((it["tex"], it["x"], it["y"], it["size"], 0.0, it["col"]))
        return drawn

    def _draw_bigword(self, pos, beat, bass, t, dim, spectrum):
        cur = max((i for i, it in enumerate(self.layout) if pos >= it["t"]), default=-1)
        if cur != self.big_idx:
            if self.big_idx >= 0:
                self._dissolve(self.last_state, bass, stagger=0.03)
            self.big_idx = cur
        if cur < 0:
            return []
        it = self.layout[cur]
        k = min(1.0, (pos - it["t"]) / 0.18)
        fit = min(1.0, self.W * 0.86 / max(1.0, self._ink_w(it["tex"])))
        scale = fit * (1.35 + (1.0 - 1.35) * ease_out_back(k)) * (1.0 + 0.06 * beat)
        rot = (it["rot0"] * 0.12) * (1 - ease_out_cubic(k)) + math.sin(t * 0.5) * 0.015
        jx = (random.random() - 0.5) * self.fs * 0.15 * beat
        self._quad(it["tex"], it["x"] + jx, it["y"], scale, rot, min(1.0, k * 3) * dim,
                   0.02 * (1 - k) + 0.01 * beat, (1 - k) ** 2, 0.9 + 0.9 * beat, it["col"])
        return [(it["tex"], it["x"] + jx, it["y"], scale, rot, it["col"])]

    def _draw_decode(self, pos, beat, bass, t, dim, spectrum):
        drawn = []
        if pos < self.line_t[0]:
            return drawn
        frame = int(pos * 18)
        for c in self.layout:
            appear = self.line_t[0] + (c["t"] - self.line_t[0]) * 0.35   # Salat erscheint vor der Auflösung
            if pos < appear:
                continue
            if pos < c["t"]:
                rnd = random.Random(c["i"] * 7919 + frame)
                tex = self._tex("char", rnd.choice(SCRAMBLE))
                self._quad(tex, c["x"], c["y"], 0.92, 0.0, 0.6 * dim, 0.012, 0.0, 0.5, c["col"], tint=0.85)
                drawn.append((tex, c["x"], c["y"], 0.92, 0.0, c["col"]))
            else:
                k = min(1.0, (pos - c["t"]) / 0.25)
                sc = 1.0 + 0.25 * (1 - k) + 0.04 * beat
                self._quad(c["tex"], c["x"], c["y"], sc, 0.0, dim, 0.01 * beat, (1 - k) ** 2,
                           0.6 + 1.2 * (1 - k) + 0.6 * beat, c["col"])
                drawn.append((c["tex"], c["x"], c["y"], sc, 0.0, c["col"]))
        return drawn

    def _draw_bounce(self, pos, beat, bass, t, dim, spectrum):
        drawn = []
        spec = spectrum if spectrum is not None else np.zeros(64, np.float32)
        for c in self.layout:
            k = (pos - c["t"]) / 0.5
            if k <= 0:
                continue
            k = min(k, 1.0)
            drop = (1 - ease_out_bounce(k)) * self.fs * 2.5
            band = int(c["i"] / max(1, c["n"]) * 40) + 2
            s = float(spec[min(63, band)])
            hop = s * s * self.fs * 0.7
            y = c["y"] - drop - hop
            sc = 1.0 + 0.25 * s * beat + 0.08 * s
            rot = math.sin(t * 3 + c["i"]) * 0.06 * s
            self._quad(c["tex"], c["x"], y, sc, rot, min(1.0, k * 4) * dim, 0.006 * beat, 0.0,
                       0.5 + 1.2 * s, c["col"])
            drawn.append((c["tex"], c["x"], y, sc, rot, c["col"]))
        return drawn


    # ---- Stil "Stapel": durchgehender Wortstrom, immer drei Wörter übereinander
    def _build_stream(self, lines):
        out = []
        for i, (ts, text) in enumerate(lines):
            words = text.split()
            if not words:
                continue
            nxt = lines[i + 1][0] if i + 1 < len(lines) else ts + 4.0
            dur = max(0.4, min(nxt - ts, 8.0)) * 0.85
            weights = [len(w) + 2.0 for w in words]
            total, acc = sum(weights), 0.0
            for w, wt in zip(words, weights):
                out.append({"word": w, "t": ts + acc / total * dur, "end": nxt})
                acc += wt
        return out

    def _box(self, x, y, w, h, rot, col, alpha):
        p = self.bprog
        p["uScreen"].value = (self.W, self.H)
        p["uCenter"].value = (x, y)
        p["uSize"].value = (w, h)
        p["uRot"].value = rot
        p["uCol"].value = col
        p["uAlpha"].value = max(0.0, min(1.0, alpha))
        self.bvao.render(moderngl.TRIANGLE_STRIP, vertices=4)

    def _draw_stack(self, target, lines, pos, playing, beat, bass, colors, t, dt):
        ctx = self.ctx
        if lines is not self.stream_ref:
            self.stream_ref = lines
            self.stream = self._build_stream(lines) if lines else []
            self.s_pos = -1.0
        st = self.stream
        k = -1
        for i, w in enumerate(st):
            if w["t"] <= pos:
                k = i
            else:
                break
        if abs(k - self.s_pos) > 4:
            self.s_pos = k - 1.0
        prev = self.s_pos
        self.s_pos += (k - self.s_pos) * (1 - math.exp(-max(0.0, min(dt, 0.1)) * 13.0))
        vel = (self.s_pos - prev) / max(dt, 1e-3)

        # in Pausen (Instrumental) ausblenden
        vis = 1.0
        if k >= 0:
            gap = pos - st[k]["t"]
            nxt_t = st[k + 1]["t"] if k + 1 < len(st) else st[k]["end"] + 2.0
            if nxt_t - st[k]["t"] > 5.0 and gap > 2.5:
                vis = max(0.0, 1.0 - (gap - 2.5) / 0.6)
        else:
            vis = 0.0

        accent = colors[0]
        light = tuple(min(1.0, c * 0.55 + 0.45 * 0.92) for c in accent)   # helle, warme Schriftfarbe
        dark = (0.03, 0.025, 0.02)

        target.use()
        ctx.viewport = (0, 0, self.W, self.H)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        self.wprog["uScreen"].value = (self.W, self.H)
        self.wprog["uTex"].value = 0

        H = self.H
        cy = H * 0.56
        # Plätze: d = Alter des Wortes (0 = neuestes, unten im Block)
        slots = [  # (y, Grösse, Block, Deckkraft)
            (cy + H * 0.27, 0.55, 1.0, 0.0),    # d = -1: kommt von unten
            (cy + H * 0.15, 0.72, 1.0, 1.0),    # d = 0: neu, im Block
            (cy, 1.25, 0.0, 1.0),               # d = 1: gross in der Mitte
            (cy - H * 0.14, 0.62, 0.0, 0.95),   # d = 2: klein oben
            (cy - H * 0.22, 0.45, 0.0, 0.0),    # d = 3: verschwindet
        ]

        def slot(d):
            d = max(-1.0, min(3.0, d)) + 1.0
            i = min(int(math.floor(d)), 3)
            f = d - i
            a, b = slots[i], slots[i + 1]
            return tuple(a[j] + (b[j] - a[j]) * f for j in range(4))

        drawn = []
        for i in range(max(0, k - 3), k + 1):
            d = self.s_pos - i
            if d < -1.0 or d > 3.0:
                continue
            y, sc, box, alpha = slot(d)
            if d > 0:
                box = max(0.0, 1.0 - d * 3.0)      # Block verschwindet schnell beim Hochrutschen
            alpha *= vis * (1.0 if playing else 0.6)
            if alpha <= 0.01:
                continue
            tex = self._tex("stack", st[i]["word"])
            sc *= 1.0 + 0.04 * beat * (1.0 if 0.5 < d < 1.5 else 0.0)
            iw = self._ink_w(tex, sc)
            ih = tex.ink_h * sc
            rot = -0.035 * box
            x = self.W / 2
            if box > 0.01:
                self._box(x, y + ih * 0.04, iw + ih * 0.35, ih * 0.82, rot, accent, alpha * box)
            # Bewegungsunschärfe beim Hochrutschen
            blur = min(1.0, abs(vel) * 0.2)
            ghosts = [(0.0, 1.0)]
            if blur > 0.08:
                ghosts += [(0.012 * j, 0.32 * (1 - j / 6.0)) for j in range(1, 6)]
            for off, ga in reversed(ghosts):
                gy = y + off * H * blur * (1 if vel > 0 else -1)
                if box < 0.99:
                    self._quad(tex, x, gy, sc, 0.0, alpha * (1 - box) * ga, 0.0, 0.0, 0.35 * ga, light, tint=0.9)
                if box > 0.01:
                    self._quad(tex, x, gy, sc, rot, alpha * box * ga, 0.0, 0.0, 0.0, dark, tint=1.0)
            drawn.append((tex, x, y, sc, 0.0, accent))

        # Uhr und Datum
        if self.show_clock:
            now = time.localtime()
            clock = time.strftime("%H:%M", now)
            date = f"{WEEKDAYS[now.tm_wday]} {now.tm_mday}. {MONTHS[now.tm_mon - 1]}"
            ct = self._tex("clock", clock)
            dtex = self._tex("date", date)
            grey = (0.72, 0.72, 0.74)
            self._quad(dtex, self.W / 2, H * 0.115, 1.0, 0.0, 0.85, 0.0, 0.0, 0.0, grey, tint=1.0)
            self._quad(ct, self.W / 2, H * 0.19, 1.0, 0.0, 0.85, 0.0, 0.0, 0.1, grey, tint=1.0)

        ctx.disable(moderngl.BLEND)
        self.last_state = drawn
        self._gc()


    # ---- Stil "Sternbild": jedes Wort ein Stern, verbunden zu einem Sternbild
    def cam_uniform(self):
        return (self.cam[0] / self.H, -self.cam[1] / self.H, 0.0)

    def _shape(self, mode, x, y, w, h, rot, col, alpha, grow=1.0):
        p = self.sprog
        p["uScreen"].value = (self.W, self.H)
        p["uCenter"].value = (x, y)
        p["uSize"].value = (w, h)
        p["uRot"].value = rot
        p["uCol"].value = col
        p["uAlpha"].value = max(0.0, min(1.0, alpha))
        p["uMode"].value = float(mode)
        p["uGrow"].value = max(0.0, min(1.0, grow))
        self.svao.render(moderngl.TRIANGLE_STRIP, vertices=4)

    def _line(self, a, b, col, alpha, width, grow=1.0):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 1:
            return
        ang = math.atan2(dy, dx)
        # Quad so legen, dass es bei a beginnt (uGrow schneidet ab a ab)
        cx, cy = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        self._shape(0, cx, cy, L, width, ang, col, alpha, grow)

    def _star_positions(self, n, seed):
        ax, ay, aw, ah = self.area
        x0, x1 = ax + aw * 0.12, ax + aw * 0.88
        y0, y1 = ay + ah * 0.30, ay + ah * 0.85
        rnd = random.Random(seed)
        pts = []
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        for i in range(n):
            recent = pts[-12:]
            best, best_d = None, -1.0
            for _ in range(24):
                ang = rnd.uniform(0, 2 * math.pi)
                dist = rnd.uniform(0.17, 0.36) * ah
                nx, ny = x + math.cos(ang) * dist, y + math.sin(ang) * dist * 0.8
                if not (x0 < nx < x1 and y0 < ny < y1):
                    continue
                # Abstand zu den letzten Sternen, damit sich Wörter nicht stapeln
                dmin = min((math.hypot(nx - px, ny - py) for px, py in recent), default=1e9)
                if dmin > 0.12 * ah:
                    best = (nx, ny)
                    break
                if dmin > best_d:
                    best, best_d = (nx, ny), dmin
            nx, ny = best if best else (rnd.uniform(x0, x1), rnd.uniform(y0, y1))
            x, y = nx, ny
            pts.append((x, y))
        return pts

    def _draw_constellation(self, target, lines, pos, playing, beat, bass, colors, t, dt):
        ctx = self.ctx
        dt = max(0.0, min(dt, 0.1))
        if lines is not self.star_ref:
            self.star_ref = lines
            self.stream = self._build_stream(lines) if lines else []
            seed = sum(ord(c) for w in self.stream[:30] for c in w["word"]) + len(self.stream)
            self.star_pos = self._star_positions(len(self.stream), seed)
            self.star_seen = {}
        st = self.stream
        k = -1
        for i, w in enumerate(st):
            if w["t"] <= pos:
                k = i
            else:
                break
        # Pause: alles langsam ausblenden
        vis = 1.0
        if k < 0:
            vis = 0.0
        else:
            nxt_t = st[k + 1]["t"] if k + 1 < len(st) else st[k]["end"] + 2.0
            gap = pos - st[k]["t"]
            if nxt_t - st[k]["t"] > 5.0 and gap > 3.0:
                vis = max(0.0, 1.0 - (gap - 3.0) / 1.2)
        now = time.perf_counter()
        for i in range(max(0, k - 16), k + 1):
            self.star_seen.setdefault(i, now)

        # Kamera driftet sanft zum aktuellen Wort
        if k >= 0:
            ax, ay, aw, ah = self.area
            tx = (self.star_pos[k][0] - (ax + aw / 2)) * 0.25
            ty = (self.star_pos[k][1] - (ay + ah * 0.55)) * 0.25
            f = 1 - math.exp(-dt * 1.2)
            self.cam[0] += (tx - self.cam[0]) * f
            self.cam[1] += (ty - self.cam[1]) * f
        cx, cy = self.cam

        cream = (0.96, 0.93, 0.86)
        accent = tuple(0.7 * c + 0.3 for c in colors[0])
        target.use()
        ctx.viewport = (0, 0, self.W, self.H)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        self.wprog["uScreen"].value = (self.W, self.H)
        self.wprog["uTex"].value = 0
        dim = vis * (1.0 if playing else 0.6)
        H = self.H
        lo = max(0, k - 14)

        def P(i):
            return (self.star_pos[i][0] - cx, self.star_pos[i][1] - cy)

        def age_alpha(i):
            return max(0.0, 1.0 - (k - i) / 14.0)

        # Linien
        for i in range(lo + 1, k + 1):
            grow = min(1.0, (now - self.star_seen.get(i, now)) / 0.35)
            a = 0.55 * min(age_alpha(i), age_alpha(i - 1) + 0.1) * dim
            self._line(P(i - 1), P(i), cream, a, max(1.5, H * 0.0022), grow)
            if i >= 3 and i % 3 == 0:
                self._line(P(i - 3), P(i), cream, a * 0.45, max(1.0, H * 0.0015), grow)
        # Sterne und kleine Beschriftungen
        for i in range(lo, k):
            px, py = P(i)
            a = age_alpha(i) * dim
            self._shape(2, px, py, H * 0.03, H * 0.03, 0.0, cream, a * 0.9)
            tex = self._tex("starsmall", st[i]["word"])
            self._quad(tex, px + self._ink_w(tex) * 0.5 + H * 0.008, py + H * 0.022, 1.0, 0.0,
                       a * 0.85, 0.0, 0.0, 0.2, cream, tint=1.0)
        # aktuelles Wort mit Fadenkreuz
        if k >= 0:
            px, py = P(k)
            age = now - self.star_seen.get(k, now)
            e = ease_out_cubic(min(1.0, age / 0.5))
            ring = H * (0.075 + 0.006 * beat)
            self._shape(1, px, py, ring * 2, ring * 2, 0.0, accent, (0.9 * e) * dim, grow=e)
            tex = self._tex("star", st[k]["word"])
            sc = 1.0 + 0.25 * (1 - e) + 0.03 * beat
            self._quad(tex, px, py + ring * 0.95 + tex.ink_h * 0.25, sc, 0.0, min(1.0, age * 4) * dim,
                       0.0, 0.0, 0.55 + 0.4 * beat, cream, tint=1.0)

        # Uhr
        if self.show_clock:
            ax, ay, aw, ah = self.area
            now_t = time.localtime()
            ct = self._tex("clock", time.strftime("%H:%M", now_t))
            dtex = self._tex("date", f"{WEEKDAYS[now_t.tm_wday]} {now_t.tm_mday}. {MONTHS[now_t.tm_mon - 1]}")
            self._quad(dtex, ax + aw / 2, ay + ah * 0.085, 1.0, 0.0, 0.8, 0.0, 0.0, 0.0, cream, tint=1.0)
            self._quad(ct, ax + aw / 2, ay + ah * 0.16, 1.0, 0.0, 0.75, 0.0, 0.0, 0.15, cream, tint=1.0)

        ctx.disable(moderngl.BLEND)
        self.last_state = []
        self._gc()


# ---------------------------------------------------------------- 3D-Tunnel

LINE3D_VERT = """
#version 330
uniform vec3 uPos;      // Weltposition der Zeilenmitte
uniform vec2 uSize;     // Weltgrösse
uniform float uRotY, uRotZ;
uniform vec3 uCam;
uniform float uFocal;
uniform float uAspect;
out vec2 vUv;
void main() {
    vec2 c = vec2(gl_VertexID & 1, (gl_VertexID >> 1) & 1);
    vUv = c;
    vec3 l = vec3((c.x - 0.5) * uSize.x, (0.5 - c.y) * uSize.y, 0.0);
    float cz = cos(uRotZ), sz = sin(uRotZ);
    l.xy = vec2(cz * l.x - sz * l.y, sz * l.x + cz * l.y);
    float cy = cos(uRotY), sy = sin(uRotY);
    l = vec3(cy * l.x + sy * l.z, l.y, -sy * l.x + cy * l.z);
    vec3 v = uPos + l - uCam;
    float f = 2.0 * uFocal;
    gl_Position = vec4(v.x * f / uAspect, v.y * f, 0.0, v.z);
}
"""

LINE3D_FRAG = """
#version 330
in vec2 vUv;
uniform sampler2D uTex;
uniform float uAlpha, uProg, uRows, uGlow, uTime;
uniform vec2 uPad;
uniform vec3 uColA, uColB;
out vec4 fragColor;
void main() {
    vec2 t = texture(uTex, vUv).rg;
    float m = t.r, g = t.g;
    vec2 inner = clamp((vUv - uPad) / (1.0 - 2.0 * uPad), 0.0, 1.0);
    float row = min(floor(inner.y * uRows), uRows - 1.0);
    float rowf = (row + inner.x) / uRows;
    float lit = 1.0 - smoothstep(uProg - 0.012, uProg + 0.012, rowf);
    vec3 grad = mix(uColA, uColB, clamp(inner.x + 0.25 * sin(uTime * 0.8 + inner.y * 3.0), 0.0, 1.0));
    vec3 col = mix(vec3(0.85), mix(vec3(1.0), grad, 0.3), lit);
    float a = m * mix(0.6, 1.0, lit);
    float lum = dot(grad, vec3(0.299, 0.587, 0.114));
    vec3 glow = grad * g * uGlow * (0.35 + 0.65 * lit) * mix(0.65, 0.3, lum);
    fragColor = vec4((col * a + glow) * uAlpha, clamp(a + g * 0.75, 0.0, 1.0) * uAlpha);
}
"""


class TunnelLyrics:
    SPACING = 4.5   # Abstand zwischen den Zeilen in der Tiefe
    Z0 = 3.0        # Entfernung der aktuellen Zeile

    def __init__(self, ctx, width, height):
        self.ctx = ctx
        self.W, self.H = width, height
        self.fs = max(24, int(height * 0.078))
        self.font = load_font(FONTS_BOLD, self.fs)
        self.prog = ctx.program(vertex_shader=LINE3D_VERT, fragment_shader=LINE3D_FRAG)
        self.vao = ctx.vertex_array(self.prog, [])
        self.cache = {}
        self.scroll = -1.0
        self.cam = (0.0, 0.0, 0.0)
        self.focal = 1.2
        self._lines_ref = None
        self._shake = 0.0

    def _tex(self, text):
        t = self.cache.get(text)
        if t is None:
            t = TextTex(self.ctx, text, self.font, self.W * 0.75, self.fs * 0.28)
            self.cache[text] = t
        t.used = time.time()
        return t

    def update(self, lines, pos, beat, bass, t, dt):
        """Kamera und Scroll berechnen – vor dem Hintergrund aufrufen, damit beide zusammenpassen."""
        dt = max(0.0, min(dt, 0.1))
        if lines is not self._lines_ref:
            self._lines_ref = lines
            self.scroll = -1.0
        idx = current_index(lines, pos) if lines else 0
        if abs(idx - self.scroll) > 4:
            self.scroll = float(idx) - 1.0
        self.scroll += (idx - self.scroll) * (1 - math.exp(-dt * 4.5))
        self._shake = max(self._shake * math.exp(-dt * 8), beat)
        sh = self._shake * 0.035
        self.cam = (math.sin(t * 0.31) * 0.35 + math.sin(t * 37.0) * sh,
                    math.cos(t * 0.23) * 0.22 + math.cos(t * 41.0) * sh,
                    0.0)
        self.focal = 1.2 - 0.07 * beat - 0.04 * bass
        return {"uCam": self.cam, "uFocal": self.focal, "uScroll": self.scroll}

    def draw(self, target, *, lines, pos, playing, beat, colors, t):
        if not lines:
            return
        ctx = self.ctx
        target.use()
        ctx.viewport = (0, 0, self.W, self.H)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        p = self.prog
        p["uCam"].value = self.cam
        p["uFocal"].value = self.focal
        p["uAspect"].value = self.W / self.H
        p["uTime"].value = t
        p["uColA"].value = colors[0]
        p["uColB"].value = colors[2]
        p["uTex"].value = 0
        idx = current_index(lines, pos)
        # Welteinheiten pro Texturpixel, so dass die aktuelle Zeile in Z0 scharf und gross ist
        k = self.Z0 * 1.0 / (self.H * self.focal)
        lo = max(0, int(math.floor(self.scroll)) - 1)
        hi = min(len(lines) - 1, int(math.ceil(self.scroll)) + 5)
        # von hinten nach vorne zeichnen
        for i in range(hi, lo - 1, -1):
            d = i - self.scroll
            z = self.Z0 + d * self.SPACING
            if z < 0.35:
                continue
            text = lines[i][1].strip() or "• • •"
            tex = self._tex(text)
            side = ((i % 3) - 1) * 0.55
            # kommende Zeilen liegen tiefer im Tunnel und etwas weiter unten -> überlappen nicht
            y = math.sin(i * 1.9) * 0.15 * min(1.0, abs(d)) - 0.75 * min(max(d, 0.0), 2.0)
            alpha = math.exp(-max(d, 0.0) * 0.55) * min(1.0, (z - 0.35) / 1.4)
            alpha *= 1.0 if playing else 0.6
            if i == idx:
                nxt = lines[i + 1][0] if i + 1 < len(lines) else lines[i][0] + 4.0
                prog = min(1.0, max(0.0, (pos - lines[i][0]) / (max(0.3, nxt - lines[i][0]) * 0.85)))
                glow = 1.0 + beat
            elif i < idx:
                prog, glow = 1.0, 0.5
            else:
                prog, glow = 0.0, 0.3
            p["uPos"].value = (side * min(1.0, abs(d) + 0.3), y, z)
            p["uSize"].value = (tex.w * k, tex.h * k)
            p["uRotY"].value = -side * 0.35 * min(1.0, abs(d))
            p["uRotZ"].value = math.sin(i * 2.7) * 0.04
            p["uAlpha"].value = max(0.0, min(1.0, alpha))
            p["uProg"].value = prog
            p["uRows"].value = float(tex.rows)
            p["uPad"].value = tex.pad
            p["uGlow"].value = glow
            tex.tex.use(0)
            self.vao.render(moderngl.TRIANGLE_STRIP, vertices=4)
        ctx.disable(moderngl.BLEND)
        if len(self.cache) > 40:
            now = time.time()
            for key in [key for key, v in self.cache.items() if now - v.used > 10]:
                self.cache.pop(key).release()
