; Inno Setup script for a per-user Glossolalia install.
#define MyAppName "Glossolalia"
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\windows\Glossolalia"
#endif

[Setup]
AppId={{6D2A9F10-3C21-4A72-9E31-000000000001}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={localappdata}\Programs\Glossolalia
DefaultGroupName=Glossolalia
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=Glossolalia-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\Glossolalia.exe
SetupIconFile=glossolalia.ico

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Glossolalia"; Filename: "{app}\Glossolalia.exe"
Name: "{autodesktop}\Glossolalia"; Filename: "{app}\Glossolalia.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Run]
Filename: "{app}\Glossolalia.exe"; Description: "Launch Glossolalia"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; User data under %APPDATA%\Glossolalia is intentionally preserved.
Type: filesandordirs; Name: "{app}"
