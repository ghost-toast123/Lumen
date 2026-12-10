"""Songtext-Overlay: scrollende Zeilen mit Karaoke-Füllung, Glow und Beat-Puls."""
import math
import time

import numpy as np
import moderngl
from PIL import Image, ImageDraw, ImageFilter, ImageFont

VERT = """
#version 330
uniform vec4 uRect;     // Mitte x, Mitte y, Breite, Höhe in Pixeln (y von oben)
uniform vec2 uScreen;
out vec2 vUv;
void main() {
    vec2 c = vec2(gl_VertexID & 1, (gl_VertexID >> 1) & 1);
    vUv = c;
    vec2 px = uRect.xy + (c - 0.5) * uRect.zw;
    gl_Position = vec4(px.x / uScreen.x * 2.0 - 1.0, 1.0 - px.y / uScreen.y * 2.0, 0.0, 1.0);
}
"""

FRAG = """
#version 330
in vec2 vUv;
uniform sampler2D uTex;   // r = Schrift, g = weichgezeichnet (Glow)
uniform float uAlpha;
uniform float uProg;      // Karaoke-Fortschritt 0..1
uniform float uRows;
uniform vec2  uPad;       // Rand als Anteil der Texturgrösse
uniform float uGlow;
uniform float uTime;
uniform vec3  uColA;
uniform vec3  uColB;
out vec4 fragColor;
void main() {
    vec2 t = texture(uTex, vUv).rg;
    float m = t.r, g = t.g;
    vec2 inner = clamp((vUv - uPad) / (1.0 - 2.0 * uPad), 0.0, 1.0);
    float row = min(floor(inner.y * uRows), uRows - 1.0);
    float rowf = (row + inner.x) / uRows;
    float lit = 1.0 - smoothstep(uProg - 0.012, uProg + 0.012, rowf);
    vec3 grad = mix(uColA, uColB, clamp(inner.x + 0.25 * sin(uTime * 0.8 + inner.y * 3.0), 0.0, 1.0));
    vec3 litCol = mix(vec3(1.0), grad, 0.30);
    vec3 col = mix(vec3(0.82), litCol, lit);
    float a = m * mix(0.55, 1.0, lit);
    float lum = dot(grad, vec3(0.299, 0.587, 0.114));
    vec3 glow = grad * g * uGlow * (0.25 + 0.75 * lit) * mix(0.8, 0.35, lum);
    fragColor = vec4((col * a + glow) * uAlpha, clamp(a + g * 0.7, 0.0, 1.0) * uAlpha);
}
"""

IMG_FRAG = """
#version 330
in vec2 vUv;
uniform sampler2D uImg;
uniform float uAlpha;
uniform vec2 uPx;       // Grösse in Pixeln (für runde Ecken)
out vec4 fragColor;
void main() {
    vec3 c = texture(uImg, vUv).rgb;
    vec2 q = abs(vUv - 0.5) * uPx;
    float r = uPx.x * 0.12;
    vec2 dq = max(q - (uPx * 0.5 - r), 0.0);
    float a = 1.0 - smoothstep(r - 1.5, r, length(dq));
    fragColor = vec4(c * a * uAlpha, a * uAlpha);
}
"""

