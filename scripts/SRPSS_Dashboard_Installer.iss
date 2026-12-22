; Inno Setup script for SRPSS - Dashboard (onedir build)
; Builds an installer that packages the entire onedir payload (Nuitka
; --standalone output) and offers optional shortcuts + run-after option.
;
; Usage:
;   1) Run scripts/build_nuitka_dashboard_onedir.ps1 to produce:
;        release\dashboard\SRPSS_Dashboard.exe
;        release\dashboard\*
;   2) Compile this ISS script in Inno Setup. Output installer will copy
;      every file under release\dashboard into {app}.
;

; Remove yesterday's installer before compiler-version/style validation.
; A failed compile must never leave stale Setup_*.exe looking current.
#expr DeleteFileNow(AddBackslash(SourcePath) + '..\release\installers\Setup_SRPSS_Dashboard_Win-x64.exe')
; Migrate only this product's former installer output; no compatibility alias is produced.
#expr DeleteFileNow(AddBackslash(SourcePath) + '..\release\installers\Setup_SRPSS_Dashboard.exe')

; Installer styling/background directives require Inno Setup 6.7.2+; 7.x remains supported.
#if Ver < EncodeVer(6, 7, 2)
#error SRPSS installers require Inno Setup 6.7.2 or newer (Inno Setup 7.x is supported).
#endif

