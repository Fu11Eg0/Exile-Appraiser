; Установщик Exile Appraiser (раньше PoE2 Ritual Pricer; Inno Setup 6). Собирается автоматически на GitHub (см. .github/workflows).
#define MyAppName "Exile Appraiser"
; AppId прежний — новая версия заменяет старую установку (раньше: PoE2RitualPricer.exe в папке PoE2RitualPricer)
#define MyAppExe "ExileAppraiser.exe"
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

[Setup]
AppId={{6C0B8E52-4E1F-4F4C-9C3A-2A1E5B7D9F31}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Fu11Eg0
DefaultDirName={autopf}\ExileAppraiser
UsePreviousAppDir=no
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=ExileAppraiser-Setup-{#MyAppVersion}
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
Source: "dist\ExileAppraiser\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[InstallDelete]
; поверх старой версии: убираем её библиотеки целиком, чтобы не оставалось лишних файлов (настройки лежат в AppData и не трогаются)
Type: filesandordirs; Name: "{app}\_internal"
; программа называлась «PoE2 Ritual Pricer» — убираем старые ярлыки, новые создаются с новым именем
Type: files; Name: "{autodesktop}\PoE2 Ritual Pricer.lnk"
Type: filesandordirs; Name: "{autoprograms}\PoE2 Ritual Pricer"
; и старую папку программы (настройки лежат в AppData, программа их перенесёт сама)
Type: filesandordirs; Name: "{autopf}\PoE2RitualPricer"

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent
; автообновление ставит установщик тихо (/VERYSILENT) — после этого программа запускается сама
Filename: "{app}\{#MyAppExe}"; Flags: nowait runasoriginaluser; Check: WizardSilent
