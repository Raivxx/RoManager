; Setup-Installer fuer Roblox Account Manager (Inno Setup 6).
; Version wird beim Bauen mit /DMyAppVersion=... uebergeben (siehe .github/workflows/build.yml).
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif
#define MyAppName "Roblox Account Manager"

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

[UninstallDelete]
; Accounts, Cookies und Einstellungen liegen in %APPDATA%\RobloxAccountManager und bleiben beim Deinstallieren erhalten.
