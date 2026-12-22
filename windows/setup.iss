[Setup]
AppId=AutoThuyetMinh
AppName=Auto Thuyết Minh
AppPublisher=thaianhtu1993
AppContact=thaianhtu1993@gmail.com
AppVersion=0.1.0
DefaultDirName={localappdata}\Programs\AutoThuyetMinh
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\build
OutputBaseFilename=AutoThuyetMinh-Setup
SetupIconFile=AutoThuyetMinh.ico
UninstallDisplayIcon={app}\AutoThuyetMinh.exe
Compression=lzma2/fast
WizardStyle=modern
DisableWelcomePage=no
WizardImageFile=Wizard.png
WizardSmallImageFile=WizardSmall.png
CloseApplications=yes

[Messages]
WelcomeLabel1=Welcome to [name]
WelcomeLabel2=Create Vietnamese narration for your movies automatically.%n%nThis app is free. If you paid for a copy, ask the seller for a refund. You can email me to report where you bought it.%n%nDeveloped by thaianhtu1993%nthaianhtu1993@gmail.com

[Files]
Source: "..\build\app\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autodesktop}\Auto Thuyết Minh"; Filename: "{app}\AutoThuyetMinh.exe"
Name: "{autoprograms}\Auto Thuyết Minh"; Filename: "{app}\AutoThuyetMinh.exe"

[Run]
Filename: "{app}\AutoThuyetMinh.exe"; Description: "Open Auto Thuyết Minh"; Flags: nowait postinstall skipifsilent
