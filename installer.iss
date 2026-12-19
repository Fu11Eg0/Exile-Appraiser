; Установщик PoE 2 Ritual Pricer (Inno Setup 6). Собирается автоматически на GitHub (см. .github/workflows).
#define MyAppName "PoE2 Ritual Pricer"
#define MyAppExe "PoE2RitualPricer.exe"
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

[Setup]
AppId={{6C0B8E52-4E1F-4F4C-9C3A-2A1E5B7D9F31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Fu11Eg0
DefaultDirName={autopf}\PoE2RitualPricer
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=PoE2RitualPricer-Setup-{#MyAppVersion}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\PoE2RitualPricer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[InstallDelete]
; поверх старой версии: убираем её библиотеки целиком, чтобы не оставалось лишних файлов (настройки лежат в AppData и не трогаются)
Type: filesandordirs; Name: "{app}\_internal"

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
; автообновление ставит установщик тихо (/VERYSILENT) — после этого программа запускается сама
Filename: "{app}\{#MyAppExe}"; Flags: nowait runasoriginaluser; Check: WizardSilent
