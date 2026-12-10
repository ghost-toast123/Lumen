"""GPU-Renderer: kompiliert die Szenen-Shader und zeichnet sie mit moderngl."""
import os
import numpy as np
import moderngl

import paths

SHADER_DIR = os.path.join(paths.RES_DIR, "shaders")

SCENES = [
    ("rings", "Frequenz-Ringe"),
    ("stars", "Sterne"),
    ("blob", "Flüssiger Blob"),
    ("voxels", "Voxel-Landschaft"),
    ("synthwave", "Synthwave"),
    ("ocean", "Ozean bei Nacht"),
    ("galaxy", "Galaxie"),
    ("fireworks", "Feuerwerk"),
    ("userimage", "Eigenes Bild"),
    ("kinetic", "Songtext: Bühne"),
    ("tunnel", "Songtext: 3D-Tunnel"),
]
LYRIC_SCENES = ("kinetic", "tunnel")

THEMES = {
    "Cover": ((1.00, 0.20, 0.75), (0.25, 0.45, 1.00), (0.10, 0.95, 0.90)),  # Farben aus dem Albumcover
    "Neon": ((1.00, 0.20, 0.75), (0.25, 0.45, 1.00), (0.10, 0.95, 0.90)),
    "Sunset": ((1.00, 0.35, 0.10), (0.95, 0.10, 0.45), (1.00, 0.80, 0.25)),
    "Aurora": ((0.10, 1.00, 0.55), (0.15, 0.55, 1.00), (0.65, 0.25, 1.00)),
    "Eis": ((0.55, 0.85, 1.00), (0.20, 0.40, 1.00), (0.90, 0.95, 1.00)),
}

VERT = """
#version 330
out vec2 vUv;
void main() {
    vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    vUv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

BLIT = """
#version 330
in vec2 vUv;
uniform sampler2D uTex;
uniform float uFade;
out vec4 fragColor;
void main() {
    vec3 c = texture(uTex, vUv).rgb * uFade;
    fragColor = vec4(c, 1.0);
}
"""


def _read(name):
    with open(os.path.join(SHADER_DIR, name), "r", encoding="utf-8") as f:
        return f.read()


class Renderer:
    def __init__(self, ctx: moderngl.Context, width: int, height: int, scale: float = 1.0):
        self.ctx = ctx
        self.width, self.height = width, height
        common = _read("common.glsl")
        self.programs = {}
        for key, _ in SCENES:
            src = common + "\n" + _read(key + ".glsl")
            self.programs[key] = ctx.program(vertex_shader=VERT, fragment_shader=src)
        self.blit = ctx.program(vertex_shader=VERT, fragment_shader=BLIT)
        self.vaos = {k: ctx.vertex_array(p, []) for k, p in self.programs.items()}
        self.blit_vao = ctx.vertex_array(self.blit, [])

        self.spec_tex = ctx.texture((64, 1), 1, dtype="f4")
        self.hist_tex = ctx.texture((64, 64), 1, dtype="f4")
        for t in (self.spec_tex, self.hist_tex):
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
        self.fbo = None
        self.set_scale(scale)

    def set_scale(self, scale):
        self.scale = max(0.25, min(1.0, scale))
        w = max(16, int(self.width * self.scale))
        h = max(16, int(self.height * self.scale))
        if self.fbo is not None:
            self.fbo.release()
            self.color.release()
        self.color = self.ctx.texture((w, h), 3)
        self.color.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.fbo = self.ctx.framebuffer(color_attachments=[self.color])
        self.inner_size = (w, h)

    def blit_texture(self, tex, dst):
        """Fertiges Bild (Textur) an eine Stelle im Fenster kopieren. dst = (x, y, w, h), y von unten."""
        self.ctx.viewport = dst
        tex.use(0)
        self.blit["uTex"].value = 0
        self.blit["uFade"].value = 1.0
        self.blit_vao.render(moderngl.TRIANGLES, vertices=3)

    def render(self, scene, u, spectrum, history, colors, fade=1.0, target=None, cover=None, extra=None,
               out_size=None, user_tex=None, dst=None):
        """u: dict mit time, bass, mid, high, level, beat, travel, hue; colors: 3 RGB-Tupel"""
        self.spec_tex.write(np.ascontiguousarray(spectrum, dtype="f4").tobytes())
        self.hist_tex.write(np.ascontiguousarray(history, dtype="f4").tobytes())

        prog = self.programs[scene]
        a, b, c = colors
        values = {
            "uRes": self.inner_size,
            "uTime": u["time"], "uBass": u["bass"], "uMid": u["mid"], "uHigh": u["high"],
            "uLevel": u["level"], "uBeat": u["beat"], "uTravel": u["travel"], "uHue": u["hue"],
            "uColA": a, "uColB": b, "uColC": c,
        }
        values["uHasCover"] = 1.0 if (cover is not None and cover.has) else 0.0
        if extra:
            values.update(extra)
        for k, v in values.items():
            if k in prog:
                if isinstance(v, np.ndarray):
                    prog[k].write(np.ascontiguousarray(v, dtype="f4").tobytes())
                else:
                    prog[k].value = v
        if "uSpec" in prog:
            prog["uSpec"].value = 0
        if "uHist" in prog:
            prog["uHist"].value = 1
        self.spec_tex.use(0)
        self.hist_tex.use(1)
        if user_tex is not None and "uUserImg" in prog:
            prog["uUserImg"].value = 4
            user_tex.use(4)
        if cover is not None:
            if "uCover" in prog:
                prog["uCover"].value = 2
                cover.blur.use(2)
            if "uCoverSharp" in prog:
                prog["uCoverSharp"].value = 3
                cover.sharp.use(3)

        self.fbo.use()
        self.ctx.viewport = (0, 0, *self.inner_size)
        self.vaos[scene].render(moderngl.TRIANGLES, vertices=3)

        tgt = target if target is not None else self.ctx.screen
        tgt.use()
        if dst is not None:
            self.ctx.viewport = dst              # (x, y, w, h) im Zielfenster, y von unten
        else:
            self.ctx.viewport = (0, 0, *(out_size or (self.width, self.height)))
        self.color.use(0)
        self.blit["uTex"].value = 0
        self.blit["uFade"].value = float(fade)
        self.blit_vao.render(moderngl.TRIANGLES, vertices=3)
