# Lumen 2.5

*(früher „PulseWall“ – Einstellungen und Autostart werden automatisch übernommen)*

Ein Live-Wallpaper für Windows, das auf die Musik reagiert, die gerade auf deinem PC läuft:
Spotify, YouTube, Games, egal was. Mit Songtext, Albumcover, eigenem App-Fenster und 10 Szenen.

## Installation
Lade **`Lumen-Setup-x.y.z.exe`** von der Releases-Seite des GitHub-Repositorys herunter und starte ihn.
Lumen landet im Startmenü (und auf Wunsch auf dem Desktop), lässt sich unter *Einstellungen → Apps*
deinstallieren und **aktualisiert sich ab dann selbst**.

> Windows zeigt beim ersten Mal evtl. „Der Computer wurde durch Windows geschützt“, weil der Installer
> nicht signiert ist: **Weitere Informationen → Trotzdem ausführen**. Bei den automatischen Updates
> kommt diese Meldung nicht.

Zum Ausprobieren ohne Installation (mit Python 3.12): `Start Lumen.bat`.

## Veröffentlichen & automatische Updates (für dich als Entwickler)
Lumen holt Updates aus den **Releases** deines GitHub-Repositorys. Gebaut wird der Installer
automatisch auf einem Windows-Server von GitHub, du brauchst dafür nichts zu installieren ausser GitHub Desktop.

