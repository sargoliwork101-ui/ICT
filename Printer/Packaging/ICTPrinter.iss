; -------------------------------------------------------------------
; Project: ICT Printer
; Module: اسکریپت ساخت اینستالر ویندوزی (Inno Setup 6)
; Version: 1.54.2
; -------------------------------------------------------------------
#define MyAppName "ICT Printer"
#define MyAppVersion "1.66.100"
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
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "..\dist\ICTPrinter.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "WebView2RuntimeInstallerX64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent; Check: CanLaunchApp

[Code]
var RuntimeInstallSucceeded: Boolean;

function IsWebView2Installed: Boolean;
var Version: String;
begin
  Result :=
    (RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0')) or
    (RegQueryStringValue(HKCU, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', Version) and (Version <> '') and (Version <> '0.0.0.0'));
end;

function CanLaunchApp: Boolean;
begin
  Result := RuntimeInstallSucceeded or IsWebView2Installed;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var ResultCode: Integer;
begin
  if CurStep = ssPostInstall then begin
    if IsWebView2Installed then begin
      RuntimeInstallSucceeded := True;
      Exit;
    end;
    ResultCode := -1;
    RuntimeInstallSucceeded := Exec(ExpandConstant('{tmp}\WebView2RuntimeInstallerX64.exe'),
      '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    if RuntimeInstallSucceeded then RuntimeInstallSucceeded := (ResultCode = 0) or IsWebView2Installed;
    if not RuntimeInstallSucceeded then begin
      Log('WebView2 installer failed or reported nonzero exit code: ' + IntToStr(ResultCode));
      if not WizardSilent then
        MsgBox('WebView2 installation did not report success. The runtime may already be installed, or require administrator permission. Verify it before starting ICT Printer.', mbError, MB_OK);
    end;
  end;
end;
