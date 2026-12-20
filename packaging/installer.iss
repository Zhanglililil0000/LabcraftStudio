; Inno Setup 6 installer script for LabcraftStudio
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#define AppName "LabcraftStudio"
#define AppDisplayName "Labcraft Studio"
#define AppExeName "LabcraftStudio.exe"
#define AppPublisher "Westlake CraftStudio"
#define RepoRoot ".."

[Setup]
AppId={{8D6B5E2A-9F14-4C3B-B8E1-6A4C2F9D1021}
AppName={#AppDisplayName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppDisplayName}
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#RepoRoot}\release
OutputBaseFilename={#AppName}-Setup-{#AppVersion}
SetupIconFile={#RepoRoot}\build\{#AppName}.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "{#RepoRoot}\dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppDisplayName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppDisplayName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Classes\.labcraft"; ValueType: string; ValueName: ""; ValueData: "LabcraftStudio.Project"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\LabcraftStudio.Project"; ValueType: string; ValueName: ""; ValueData: "Labcraft Studio Project"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\LabcraftStudio.Project\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExeName},0"
Root: HKCU; Subkey: "Software\Classes\LabcraftStudio.Project\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppDisplayName}"; Flags: nowait postinstall skipifsilent
