; Installer für Lumen (Inno Setup 6). Wird von installer/build.ps1 bzw. GitHub Actions gebaut.
; Installiert pro Benutzer (keine Admin-Rechte nötig) nach %LOCALAPPDATA%\Programs\Lumen.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{8F3C2A71-5B4E-4D2A-9C61-7E2B1A4D9F10}
AppName=Lumen
AppVersion={#AppVersion}
AppVerName=Lumen {#AppVersion}
AppPublisher=ghost-toast123
DefaultDirName={localappdata}\Programs\Lumen
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir=..\build\installer
OutputBaseFilename=Lumen-Setup-{#AppVersion}
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\Lumen.exe
UninstallDisplayName=Lumen
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; alte Programmdateien entfernen, damit nach Updates keine Reste bleiben
Type: filesandordirs; Name: "{app}\_internal"
Type: files; Name: "{app}\uninstall.ps1"
; Reste der früheren Version "PulseWall"
Type: filesandordirs; Name: "{localappdata}\Programs\PulseWall"
Type: files; Name: "{autoprograms}\PulseWall.lnk"
Type: files; Name: "{autodesktop}\PulseWall.lnk"

[Files]
Source: "..\build\dist\Lumen\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Bildschirmschoner: dieselbe Programmdatei unter dem Namen Lumen.scr
Source: "..\build\dist\Lumen\Lumen.exe"; DestDir: "{app}"; DestName: "Lumen.scr"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Lumen"; Filename: "{app}\Lumen.exe"; Comment: "Musikreaktives Live-Wallpaper"
Name: "{autodesktop}\Lumen"; Filename: "{app}\Lumen.exe"; Tasks: desktopicon

[Registry]
; alte App-Einträge (selbstgebaute Installationen) aufräumen
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\Lumen"; Flags: deletekey dontcreatekey
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Uninstall\PulseWall"; Flags: deletekey dontcreatekey
; Autostart-Eintrag beim Deinstallieren entfernen (angelegt wird er von Lumen selbst)
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Lumen"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\Lumen.exe"; Description: "{cm:LaunchProgram,Lumen}"; Flags: nowait postinstall

[UninstallRun]
Filename: "{app}\Lumen.exe"; Parameters: "--quit"; Flags: runhidden waituntilterminated; RunOnceId: "QuitLumen"
Filename: "{app}\Lumen.exe"; Parameters: "--cleanup"; Flags: runhidden waituntilterminated; RunOnceId: "CleanupLumen"
