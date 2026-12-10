"""Lokaler Steuer-Server: das App-Fenster (HTML) spricht hierüber mit dem Wallpaper.

Läuft nur auf 127.0.0.1 und verlangt ein zufälliges Token – andere Webseiten oder
Geräte im Netz können Lumen nicht steuern.
"""
import json
import os
import secrets
import shutil
import subprocess
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import paths


class ControlServer:
    def __init__(self, app):
        self.app = app
        self.token = secrets.token_urlsafe(24)
        handler = self._make_handler()
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        try:
            os.makedirs(paths.DATA_DIR, exist_ok=True)
            with open(paths.INSTANCE_FILE, "w", encoding="utf-8") as f:
                json.dump({"port": self.port, "token": self.token, "pid": os.getpid()}, f)
        except Exception as e:
            print("[Server] instance.json:", e)
        print(f"[Server] läuft auf Port {self.port}")

    def stop(self):
        try:
            os.remove(paths.INSTANCE_FILE)
        except OSError:
            pass
        self.httpd.shutdown()

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/?t={self.token}"

    def open_window(self):
        """Öffnet das App-Fenster: Edge im App-Modus (ohne Adressleiste), sonst Standardbrowser."""
        url = self.url
        cands = [
            os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%LocalAppData%\Microsoft\Edge\Application\msedge.exe"),
            os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
            os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        ]
        exe = next((c for c in cands if os.path.isfile(c)), None) or shutil.which("msedge")
        if exe:
            profile = os.path.join(paths.DATA_DIR, "ui-profile")
            try:
                subprocess.Popen([exe, f"--app={url}", "--window-size=1200,780",
                                  f"--user-data-dir={profile}", "--no-first-run",
                                  "--no-default-browser-check", "--disable-features=Translate"],
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                return
            except Exception as e:
                print("[Server] Edge-Start fehlgeschlagen:", e)
        webbrowser.open(url)

    def _make_handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _authorized(self, qs):
                tok = self.headers.get("X-Lumen-Token") or (qs.get("t") or [""])[0]
                return secrets.compare_digest(tok, server.token)

            def _send(self, code, body=b"", ctype="application/json", cache=False):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "max-age=3600" if cache else "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def _json(self, obj, code=200):
                self._send(code, json.dumps(obj).encode("utf-8"))

            def do_GET(self):
                u = urlparse(self.path)
                qs = parse_qs(u.query)
                if not self._authorized(qs):
                    return self._send(403, b"forbidden", "text/plain")
                if u.path == "/":
                    with open(os.path.join(paths.RES_DIR, "ui", "index.html"), "rb") as f:
                        html = f.read().replace(b"__TOKEN__", server.token.encode())
                    return self._send(200, html, "text/html; charset=utf-8")
                if u.path == "/icon.png":
                    with open(os.path.join(paths.RES_DIR, "icon.png"), "rb") as f:
                        return self._send(200, f.read(), "image/png", cache=True)
                if u.path == "/api/state":
                    return self._json(server.app.get_state())
                if u.path == "/api/cover":
                    data = server.app.cover_bytes()
                    if not data:
                        return self._send(404, b"", "text/plain")
                    ctype = "image/png" if data[:4] == b"\x89PNG" else "image/jpeg"
                    return self._send(200, data, ctype)
                if u.path.startswith("/thumb/"):
                    data = server.app.thumbs.get(u.path[7:].replace(".png", ""))
                    if not data:
                        return self._send(404, b"", "text/plain")
                    return self._send(200, data, "image/png")
                if u.path == "/api/remote_qr":
                    rem = getattr(server.app, "remote", None)
                    if rem is None:
                        return self._send(404, b"", "text/plain")
                    return self._send(200, rem.qr_png(), "image/png")
                if u.path == "/api/stats":
                    import stats
                    period = (qs.get("period") or ["week"])[0]
                    return self._json(stats.summary(period))
                self._send(404, b"not found", "text/plain")

            def do_POST(self):
                u = urlparse(self.path)
                if not self._authorized({}):     # POST nur mit Token im Header
                    return self._send(403, b"forbidden", "text/plain")
                n = int(self.headers.get("Content-Length") or 0)
                if u.path == "/api/upload_bg":
                    import userbg
                    if n <= 0 or n > 30 * 1024 * 1024:
                        return self._json({"ok": False, "error": "Datei ist leer oder grösser als 30 MB"}, 400)
                    err = userbg.store_upload(self.rfile.read(n))
                    return self._json({"ok": err is None, "error": err})
                if n > 65536:
                    return self._json({"ok": False, "error": "zu gross"}, 413)
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except Exception:
                    return self._json({"ok": False, "error": "bad json"}, 400)
                if u.path == "/api/set":
                    errors = {}
                    for k, v in body.items():
                        err = server.app.set_option(k, v)
                        if err:
                            errors[k] = err
                    return self._json({"ok": not errors, "errors": errors})
                if u.path == "/api/action":
                    server.app.action(str(body.get("name", "")))
                    return self._json({"ok": True})
                self._send(404, b"not found", "text/plain")

        return Handler


def signal_running_instance(action="open_ui", instance_file=None, header="X-Lumen-Token"):
    """Wird Lumen ein zweites Mal gestartet, bittet es die laufende Instanz, das Fenster zu öffnen."""
    import urllib.request
    try:
        with open(instance_file or paths.INSTANCE_FILE, "r", encoding="utf-8") as f:
            inst = json.load(f)
        req = urllib.request.Request(
            f"http://127.0.0.1:{inst['port']}/api/action",
            data=json.dumps({"name": action}).encode(),
            headers={header: inst["token"], "Content-Type": "application/json"},
            method="POST")
        urllib.request.urlopen(req, timeout=3).read()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- Handy-Fernbedienung

REMOTE_SET = {"scene", "theme", "lyric_style", "stage_bg", "star_bg", "lyrics"}
REMOTE_ACTIONS = {"next_scene", "prev_scene", "media_playpause", "media_next", "media_prev", "pause"}
REMOTE_PORTS = (47800, 47801, 47802, 0)


def local_ip():
    """IP-Adresse dieses PCs im WLAN/LAN (es wird dabei nichts gesendet)."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.168.1.1", 9))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def remote_token(renew=False):
    path = os.path.join(paths.DATA_DIR, "remote_token")
    if not renew:
        try:
            with open(path, "r", encoding="utf-8") as f:
                tok = f.read().strip()
            if len(tok) >= 16:
                return tok
        except OSError:
            pass
    tok = secrets.token_urlsafe(18)
    os.makedirs(paths.DATA_DIR, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(tok)
    return tok


class RemoteServer:
    """Zweiter Server im WLAN fürs Handy. Kann nur Szenen, Farben, Songtext und Wiedergabe steuern –
    nichts beenden, keine Ordner öffnen, keinen Autostart ändern. Eigener Schlüssel, nur per QR-Code."""

    def __init__(self, app):
        self.app = app
        self.token = remote_token()
        self.httpd = None
        handler = self._make_handler()
        for port in REMOTE_PORTS:
            try:
                self.httpd = ThreadingHTTPServer(("0.0.0.0", port), handler)
                break
            except OSError:
                continue
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        print(f"[Handy] Fernbedienung auf Port {self.port}")

    def stop(self):
        try:
            self.httpd.shutdown()
            self.httpd.server_close()
        except Exception:
            pass

    @property
    def url(self):
        return f"http://{local_ip()}:{self.port}/r?t={self.token}"

    def qr_png(self):
        import io
        import qrcode
        img = qrcode.make(self.url, box_size=8, border=2)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def _make_handler(self):
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _ok(self, qs):
                tok = self.headers.get("X-Lumen-Remote") or (qs.get("t") or [""])[0]
                return secrets.compare_digest(tok, server.token)

            def _send(self, code, body=b"", ctype="application/json"):
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                u = urlparse(self.path)
                qs = parse_qs(u.query)
                if not self._ok(qs):
                    return self._send(403, b"forbidden", "text/plain")
                if u.path == "/r":
                    with open(os.path.join(paths.RES_DIR, "ui", "remote.html"), "rb") as f:
                        html = f.read().replace(b"__TOKEN__", server.token.encode())
                    return self._send(200, html, "text/html; charset=utf-8")
                if u.path == "/api/r/state":
                    s = server.app.get_state()
                    slim = {k: s[k] for k in ("cfg", "pending_scene", "scenes", "styles", "stage_bgs", "themes",
                                              "cover_palette", "now", "paused")}
                    slim["cfg"] = {k: s["cfg"].get(k) for k in ("scene", "theme", "lyric_style", "stage_bg",
                                                                 "star_bg", "lyrics")}
                    return self._send(200, json.dumps(slim).encode())
                if u.path == "/api/r/cover":
                    data = server.app.cover_bytes()
                    if not data:
                        return self._send(404, b"", "text/plain")
                    return self._send(200, data, "image/png" if data[:4] == b"\x89PNG" else "image/jpeg")
                if u.path.startswith("/thumb/"):
                    data = server.app.thumbs.get(u.path[7:].replace(".png", ""))
                    return self._send(200, data, "image/png") if data else self._send(404, b"", "text/plain")
                if u.path == "/icon.png":
                    with open(os.path.join(paths.RES_DIR, "icon.png"), "rb") as f:
                        return self._send(200, f.read(), "image/png")
                self._send(404, b"not found", "text/plain")

            def do_POST(self):
                u = urlparse(self.path)
                if not self._ok({}):
                    return self._send(403, b"forbidden", "text/plain")
                n = min(int(self.headers.get("Content-Length") or 0), 4096)
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except Exception:
                    return self._send(400, b"{}")
                if u.path == "/api/r/set":
                    for k, v in body.items():
                        if k in REMOTE_SET:
                            server.app.set_option(k, v)
                    return self._send(200, b'{"ok":true}')
                if u.path == "/api/r/action":
                    name = str(body.get("name", ""))
                    if name in REMOTE_ACTIONS:
                        server.app.action(name)
                    return self._send(200, b'{"ok":true}')
                self._send(404, b"not found", "text/plain")

        return Handler
