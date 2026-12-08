"""Automatische Updates über GitHub Releases.

Ablauf: Lumen fragt GitHub nach dem neuesten Release. Ist es neuer, lädt es den Installer
(Lumen-Setup-x.y.z.exe), prüft die SHA-256-Prüfsumme und startet ihn im Hintergrund.
Danach beendet sich Lumen; der Installer ersetzt die Dateien und startet Lumen neu.
"""
import hashlib
import json
import os
import re
import subprocess
import tempfile
import threading
import time
import urllib.request

import paths

API = "https://api.github.com/repos/{repo}/releases/latest"
UA = "Lumen-Updater"


def parse_version(v):
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def _get(url, accept="application/vnd.github+json", timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    return urllib.request.urlopen(req, timeout=timeout)


class Updater:
    def __init__(self, repo, current_version, api_url=None):
        self.repo = repo
        self.current = current_version
        self.api_url = api_url or (API.format(repo=repo) if repo else None)
        self.lock = threading.Lock()
        self.status = "idle"   # idle | checking | uptodate | available | downloading | installing | error | unsupported
        self.latest = None
        self.notes = ""
        self.progress = 0.0
        self.error = ""
        self.checked_at = 0.0
        self._asset = None
        self._sha = None
        if not paths.FROZEN or not repo:
            self.status = "unsupported"

    @property
    def supported(self):
        return self.status != "unsupported"

    def state(self):
        with self.lock:
            return {"status": self.status, "current": self.current, "latest": self.latest,
                    "notes": self.notes, "progress": round(self.progress, 3), "error": self.error,
                    "checked_at": self.checked_at, "repo": self.repo}

    def _set(self, **kw):
        with self.lock:
            for k, v in kw.items():
                setattr(self, k, v)

    # ---------- Prüfen
    def check_async(self):
        if not self.supported or self.status in ("checking", "downloading", "installing"):
            return
        threading.Thread(target=self.check, daemon=True).start()

    def check(self):
        self._set(status="checking", error="")
        try:
            with _get(self.api_url) as r:
                rel = json.loads(r.read().decode("utf-8"))
            tag = rel.get("tag_name", "")
            assets = rel.get("assets", [])
            setup = next((a for a in assets if re.match(r"Lumen-Setup-.*\.exe$", a.get("name", ""))), None)
            newer = parse_version(tag) > parse_version(self.current)
            if not newer or setup is None or rel.get("draft") or rel.get("prerelease"):
                self._set(status="uptodate", latest=tag.lstrip("v") or None, checked_at=time.time())
                return
            sha = None
            digest = setup.get("digest") or ""
            if digest.startswith("sha256:"):
                sha = digest.split(":", 1)[1].lower()
            if not sha:
                sums = next((a for a in assets if a.get("name") == "SHA256SUMS.txt"), None)
                if sums:
                    with _get(sums["browser_download_url"], "application/octet-stream") as r:
                        for line in r.read().decode("utf-8", "replace").splitlines():
                            parts = line.split()
                            if len(parts) == 2 and parts[1].lstrip("*") == setup["name"]:
                                sha = parts[0].lower()
            self._asset = setup
            self._sha = sha
            body = (rel.get("body") or "").strip()
            self._set(status="available", latest=tag.lstrip("v"), notes=body[:2000], checked_at=time.time())
            print(f"[Update] Neue Version {tag} verfügbar")
        except urllib.error.HTTPError as e:
            if e.code == 404:   # noch kein Release veröffentlicht
                self._set(status="uptodate", checked_at=time.time())
                return
            print("[Update] Prüfen fehlgeschlagen:", e)
            self._set(status="error", error=f"GitHub antwortet nicht ({e.code})", checked_at=time.time())
        except Exception as e:
            print("[Update] Prüfen fehlgeschlagen:", e)
            self._set(status="error", error="Keine Verbindung zu GitHub", checked_at=time.time())

    # ---------- Installieren
    def install_async(self, on_ready_to_quit):
        if self.status != "available":
            return
        threading.Thread(target=self._install, args=(on_ready_to_quit,), daemon=True).start()

    def _install(self, on_ready_to_quit):
        a = self._asset
        if not self._sha:
            self._set(status="error", error="Update ohne Prüfsumme – aus Sicherheitsgründen abgebrochen")
            return
        self._set(status="downloading", progress=0.0, error="")
        path = os.path.join(tempfile.gettempdir(), a["name"])
        try:
            h = hashlib.sha256()
            with _get(a["browser_download_url"], "application/octet-stream", timeout=60) as r, \
                    open(path, "wb") as f:
                total = int(r.headers.get("Content-Length") or a.get("size") or 0)
                done = 0
                while True:
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    h.update(chunk)
                    done += len(chunk)
                    if total:
                        self._set(progress=done / total)
            if h.hexdigest().lower() != self._sha:
                os.remove(path)
                self._set(status="error", error="Download beschädigt (Prüfsumme stimmt nicht) – bitte nochmals versuchen")
                return
        except Exception as e:
            print("[Update] Download fehlgeschlagen:", e)
            self._set(status="error", error="Download fehlgeschlagen")
            return

        self._set(status="installing", progress=1.0)
        print("[Update] Starte Installer", path)
        try:
            flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
            subprocess.Popen([path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                             creationflags=flags, close_fds=True)
        except Exception as e:
            print("[Update] Installer-Start fehlgeschlagen:", e)
            self._set(status="error", error="Installer konnte nicht gestartet werden")
            return
        time.sleep(0.5)
        on_ready_to_quit()   # Lumen beenden, damit der Installer die Dateien ersetzen kann


def load_build_info():
    """Die GitHub-Build-Pipeline legt build_info.json mit dem Repository-Namen bei."""
    try:
        with open(os.path.join(paths.RES_DIR, "build_info.json"), "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return {}