FONTS_BOLD = ["seguibl.ttf", "segoeuib.ttf", "arialbd.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "DejaVuSans-Bold.ttf"]
FONTS_SEMI = ["seguisb.ttf", "segoeui.ttf", "arial.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "DejaVuSans.ttf"]


def load_font(names, size):
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


class TextTex:
    def __init__(self, ctx, text, font, max_w, blur):
        words = text.split()
        rows, cur = [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if cur and font.getlength(trial) > max_w:
                rows.append(cur)
                cur = w
            else:
                cur = trial
        if cur or not rows:
            rows.append(cur)
        asc, desc = font.getmetrics()
        lh = int((asc + desc) * 1.08)
        pad = int(blur * 3) + 2
        tw = int(max(font.getlength(r) for r in rows)) + 1
        w, h = tw + 2 * pad, lh * len(rows) + 2 * pad
        img = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(img)
        for i, r in enumerate(rows):
            x = (w - font.getlength(r)) / 2
            d.text((x, pad + i * lh), r, font=font, fill=255)
        glow = img.filter(ImageFilter.GaussianBlur(blur))
        g = np.asarray(glow, np.float32)
        g = np.clip(g * 2.2, 0, 255)  # Glow kräftiger
        data = np.dstack([np.asarray(img, np.uint8), g.astype(np.uint8)])
        self.tex = ctx.texture((w, h), 2, np.ascontiguousarray(data).tobytes())
        self.tex.build_mipmaps()
        self.tex.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        self.w, self.h = w, h
        self.rows = len(rows)
        self.pad = (pad / w, pad / h)
        self.used = time.time()

    def release(self):
        self.tex.release()


class LyricsOverlay:
    def __init__(self, ctx, width, height):
        self.ctx = ctx
        self.W, self.H = width, height
        self.prog = ctx.program(vertex_shader=VERT, fragment_shader=FRAG)
        self.vao = ctx.vertex_array(self.prog, [])
        self.img_prog = ctx.program(vertex_shader=VERT, fragment_shader=IMG_FRAG)
        self.img_vao = ctx.vertex_array(self.img_prog, [])
        self.fs = max(18, int(height * 0.056))
        self.font = load_font(FONTS_BOLD, self.fs)
        self.font_small = load_font(FONTS_SEMI, max(12, int(height * 0.026)))
        self.cache = {}
        self.scroll = -1.0
        self.vis = 0.0
        self.card_alpha = 0.0
        self.card_key = None
        self.card_start = 0.0
        self._lines_ref = None

    def _tex(self, text, small=False):
        key = (text, small)
        t = self.cache.get(key)
        if t is None:
            if small:
                t = TextTex(self.ctx, text, self.font_small, self.W * 0.6, self.fs * 0.12)
            else:
                t = TextTex(self.ctx, text, self.font, self.W * 0.78, self.fs * 0.30)
            self.cache[key] = t
        t.used = time.time()
        return t

    def _gc(self):
        if len(self.cache) > 30:
            now = time.time()
            for k in [k for k, t in self.cache.items() if now - t.used > 8.0]:
                self.cache.pop(k).release()

    def _draw(self, tex, cx, cy, scale, alpha, prog, glow, u):
        if alpha <= 0.003:
            return
        p = self.prog
        p["uRect"].value = (cx, cy, tex.w * scale, tex.h * scale)
        p["uAlpha"].value = min(1.0, alpha)
        p["uProg"].value = prog
        p["uRows"].value = float(tex.rows)
        p["uPad"].value = tex.pad
        p["uGlow"].value = glow
        tex.tex.use(0)
        self.vao.render(moderngl.TRIANGLE_STRIP, vertices=4)

    def draw(self, target, *, lines, status, pos, playing, track_key, title, artist,
             beat, col_a, col_b, t, dt, position="center", cover=None, card_y=None):
        dt = max(0.0, min(dt, 0.1))
        has_lyrics = bool(lines) and status == "ok" and track_key is not None
        if lines is not self._lines_ref:
            self._lines_ref = lines
            self.scroll = -1.0
        self.vis += ((1.0 if has_lyrics else 0.0) - self.vis) * (1 - math.exp(-dt * 4.0))

        # Titelkarte bei jedem neuen Song ein paar Sekunden zeigen
        if track_key != self.card_key:
            self.card_key = track_key
            self.card_start = t
        show_card = track_key is not None and t - self.card_start < 7.0 and bool(title)
        self.card_alpha += ((1.0 if show_card else 0.0) - self.card_alpha) * (1 - math.exp(-dt * 3.0))

        if self.vis < 0.003 and self.card_alpha < 0.003:
            self._gc()
            return

        target.use()
        self.ctx.viewport = (0, 0, self.W, self.H)
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        p = self.prog
        p["uScreen"].value = (self.W, self.H)
        p["uTime"].value = t
        p["uColA"].value = col_a
        p["uColB"].value = col_b
        p["uTex"].value = 0

        base_y = self.H * (0.5 if position == "center" else 0.76)
        lh = self.fs * 1.25
        gap = self.fs * 0.6

        if lines:
            # aktuelle Zeile bestimmen
            idx = -1
            for i, (ts, _) in enumerate(lines):
                if ts <= pos:
                    idx = i
                else:
                    break
            if abs(idx - self.scroll) > 3:
                self.scroll = float(idx)
            self.scroll += (idx - self.scroll) * (1 - math.exp(-dt * 8.0))

            texts = [txt if txt.strip() else "• • •" for _, txt in lines]
            lo = max(0, int(math.floor(self.scroll)) - 2)
            hi = min(len(lines) - 1, int(math.ceil(self.scroll)) + 3)

            # Positionen über Zeilenhöhen aufsummieren (mehrzeilige Zeilen brauchen mehr Platz)
            slots = {}
            for i in range(lo, hi + 1):
                tex = self._tex(texts[i])
                slots[i] = tex.rows * lh * 0.82 + gap
            centers, acc = {}, 0.0
            for i in range(lo, hi + 1):
                centers[i] = acc + slots[i] / 2
                acc += slots[i]
            f = self.scroll - math.floor(self.scroll)
            i0 = min(max(int(math.floor(self.scroll)), lo), hi)
            i1 = min(i0 + 1, hi)
            if self.scroll >= lo:
                c_scroll = centers[i0] * (1 - f) + centers[i1] * f
            else:
                c_scroll = centers[lo] - slots[lo] * min(1.0, lo - self.scroll)

            for i in range(lo, hi + 1):
                d = i - self.scroll
                ad = abs(d)
                if ad > 2.6:
                    continue
                tex = self._tex(texts[i])
                y = base_y + (centers[i] - c_scroll)
                scale = 1.0 - 0.30 * min(ad, 1.0)
                alpha = (1.0 - min(ad, 1.0) * 0.55) * max(0.0, 1.0 - max(ad - 1.0, 0.0) * 0.7)
                if i == idx:
                    nxt = lines[i + 1][0] if i + 1 < len(lines) else lines[i][0] + 4.0
                    span = max(0.3, nxt - lines[i][0])
                    prog = min(1.0, (pos - lines[i][0]) / (span * 0.85))
                    scale += 0.035 * beat * (1.0 - ad)
                    glow = 0.9 + 0.9 * beat
                elif i < idx:
                    prog, glow = 1.0, 0.25
                else:
                    prog, glow = 0.0, 0.15
                if not playing:
                    alpha *= 0.6
                self._draw(tex, self.W / 2, y, scale, alpha * self.vis, prog, glow, None)

        if self.card_alpha > 0.003 and title:
            label = f"{title}" + (f"  ·  {artist}" if artist else "")
            tex = self._tex(label, small=True)
            cy = card_y if card_y is not None else (self.H * 0.1 if self.vis > 0.5 else base_y)
            a = self.card_alpha * 0.95
            if cover is not None and cover.has:
                size = self.font_small.size * 2.6
                gap = self.font_small.size * 0.5
                total = size + gap + tex.w
                x0 = self.W / 2 - total / 2
                ip = self.img_prog
                ip["uScreen"].value = (self.W, self.H)
                ip["uRect"].value = (x0 + size / 2, cy, size, size)
                ip["uPx"].value = (size, size)
                ip["uAlpha"].value = a
                ip["uImg"].value = 0
                cover.sharp.use(0)
                self.img_vao.render(moderngl.TRIANGLE_STRIP, vertices=4)
                tx = x0 + size + gap + tex.w / 2
            else:
                tx = self.W / 2
            self._draw(tex, tx, cy, 1.0, a, 1.0, 0.7, None)

        self.ctx.disable(moderngl.BLEND)
        self._gc()

    def draw_info(self, target, texts, area, col_a, col_b, t, top=0.035):
        """Kleine Infos (Wetter, Countdown) rechts oben im Bereich area=(x, y, w, h)."""
        texts = [s for s in texts if s]
        if not texts:
            return
        target.use()
        self.ctx.viewport = (0, 0, self.W, self.H)
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = (moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA)
        p = self.prog
        p["uScreen"].value = (self.W, self.H)
        p["uTime"].value = t
        p["uColA"].value = col_a
        p["uColB"].value = col_b
        p["uTex"].value = 0
        ax, ay, aw, ah = area
        y = ay + ah * top
        for s in texts:
            tex = self._tex(s, small=True)
            ink = tex.w - (tex.h - self.font_small.size * 1.3)
            x = ax + aw - ah * 0.03 - ink / 2
            y += tex.h * 0.5
            self._draw(tex, x, y, 1.0, 0.85, 1.0, 0.35, None)
            y += tex.h * 0.35
        self.ctx.disable(moderngl.BLEND)
