"""Eigenes Bild oder animiertes GIF als Hintergrund (Szene "Eigenes Bild")."""
import io
import os

import moderngl
from PIL import Image, ImageSequence

import paths

FILE_BASE = os.path.join(paths.DATA_DIR, "eigener_hintergrund")
MAX_SIDE = 2560
MAX_FRAMES = 120


def saved_file():
    for ext in (".gif", ".png", ".jpg", ".webp"):
        if os.path.exists(FILE_BASE + ext):
            return FILE_BASE + ext
    return None


def store_upload(data):
    """Prüft und speichert ein hochgeladenes Bild. Gibt eine Fehlermeldung oder None zurück."""
    if len(data) > 30 * 1024 * 1024:
        return "Datei ist zu gross (max. 30 MB)"
    try:
        img = Image.open(io.BytesIO(data))
        img.verify()
        img = Image.open(io.BytesIO(data))
        fmt = (img.format or "").upper()
    except Exception:
        return "Das ist kein Bild, das Lumen lesen kann (PNG, JPG, WEBP oder GIF)"
    ext = {"GIF": ".gif", "PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}.get(fmt)
    if not ext:
        return "Bitte ein PNG, JPG, WEBP oder GIF verwenden"
    os.makedirs(paths.DATA_DIR, exist_ok=True)
    old = saved_file()
    if old:
        os.remove(old)
    with open(FILE_BASE + ext, "wb") as f:
        f.write(data)
    return None


class UserBackground:
    def __init__(self, ctx: moderngl.Context):
        self.ctx = ctx
        self.frames = []        # [(Textur, Dauer in s)]
        self.aspect = 16 / 9
        self.loaded_mtime = None
        self.has = False
        self.dummy = ctx.texture((1, 1), 3, b"\x10\x10\x18")

    def refresh(self):
        path = saved_file()
        mtime = os.path.getmtime(path) if path else None
        if mtime == self.loaded_mtime:
            return
        self.loaded_mtime = mtime
        for tex, _ in self.frames:
            tex.release()
        self.frames = []
        self.has = False
        if not path:
            return
        try:
            img = Image.open(path)
            seq = list(ImageSequence.Iterator(img))[:MAX_FRAMES] if getattr(img, "is_animated", False) else [img]
            for fr in seq:
                dur = (fr.info.get("duration") or 100) / 1000.0
                fr = fr.convert("RGB")
                if max(fr.size) > MAX_SIDE:
                    fr.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
                tex = self.ctx.texture(fr.size, 3, fr.tobytes())
                tex.build_mipmaps()
                tex.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
                tex.repeat_x = tex.repeat_y = False
                self.frames.append((tex, max(0.02, dur)))
            self.aspect = seq[0].size[0] / max(1, seq[0].size[1])
            self.has = True
            print(f"[Hintergrund] eigenes Bild geladen ({len(self.frames)} Bild(er))")
        except Exception as e:
            print("[Hintergrund] Bild nicht lesbar:", e)

    def texture_at(self, t):
        if not self.frames:
            return self.dummy
        if len(self.frames) == 1:
            return self.frames[0][0]
        total = sum(d for _, d in self.frames)
        x = t % total
        for tex, d in self.frames:
            if x < d:
                return tex
            x -= d
        return self.frames[-1][0]
