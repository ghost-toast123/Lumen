"""Mini-Player auf dem Desktop: Cover, Titel, Fortschritt und Knöpfe für Zurück / Play-Pause / Weiter.

Ein kleines, rahmenloses Fenster, das hinter allen anderen Fenstern bleibt (wie ein Desktop-Widget).
Läuft mit tkinter in einem eigenen Thread.
"""
import ctypes
import io
import threading

FONT = "Segoe UI"
BG = "#15121f"
W, H = 380, 104


def _hex(c):
    return "#%02x%02x%02x" % tuple(int(max(0, min(1, v)) * 255) for v in c)


class MiniPlayer:
    def __init__(self, get_state, control, save_pos, start_pos=None):
        """get_state() -> dict(title, artist, playing, pos, duration, cover_id, cover_bytes, accent)"""
        self.get_state = get_state
        self.control = control
        self.save_pos = save_pos
        self.start_pos = start_pos
        self.visible_wanted = True
        self._stop = False
        self._thread = None

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def stop(self):
        self._stop = True
        if self._thread is not None:
            self._thread.join(1.5)

    def set_enabled(self, on):
        self.visible_wanted = bool(on)

    # ------------------------------------------------------------------
    def _run(self):
        try:
            import tkinter as tk
            from tkinter import font as tkfont
            from PIL import Image, ImageDraw, ImageTk
        except Exception as e:
            print("[Mini-Player] tkinter nicht verfügbar:", e)
            return
        root = tk.Tk()
        root.withdraw()
        root.overrideredirect(True)
        root.configure(bg=BG)
        root.attributes("-alpha", 0.96)

        x, y = self._initial_pos(root)
        root.geometry(f"{W}x{H}+{x}+{y}")
        cv = tk.Canvas(root, width=W, height=H, bg=BG, highlightthickness=0, bd=0)
        cv.pack()

        state = {"cover_id": None, "photo": None, "drag": None, "shown": False, "accent": "#ff3cc8"}
        cover_item = cv.create_image(16, H // 2, anchor="w")
        title = cv.create_text(104, 30, anchor="w", fill="#ece9f5", font=(FONT, 11, "bold"), text="")
        artist = cv.create_text(104, 50, anchor="w", fill="#8f88a8", font=(FONT, 9), text="")
        cv.create_rectangle(104, 66, W - 18, 69, fill="#2a2540", width=0)
        prog = cv.create_rectangle(104, 66, 104, 69, fill=state["accent"], width=0)
        # Knöpfe als gezeichnete Formen (funktioniert ohne spezielle Schriften)
        def draw_icon(name, cx, cy, tag):
            col = "#ece9f5"
            if name == "prev":
                cv.create_rectangle(cx - 9, cy - 7, cx - 7, cy + 7, fill=col, width=0, tags=tag)
                cv.create_polygon(cx + 7, cy - 7, cx + 7, cy + 7, cx - 6, cy, fill=col, tags=tag)
            elif name == "next":
                cv.create_rectangle(cx + 7, cy - 7, cx + 9, cy + 7, fill=col, width=0, tags=tag)
                cv.create_polygon(cx - 7, cy - 7, cx - 7, cy + 7, cx + 6, cy, fill=col, tags=tag)
            elif name == "play":
                cv.create_polygon(cx - 6, cy - 9, cx - 6, cy + 9, cx + 9, cy, fill=col, tags=tag)
            elif name == "pause":
                cv.create_rectangle(cx - 7, cy - 8, cx - 2, cy + 8, fill=col, width=0, tags=tag)
                cv.create_rectangle(cx + 2, cy - 8, cx + 7, cy + 8, fill=col, width=0, tags=tag)

        def bind_btn(name, tags, hit):
            for t in tags:
                cv.tag_bind(t, "<Button-1>", lambda e: self.control("playpause" if name == "play" else name))
                cv.tag_bind(t, "<Enter>", lambda e: cv.itemconfigure(hit, fill="#2a2540"))
                cv.tag_bind(t, "<Leave>", lambda e: cv.itemconfigure(hit, fill=BG))

        btn_pos = {"prev": 175, "play": 233, "next": 291}
        hits = {}
        for name, bx in btn_pos.items():
            hits[name] = cv.create_oval(bx - 16, 74, bx + 16, 102, fill=BG, outline="", tags=("btn_" + name,))
            draw_icon(name, bx, 88, "btn_%s_icon" % name)
            bind_btn(name, ("btn_" + name, "btn_%s_icon" % name), hits[name])
        state["playing"] = None

        def cover_photo(data):
            try:
                img = Image.open(io.BytesIO(data)).convert("RGB")
                s = min(img.size)
                img = img.crop(((img.width - s) // 2, (img.height - s) // 2,
                                (img.width + s) // 2, (img.height + s) // 2)).resize((72, 72), Image.LANCZOS)
            except Exception:
                img = Image.new("RGB", (72, 72), "#2a2540")
            mask = Image.new("L", (288, 288), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, 287, 287), radius=40, fill=255)
            mask = mask.resize((72, 72), Image.LANCZOS)
            bg = Image.new("RGB", (72, 72), BG)
            bg.paste(img, (0, 0), mask)
            return ImageTk.PhotoImage(bg)

        def elide(text, px, fnt):
            f = tkfont.Font(root=root, font=fnt)
            if f.measure(text) <= px:
                return text
            while text and f.measure(text + "…") > px:
                text = text[:-1]
            return text + "…"

        # Verschieben mit der Maus, Position merken
        def press(e):
            state["drag"] = (e.x_root - root.winfo_x(), e.y_root - root.winfo_y())

        def move(e):
            if state["drag"]:
                dx, dy = state["drag"]
                root.geometry(f"+{e.x_root - dx}+{e.y_root - dy}")

        def release(e):
            if state["drag"]:
                state["drag"] = None
                self.save_pos([root.winfo_x(), root.winfo_y()])
                to_bottom()

        for seq, fn in (("<ButtonPress-1>", press), ("<B1-Motion>", move), ("<ButtonRelease-1>", release)):
            cv.bind(seq, fn, add="+")

        def to_bottom():
            try:
                hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
                ctypes.windll.user32.SetWindowPos(hwnd, 1, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0010)  # HWND_BOTTOM
            except Exception:
                pass

        def round_corners():
            try:
                hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
                pref = ctypes.c_int(2)  # DWMWCP_ROUND (Windows 11)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), 4)
            except Exception:
                pass

        def tick():
            if self._stop:
                root.destroy()
                return
            try:
                s = self.get_state()
            except Exception:
                s = {}
            show = self.visible_wanted and bool(s.get("title"))
            if show and not state["shown"]:
                root.deiconify()
                round_corners()
                to_bottom()
                state["shown"] = True
            elif not show and state["shown"]:
                root.withdraw()
                state["shown"] = False
            if show:
                acc = _hex(s.get("accent") or (1.0, 0.24, 0.78))
                if acc != state["accent"]:
                    state["accent"] = acc
                    cv.itemconfigure(prog, fill=acc)
                cv.itemconfigure(title, text=elide(s.get("title", ""), W - 122, (FONT, 11, "bold")))
                cv.itemconfigure(artist, text=elide(s.get("artist", ""), W - 122, (FONT, 9)))
                playing = bool(s.get("playing"))
                if playing != state["playing"]:
                    state["playing"] = playing
                    cv.delete("btn_play_icon")
                    draw_icon("pause" if playing else "play", btn_pos["play"], 88, "btn_play_icon")
                    bind_btn("play", ("btn_play_icon",), hits["play"])
                dur = s.get("duration") or 0
                frac = max(0.0, min(1.0, (s.get("pos") or 0) / dur)) if dur > 0 else 0.0
                cv.coords(prog, 104, 66, 104 + (W - 18 - 104) * frac, 69)
                if s.get("cover_id") != state["cover_id"]:
                    state["cover_id"] = s.get("cover_id")
                    state["photo"] = cover_photo(s.get("cover_bytes") or b"")
                    cv.itemconfigure(cover_item, image=state["photo"])
            root.after(250, tick)

        root.after(200, tick)
        try:
            root.mainloop()
        except Exception as e:
            print("[Mini-Player] beendet:", e)
        # Tk-Objekte im eigenen Thread aufräumen (sonst Absturz beim Programmende)
        import gc
        state.clear()
        cv = root = None
        gc.collect()

    def _initial_pos(self, root):
        if self.start_pos and len(self.start_pos) == 2:
            return int(self.start_pos[0]), int(self.start_pos[1])
        # unten rechts über der Taskleiste (Arbeitsbereich)
        try:
            from ctypes import wintypes
            r = wintypes.RECT()
            ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0)
            return r.right - W - 24, r.bottom - H - 24
        except Exception:
            return root.winfo_screenwidth() - W - 24, root.winfo_screenheight() - H - 80
