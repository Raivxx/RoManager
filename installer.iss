; Setup-Installer fuer RoManager Manager (Inno Setup 6).
; Version wird beim Bauen mit /DMyAppVersion=... uebergeben (siehe .github/workflows/build.yml).
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppName "RoManager Manager"

[Setup]
AppId={{378B381C-8096-4336-9B21-37C629EABD06}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
DefaultDirName={autopf}\RobloxAccountManager
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no
OutputDir=dist
OutputBaseFilename=RobloxAccountManager
SetupIconFile=assets\app.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UninstallDisplayIcon={app}\RobloxAccountManager.exe
UninstallDisplayName={#MyAppName}

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Desktop-Verknüpfung erstellen"; GroupDescription: "Zusätzliche Symbole:"

[Files]
Source: "dist\app\RobloxAccountManager\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\RobloxAccountManager.exe"
Name: "{group}\{#MyAppName} deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\RobloxAccountManager.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\RobloxAccountManager.exe"; Description: "{#MyAppName} jetzt starten"; Flags: nowait postinstall skipifsilent

[Code]
// Der Manager startet beim Beenden einen kleinen Helfer (RobloxAccountManager.exe --gfx-restore), der die
// Roblox-Grafikwerte zurücksetzt, sobald Roblox zu ist. Er läuft aus dem Programmordner und sperrt die Dateien.
// Ihn kann Windows nicht „schließen“ (er hat kein Fenster), daher beendet ihn Setup vor dem Kopieren.
// Nur der Helfer wird beendet; ein offener Manager wird wie bisher über CloseApplications geschlossen.
procedure StopRestoreHelper();
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
    '-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | ' +
    'Where-Object { $_.Name -eq ''RobloxAccountManager.exe'' -and $_.CommandLine -like ''*--gfx-restore*'' } | ' +
    'ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"',
    '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(400);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopRestoreHelper();
  Result := '';
end;

function InitializeUninstall(): Boolean;
begin
  StopRestoreHelper();
  Result := True;
end;

[UninstallDelete]
; Accounts, Cookies und Einstellungen liegen in %APPDATA%\RobloxAccountManager und bleiben beim Deinstallieren erhalten.
