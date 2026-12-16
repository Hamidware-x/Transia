; Inno Setup script: builds Transia-<version>-Windows-Setup.exe from dist\Transia (made by PyInstaller).
; Called by the GitHub Actions workflow:  iscc /DAppVersion=0.6.0 packaging\windows\transia.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6C1F5E0A-3B7D-4E58-9A21-7D4C0B8E2F91}
AppName=Transia
AppVersion={#AppVersion}
AppPublisher=Transia
AppPublisherURL=https://github.com/Hamidware-x/Transia
DefaultDirName={autopf}\Transia
DefaultGroupName=Transia
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\installer
OutputBaseFilename=Transia-{#AppVersion}-Windows-Setup
SetupIconFile=..\..\transia\assets\transia.ico
UninstallDisplayIcon={app}\Transia.exe
LicenseFile=..\..\LICENSE
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\..\dist\Transia\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Transia"; Filename: "{app}\Transia.exe"
Name: "{autodesktop}\Transia"; Filename: "{app}\Transia.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Transia.exe"; Description: "Start Transia"; Flags: nowait postinstall skipifsilent
