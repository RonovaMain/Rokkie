#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{B7D1F6A2-5E4C-4B0A-9C0E-7F3A1D2C9E11}
AppName=Rokkie
AppVersion={#AppVersion}
AppPublisher=RonovaDev
DefaultDirName={autopf}\Rokkie
DefaultGroupName=Rokkie
DisableProgramGroupPage=yes
OutputDir=..\installer_out
OutputBaseFilename=Rokkie-Setup-{#AppVersion}
SetupIconFile=..\assets\rokkie.ico
UninstallDisplayIcon={app}\Rokkie.exe
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\Rokkie\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Rokkie"; Filename: "{app}\Rokkie.exe"
Name: "{autodesktop}\Rokkie"; Filename: "{app}\Rokkie.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Rokkie.exe"; Description: "{cm:LaunchProgram,Rokkie}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "schtasks.exe"; Parameters: "/Delete /TN ""Rokkie\AutoClean"" /F"; Flags: runhidden; RunOnceId: "DelRokkieTask"
