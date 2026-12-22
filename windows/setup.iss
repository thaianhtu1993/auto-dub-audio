[Setup]
AppId=AutoThuyetMinh
AppName=Auto Thuyết Minh
AppVersion=0.1.0
DefaultDirName={localappdata}\Programs\AutoThuyetMinh
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\build
OutputBaseFilename=AutoThuyetMinh-Setup
UninstallDisplayIcon={app}\AutoThuyetMinh.exe
Compression=lzma2/fast
WizardStyle=modern
CloseApplications=yes

[Files]
Source: "..\build\app\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autodesktop}\Auto Thuyết Minh"; Filename: "{app}\AutoThuyetMinh.exe"
Name: "{autoprograms}\Auto Thuyết Minh"; Filename: "{app}\AutoThuyetMinh.exe"

[Run]
Filename: "{app}\AutoThuyetMinh.exe"; Description: "Open Auto Thuyết Minh"; Flags: nowait postinstall skipifsilent