### Einmalig einrichten
1. Account auf **github.com** erstellen.
2. **GitHub Desktop** installieren (https://desktop.github.com) und anmelden.
3. *File → Add local repository…* → diesen `Lumen`-Ordner wählen → auf **„create a repository“** klicken
   → *Create repository*.
4. **Publish repository** → Name `lumen` → den Haken **„Keep this code private“ entfernen**
   (Lumen kann Updates nur aus öffentlichen Repositorys abrufen) → *Publish*.
5. Auf github.com dein Repository öffnen → Reiter **Actions** (falls gefragt: Workflows aktivieren)
   → **Release** → **Run workflow** → *Run workflow*.
6. Nach ca. 5–10 Minuten liegt unter **Releases** der Installer `Lumen-Setup-2.1.0.exe`.
   Installier ihn einmal selbst (ersetzt die alte, selbstgebaute Version) und gib den Link
   zur Releases-Seite an Freunde weiter.

### Eine neue Version veröffentlichen
1. Code ändern.
2. In `paths.py` die **VERSION erhöhen**, z.B. `2.1.0` → `2.2.0`.
3. In `NEUES.md` kurz aufschreiben, was neu ist (das zeigt Lumen im Update-Hinweis an).
4. GitHub Desktop: unten links eine Beschreibung eintippen → **Commit to main** → **Push origin**.
5. github.com → **Actions → Release → Run workflow**.

Alle installierten Lumen sehen das Update beim nächsten Start bzw. spätestens nach 6 Stunden:
oben im App-Fenster erscheint „Lumen 2.2.0 ist da!“, ein Klick auf **Jetzt aktualisieren**
lädt den Installer, prüft die Prüfsumme (SHA-256), installiert und startet Lumen neu.
Einstellungen bleiben erhalten.

Hast du die Version vergessen zu erhöhen, bricht der Build mit einer Meldung ab, statt eine
bestehende Version zu überschreiben.

## Bedienung
- **App-Fenster:** Startmenü → Lumen, Doppelklick auf das Symbol unten rechts in der Taskleiste
  oder `Strg + Alt + W`. Dort: Szenen-Galerie mit Vorschau, Jetzt läuft (Cover, Songtext-Zeile,
  Spektrum), Songtext-Optionen, Farben, Leistung, Autostart, Tastenkürzel.
- **Tastenkürzel** (funktionieren überall):

  | Kürzel | Aktion |
  |---|---|
  | Strg + Alt + → / ← | Nächste / vorherige Szene |
  | Strg + Alt + ↑ | Nächste Farbe |
  | Strg + Alt + ↓ | Nächster Schrift-Stil |
  | Strg + Alt + L | Songtext an/aus |
  | Strg + Alt + P | Pause |
  | Strg + Alt + W | App-Fenster öffnen |

## Szenen
Frequenz-Ringe · Sterne · Flüssiger Blob · Voxel-Landschaft · **Synthwave** (Retro-Sonne, Spektrum-Berge,
Neon-Gitter) · **Ozean bei Nacht** (Wellen wachsen mit dem Bass) · **Galaxie** · **Feuerwerk**
(jeder Beat zündet eine Rakete) · **Songtext: Bühne** · **Songtext: 3D-Tunnel**

### Schrift-Stile für „Songtext: Bühne“
- **Kinetic:** Wörter fliegen einzeln herein, Glitch auf den Beats, Zerfall in Voxel-Würfel
- **Decode:** Buchstabensalat, der sich zum richtigen Text entschlüsselt
- **Neonröhre:** flackert an wie ein echtes Neonschild
- **Ein Wort, ganzer Bildschirm:** immer nur das aktuelle Wort, riesig, mit harten Schnitten
- **Hüpfende Buchstaben:** jeder Buchstabe springt mit seinem Frequenzband

## Songtext & Albumcover
Lumen erkennt den Song über die Windows-Mediensteuerung und lädt synchronisierte Texte aus
[LRCLIB](https://lrclib.net). Das Cover kommt direkt von Windows. Bei **Farben → Aus dem Albumcover**
passen sich alle Szenen farblich jedem Song an. Kommt der Text zu früh/spät: **Songtext → Timing**.

## Extras (ab 2.5)
- **Mini-Player** auf dem Desktop (verschiebbar, bleibt hinter anderen Fenstern)
- **Handy-Fernbedienung:** App-Fenster → Extras → einschalten → QR-Code scannen (Handy im selben WLAN).
  Das Handy kann nur Szenen, Farben, Songtext und Wiedergabe steuern; „Neuen Code erzeugen“ sperrt alte Handys aus.
- **Bildschirmschoner:** App-Fenster → Extras (nur in der installierten App)
- **Licht-Sync:** OpenRGB (mit eingeschaltetem SDK-Server), Razer Chroma (Synapse) oder Philips Hue (Bridge verbinden, Knopf drücken)
- **Szene passend zur Musik:** wählt nach Tempo und Energie
- **Eigenes Bild/GIF** als Szene, **Statistik**, **Wetter & Countdown**
- **Weitere Bildschirme:** eigene Szene neben „Über alle Bildschirme“

## Website
Die Website liegt im Ordner `docs/` und wird über GitHub Pages veröffentlicht
(Repository → Settings → Pages → Branch `main`, Ordner `/docs`).
Der Download-Knopf zeigt immer auf die neueste Version (`releases/latest/download/Lumen-Setup.exe`).

## Wenn etwas nicht klappt
- **Log:** App-Fenster → Allgemein → „Ordner mit Einstellungen & Log öffnen“ → `lumen.log`
  (liegt in `%APPDATA%\Lumen`).
- **Build auf GitHub schlägt fehl:** Actions → den roten Lauf anklicken → der rote Schritt zeigt die Meldung.
- **Windows Defender meckert über die .exe:** passiert manchmal bei Python-Programmen, die mit
  PyInstaller gebaut sind. Abhilfe auf Dauer: Code-Signatur-Zertifikat.
- **Tastenkürzel gehen nicht:** ein anderes Programm benutzt sie schon (steht im App-Fenster unter Allgemein).
- **Songtext fehlt:** Zeigt Windows beim Lautstärke-Ändern den Song im Medien-Popup an? Nur dann kann
  Lumen ihn erkennen.

## Eigene Szenen
Jede Szene ist ein GLSL-Shader in `shaders/`; in `common.glsl` stehen die verfügbaren Werte
(`uBass`, `uMid`, `uHigh`, `uBeat`, Spektrum `uSpec`, Albumcover `uCover` usw.).
Neue Szene: Datei anlegen, in `renderer.py` bei `SCENES` eintragen, Version erhöhen, veröffentlichen.
