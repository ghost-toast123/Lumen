"""Albumcover: Bild laden, als Textur hochladen und passende Farben herauslesen."""
import colorsys
import io

import numpy as np
import moderngl
from PIL import Image, ImageFilter


def _trim_borders(img):
    """Schneidet schwarze Balken weg (z.B. bei YouTube-Vorschaubildern)."""
    g = np.asarray(img.convert("L"), np.float32)
    rows = np.where(g.mean(axis=1) > 18)[0]
    cols = np.where(g.mean(axis=0) > 18)[0]
    if len(rows) > 10 and len(cols) > 10:
        img = img.crop((cols[0], rows[0], cols[-1] + 1, rows[-1] + 1))
    return img


def _square(img):
    w, h = img.size
    s = min(w, h)
    return img.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))


def extract_palette(img):
    """Drei kräftige, unterschiedliche Farben aus dem Cover (für Schrift und Effekte)."""
    small = img.resize((64, 64))
    q = small.quantize(colors=10, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    cands = []
    for count, idx in q.getcolors():
        r, g, b = (c / 255.0 for c in pal[idx * 3: idx * 3 + 3])
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        cands.append((count * (0.15 + s) * (0.15 + v), h, s, v))
    cands.sort(reverse=True)
    if max(c[2] for c in cands) < 0.12:
        # schwarz-weisses Cover -> kühle, helle Töne
        return ((0.80, 0.84, 0.95), (0.50, 0.62, 0.95), (0.92, 0.92, 0.96))
    picked = []
    for _, h, s, v in cands:
        if s < 0.12:
            continue
        if all(min(abs(h - ph), 1 - abs(h - ph)) > 0.07 for ph, _, _ in picked):
            picked.append((h, s, v))
        if len(picked) == 3:
            break
    while len(picked) < 3:
        h, s, v = picked[0]
        picked.append(((h + 0.09 * len(picked)) % 1.0, s, v))
    out = []
    for h, s, v in picked:
        s = min(1.0, max(s, 0.55))
        v = max(v, 0.9)
        out.append(colorsys.hsv_to_rgb(h, s, v))
    return tuple(out)


class Cover:
    def __init__(self, ctx: moderngl.Context):
        self.ctx = ctx
        self.id = None
        self.has = False
        self.palette = None
        self.sharp = ctx.texture((1, 1), 3, b"\x10\x10\x18")
        self.blur = ctx.texture((1, 1), 3, b"\x10\x10\x18")

    def update(self, thumb_id, data):
        if thumb_id == self.id:
            return
        self.id = thumb_id
        if not data:
            self.has = False
            self.palette = None
            return
        try:
            img = Image.open(io.BytesIO(data)).convert("RGB")
            img = _square(_trim_borders(img))
            sharp = img.resize((512, 512), Image.LANCZOS)
            blur = img.resize((160, 160), Image.LANCZOS).filter(ImageFilter.GaussianBlur(9))
            self.palette = extract_palette(img)
            self.sharp.release()
            self.blur.release()
            self.sharp = self.ctx.texture((512, 512), 3, sharp.tobytes())
            self.sharp.build_mipmaps()
            self.sharp.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
            self.sharp.anisotropy = 8.0
            self.blur = self.ctx.texture((160, 160), 3, blur.tobytes())
            self.blur.filter = (moderngl.LINEAR, moderngl.LINEAR)
            self.blur.repeat_x = self.blur.repeat_y = False
            self.has = True
            print("[Cover] neues Albumcover geladen")
        except Exception as e:
            print("[Cover] konnte Bild nicht lesen:", e)
            self.has = False
            self.palette = None