[Setup]
AppId={{31A3E38F-0A6C-46CF-8934-9EB8A42F0463}
AppName=SRPSS - Dashboard
AppVersion=5.2.0
AppPublisher=Jayde Ver Elst
AppPublisherURL=https://github.com/Basjohn/ShittyRandomPhotoScreenSaver
AppSupportURL=https://github.com/Basjohn/ShittyRandomPhotoScreenSaver
AppUpdatesURL=https://github.com/Basjohn/ShittyRandomPhotoScreenSaver
; Keep the established install directory for upgrades.
DefaultDirName={localappdata}\SRPSS Dashboard
UsePreviousAppDir=yes
DefaultGroupName=SRPSS - Dashboard
UsePreviousGroup=no
PrivilegesRequired=admin
DisableDirPage=no
DisableProgramGroupPage=yes
OutputDir=..\release\installers
OutputBaseFilename=Setup_SRPSS_Dashboard_Win-x64
Compression=lzma
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64os
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll,*.scr
RestartApplications=no
SetupIconFile=..\SRPSS.ico
UninstallDisplayIcon={app}\SRPSS.ico
VersionInfoVersion=5.2.0
WizardStyle=modern dark includetitlebar hidebevels
WizardBackColor=#0d181e
WizardImageFile=
WizardSmallImageFile=..\ui\assets\installer\SRPSSWizard.png
WizardSmallImageBackColor=none
AllowUNCPath=False

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
; User-visible opt-outs. Normal upgrades refresh curated assets to admit new
; material/theme schemas and renamed presets; leaving a task unchecked keeps
; the existing shared ProgramData catalogue untouched (no delete AND no copy).
Name: "replacethemes"; Description: "Replace Installed Themes With Bundled Versions"; GroupDescription: "Curated assets:"
Name: "replacevispresets"; Description: "Replace Installed Visualizer Presets With Bundled Versions"; GroupDescription: "Curated assets:"
; 5.0.0 migration reset remains available manually, but defaults OFF.
Name: "resetsettings"; Description: "Revert Settings To Defaults"; GroupDescription: "Settings:"; Flags: unchecked
Name: "startmenu"; Description: "Create Start Menu Shortcuts"; GroupDescription: "Additional options:"
Name: "desktop"; Description: "Create Desktop Shortcuts"; GroupDescription: "Additional options:"
Name: "runafter"; Description: "Run After Install"; GroupDescription: "Post-install option:"; Flags: unchecked

[Files]
; Installed shortcut/ARP icon. Wizard branding uses the transparent PNG above.
Source: "..\SRPSS.ico"; DestDir: "{app}"; Flags: ignoreversion

; Copy everything inside the Nuitka onedir output into {app}. This wildcard
; already includes SRPSS_Dashboard.exe; do not duplicate the EXE below.
Source: "..\release\dashboard\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Excludes: "presets\visualizer_modes\*"
; Keep one packaged copy inside the Dashboard install so visualizer imports can
; still restore from bundled assets even though runtime loading now uses the
; shared ProgramData tree.
Source: "..\release\dashboard\presets\visualizer_modes\*"; DestDir: "{app}\presets\visualizer_modes"; Flags: recursesubdirs createallsubdirs ignoreversion
; Active curated preset tree shared with SCR/NORMAL builds.
Source: "..\release\dashboard\presets\visualizer_modes\*"; DestDir: "{commonappdata}\SRPSS\presets\visualizer_modes"; Flags: recursesubdirs createallsubdirs ignoreversion; Tasks: replacevispresets
; The shipped Appearance Themes, one ProgramData root for both products. Always replaced: the theme list is these.
Source: "..\release\dashboard\themes\*.srappearance"; DestDir: "{commonappdata}\SRPSS\themes"; Flags: ignoreversion
; Which older theme files were ever shipped, so that the user's own are told from old copies. Always replaced.
Source: "..\release\dashboard\themes\shipped-older-themes.txt"; DestDir: "{commonappdata}\SRPSS\themes"; Flags: ignoreversion
; The older theme pairs, read to carry a stored choice over (ui\appearance_conversion.py).
Source: "..\release\dashboard\themes\*"; DestDir: "{commonappdata}\SRPSS\themes"; Excludes: "*.srappearance"; Flags: recursesubdirs createallsubdirs ignoreversion; Tasks: replacethemes
Source: "..\release\dashboard\resources\tutuogg.ogg"; DestDir: "{commonappdata}\SRPSS\sounds"; Flags: ignoreversion
Source: "..\release\dashboard\resources\jedimodeyall.mp3"; DestDir: "{commonappdata}\SRPSS\sounds"; Flags: ignoreversion

[Dirs]
; Shared operator-authored data, never the executable/helper installation tree.
Name: "{commonappdata}\SRPSS\presets\visualizer_modes"; Permissions: users-modify

[Registry]
; Clear both keys when reset is selected, including values imported by previous versions.
Root: HKCU; Subkey: "Software\ShittyRandomPhotoScreenSaver\Dashboard"; Flags: deletekey; Tasks: resetsettings
Root: HKCU; Subkey: "Software\ShittyRandomPhotoScreenSaver\Screensaver_MC"; Flags: deletekey; Tasks: resetsettings

[Icons]
Name: "{group}\SRPSS - Dashboard"; Filename: "{app}\SRPSS_Dashboard.exe"; Tasks: startmenu
Name: "{userdesktop}\SRPSS - Dashboard"; Filename: "{app}\SRPSS_Dashboard.exe"; Tasks: desktop

[Run]
Filename: "{app}\SRPSS_Dashboard.exe"; Description: "Launch SRPSS - Dashboard"; Flags: nowait postinstall skipifsilent; Tasks: runafter

[UninstallDelete]
; Ensure the install directory is removed on uninstall (default behavior), but
; explicitly clean any residual dist folders if structure changes in future.
Type: filesandordirs; Name: "{app}"

[InstallDelete]
; Reset both Dashboard settings paths so migration cannot restore a reset snapshot.
; Each folder's one-file profile and its v3 owner files with the commit record (all five names).
Type: files; Name: "{userappdata}\SRPSS_Dashboard\settings_v2.json"; Tasks: resetsettings
Type: files; Name: "{userappdata}\SRPSS_Dashboard\settings_v3.json"; Tasks: resetsettings
Type: files; Name: "{userappdata}\SRPSS_Dashboard\settings_v3.visualizer.json"; Tasks: resetsettings
Type: files; Name: "{userappdata}\SRPSS_Dashboard\settings_v3.terrain.json"; Tasks: resetsettings
Type: files; Name: "{userappdata}\SRPSS_Dashboard\settings_v3.commit.json"; Tasks: resetsettings
Type: files; Name: "{userappdata}\SRPSS_MC\settings_v2.json"; Tasks: resetsettings
Type: files; Name: "{userappdata}\SRPSS_MC\settings_v3.json"; Tasks: resetsettings
Type: files; Name: "{userappdata}\SRPSS_MC\settings_v3.visualizer.json"; Tasks: resetsettings
Type: files; Name: "{userappdata}\SRPSS_MC\settings_v3.terrain.json"; Tasks: resetsettings
Type: files; Name: "{userappdata}\SRPSS_MC\settings_v3.commit.json"; Tasks: resetsettings

; Remove shortcuts that target the superseded executable.
Type: files; Name: "{userdesktop}\SRPSS - Media Center.lnk"
Type: files; Name: "{userprograms}\SRPSS - Media Center\SRPSS - Media Center.lnk"
Type: files; Name: "{commonprograms}\SRPSS - Media Center\SRPSS - Media Center.lnk"

; CurStepChanged clean-replaces the entire installer-owned {app} payload while
; preserving only Inno's unins* bookkeeping files. Keep shared mutable/catalogue
; trees below clean-replaced independently.
Type: filesandordirs; Name: "{commonappdata}\SRPSS\presets\visualizer_modes"; Tasks: replacevispresets
; Only the shipped documents are cleared. The rest of the folder can hold themes the user made, which the first
; launch protects and converts; emptying it here would lose them.
Type: files; Name: "{commonappdata}\SRPSS\themes\*.srappearance"
Type: files; Name: "{commonappdata}\SRPSS\sounds\tutuogg.ogg"
Type: files; Name: "{commonappdata}\SRPSS\sounds\jedimodeyall.mp3"

[Code]
function IsInstallerBookkeepingFile(const Name: String): Boolean;
var
  LowerName: String;
begin
  LowerName := Lowercase(Name);
  Result := Pos('unins', LowerName) = 1;
end;

procedure CleanInstallerOwnedAppPayload();
var
  AppDir: String;
  EntryPath: String;
  FindRec: TFindRec;
  DeleteOK: Boolean;
  Failed: Boolean;
begin
  AppDir := ExpandConstant('{app}');
  if not DirExists(AppDir) then
    Exit;

  Failed := False;
  Log('SRPSS: clean-replacing installer-owned application payload: ' + AppDir);
  if FindFirst(AddBackslash(AppDir) + '*', FindRec) then
  begin
    try
      repeat
        if (FindRec.Name <> '.') and (FindRec.Name <> '..') and
           (not IsInstallerBookkeepingFile(FindRec.Name)) then
        begin
          EntryPath := AddBackslash(AppDir) + FindRec.Name;
          if (FindRec.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
            DeleteOK := DelTree(EntryPath, True, True, True)
          else
            DeleteOK := DelTree(EntryPath, False, True, False);

          if not DeleteOK then
          begin
            Log('SRPSS: failed to remove stale installer-owned payload: ' + EntryPath);
            Failed := True;
          end;
        end;
      until not FindNext(FindRec);
    finally
      FindClose(FindRec);
    end;
  end;

  if Failed then
    RaiseException(
      'SRPSS could not clean-replace its application directory. ' +
      'Close any running SRPSS process and retry the installer.'
    );
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    CleanInstallerOwnedAppPayload();
end;
