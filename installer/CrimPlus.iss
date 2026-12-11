; Crim+ installer (Inno Setup 6.3 or newer: https://jrsoftware.org/isinfo.php)
; Don't open this on its own - run build_installer.bat, which builds crim.exe and the
; VS Code extension first and then compiles this script.

#define AppName "Crim+"
#define AppVersion "1.6.0"

[Setup]
AppId={{B7D1F3A2-5C84-4E19-9A6D-2F0C8E41D7B5}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=CrimsonCyan
DefaultDirName={localappdata}\Programs\CrimPlus
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ChangesEnvironment=yes
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
OutputDir=..\dist
OutputBaseFilename=CrimPlus-Setup-{#AppVersion}
SetupIconFile=..\extension\tools\crim-logo.ico
UninstallDisplayIcon={app}\crim.exe
InfoAfterFile=after-install.txt
; Red and black look: sidebar art (welcome / finish pages) and the small header logo.
; Several sizes are listed so it stays sharp on high-DPI screens (made by tools\make_wizard_art.py).
WizardImageFile=wizard-large-1.bmp,wizard-large-2.bmp,wizard-large-3.bmp
WizardSmallImageFile=wizard-small-1.bmp,wizard-small-2.bmp,wizard-small-3.bmp

[Tasks]
Name: "addpath"; Description: "Add Crim+ to PATH (so you can type crim and rose in any terminal)"; GroupDescription: "Command line:"
Name: "vscode"; Description: "Install the Crim+ extension into VS Code"; GroupDescription: "Editor:"; Check: VSCodeFound

[Files]
Source: "..\build\dist\crim\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "rose.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\registry.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\build\CrimPlus.vsix"; DestDir: "{app}\vscode"; Flags: ignoreversion
Source: "..\extension\examples\*"; DestDir: "{app}\examples"; Flags: ignoreversion recursesubdirs

[Registry]
; Lets the VS Code extension (and you) find the install folder
Root: HKCU; Subkey: "Environment"; ValueType: string; ValueName: "CRIM_HOME"; ValueData: "{app}"; Flags: uninsdeletevalue
; Adds the install folder to your PATH (only if it isn't there already)
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}"; Tasks: addpath; Check: NeedsAddPath(ExpandConstant('{app}'))

[Code]
var
  CodeCmds: array of String;
  ExtensionFailed: Boolean;

// ---------------------------------------------------------------- red and black look

// Colors are written $BBGGRR in Inno Setup (blue, green, red), not the usual RGB.
procedure InitializeWizard;
begin
  // black header band across the top of every page, with a red title and a light-gray subtitle
  WizardForm.MainPanel.Color := $0C0A0A;
  WizardForm.PageNameLabel.Font.Color := $2B11E0;
  WizardForm.PageDescriptionLabel.Font.Color := $D0D0D0;
end;

// ---------------------------------------------------------------- PATH

function NeedsAddPath(Param: String): Boolean;
var
  OrigPath: String;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath) then
  begin
    Result := True;
    Exit;
  end;
  Result := Pos(';' + Uppercase(Param) + ';', ';' + Uppercase(OrigPath) + ';') = 0;
end;

procedure RemoveFromPath(Dir: String);
var
  OrigPath: String;
  P: Integer;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath) then
    Exit;
  P := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(OrigPath) + ';');
  if P = 0 then
    Exit;
  if P = 1 then
    Delete(OrigPath, 1, Length(Dir) + 1)
  else
    Delete(OrigPath, P - 1, Length(Dir) + 1);
  RegWriteExpandStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;

// ---------------------------------------------------------------- VS Code

procedure AddIfExists(Path: String);
var
  N: Integer;
begin
  if (Path <> '') and FileExists(Path) then
  begin
    N := GetArrayLength(CodeCmds);
    SetArrayLength(CodeCmds, N + 1);
    CodeCmds[N] := Path;
  end;
end;

procedure FindCodeCommands;
begin
  SetArrayLength(CodeCmds, 0);
  AddIfExists(ExpandConstant('{localappdata}\Programs\Microsoft VS Code\bin\code.cmd'));
  AddIfExists(ExpandConstant('{commonpf64}\Microsoft VS Code\bin\code.cmd'));
  AddIfExists(ExpandConstant('{localappdata}\Programs\Microsoft VS Code Insiders\bin\code-insiders.cmd'));
  AddIfExists(ExpandConstant('{localappdata}\Programs\VSCodium\bin\codium.cmd'));
  if GetArrayLength(CodeCmds) = 0 then
    AddIfExists(FileSearch('code.cmd', GetEnv('PATH')));
end;

function VSCodeFound(): Boolean;
begin
  FindCodeCommands;
  Result := GetArrayLength(CodeCmds) > 0;
end;

procedure InstallExtension;
var
  I, ResultCode: Integer;
  Vsix, Params: String;
begin
  FindCodeCommands;
  Vsix := ExpandConstant('{app}\vscode\CrimPlus.vsix');
  for I := 0 to GetArrayLength(CodeCmds) - 1 do
  begin
    Params := '/C ""' + CodeCmds[I] + '" --install-extension "' + Vsix + '" --force"';
    if (not Exec(ExpandConstant('{cmd}'), Params, '', SW_HIDE, ewWaitUntilTerminated, ResultCode)) or (ResultCode <> 0) then
    begin
      Log('Extension install failed for ' + CodeCmds[I] + ' (code ' + IntToStr(ResultCode) + ')');
      ExtensionFailed := True;
    end;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('vscode') then
  begin
    InstallExtension;
    if ExtensionFailed then
      MsgBox('Crim+ was installed, but the VS Code extension could not be added automatically.' + #13#10 + #13#10 +
             'To add it yourself: in VS Code open the Extensions panel, click the ... menu, choose "Install from VSIX...", and pick:' + #13#10 +
             ExpandConstant('{app}\vscode\CrimPlus.vsix'), mbInformation, MB_OK);
  end;
end;
