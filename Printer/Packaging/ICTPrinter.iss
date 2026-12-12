; -------------------------------------------------------------------
; Project: ICT Printer
; Module: اسکریپت ساخت اینستالر ویندوزی (Inno Setup 6)
; Version: 1.54.2
; -------------------------------------------------------------------
#define MyAppName "ICT Printer"
#define MyAppVersion "1.54.2"
#define MyAppExeName "ICTPrinter.exe"
#define MyAppPublisher "ICT Production"

[Setup]
AppId={{8D7A4E21-6C5B-4B9E-9F12-3A7C1E5D8B01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=ICTPrinter-Setup-{#MyAppVersion}
SetupIconFile=..\Assets\ICTPrinter.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "..\dist\ICTPrinter\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent
