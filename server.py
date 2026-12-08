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
                self._send(404, b"not found", "text/plain")

            def do_POST(self):
                u = urlparse(self.path)
                if not self._authorized({}):     # POST nur mit Token im Header
                    return self._send(403, b"forbidden", "text/plain")
                n = int(self.headers.get("Content-Length") or 0)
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
