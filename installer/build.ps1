# Baut Lumen.exe (PyInstaller) und daraus Lumen-Setup-<Version>.exe (Inno Setup).
# Läuft automatisch auf GitHub (siehe .github/workflows/release.yml), geht aber auch lokal:
#   powershell -ExecutionPolicy Bypass -File installer\build.ps1
param([string]$Version = "")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not $Version) { $Version = (python -c "import paths; print(paths.VERSION)").Trim() }
Write-Host "Baue Lumen $Version" -ForegroundColor Magenta

# Infos für den Updater (aus welchem GitHub-Repository Updates kommen)
$repo = $env:GITHUB_REPOSITORY
if (-not $repo) { $repo = "" }
$info = @{ repo = $repo; version = $Version } | ConvertTo-Json
[System.IO.File]::WriteAllText("$Root\build_info.json", $info, (New-Object System.Text.UTF8Encoding $false))

python -m PyInstaller --noconfirm --clean --windowed `
    --name Lumen `
    --icon "$Root\icon.ico" `
    --add-data "$Root\shaders;shaders" `
    --add-data "$Root\ui;ui" `
    --add-data "$Root\icon.png;." `
    --add-data "$Root\build_info.json;." `
    --collect-all winrt `
    --collect-all glcontext `
    --collect-all pyaudiowpatch `
    --hidden-import pystray._win32 `
    --hidden-import qrcode.image.pil `
    --collect-submodules openrgb `
    --hidden-import tkinter `
    --distpath "$Root\build\dist" `
    --workpath "$Root\build\work" `
    --specpath "$Root\build" `
    "$Root\lumen.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller ist fehlgeschlagen" }

$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 nicht gefunden (https://jrsoftware.org/isdl.php)" }

& $iscc "/DAppVersion=$Version" "$Root\installer\lumen.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup ist fehlgeschlagen" }
Write-Host "Fertig: build\installer\Lumen-Setup-$Version.exe" -ForegroundColor Green
