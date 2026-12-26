; 系统脉动 SysPulse 安装脚本（Inno Setup 6）
#define MyAppName "系统脉动"
#define MyAppNameEn "SysPulse"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "SysPulse"
#define MyAppExeName "SysPulse.exe"
#define MyAppId "{{655A820A-DDB9-48E5-B876-FD547E4DA3D8}"

[Setup]
AppId={#MyAppId}
AppName={#MyAppName} {#MyAppNameEn}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppNameEn} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppCopyright=MIT License · 永久免费 · 只读监控 · 无广告
VersionInfoVersion={#MyAppVersion}.0
VersionInfoDescription={#MyAppName} {#MyAppNameEn} 系统性能监控与瓶颈诊断工具 安装程序
VersionInfoProductName={#MyAppName} {#MyAppNameEn}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoCompany={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\SysPulse
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
DisableWelcomePage=no
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=SysPulse-Setup-{#MyAppVersion}
SetupIconFile=..\syspulse.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} {#MyAppNameEn}
LicenseFile=..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=no
AppMutex=SysPulse_SingleInstance_Mutex
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "chinese"; MessagesFile: "ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion isreadme
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName} {#MyAppNameEn}"; Filename: "{app}\{#MyAppExeName}"; Comment: "系统性能监控与瓶颈诊断"
Name: "{autodesktop}\{#MyAppName} {#MyAppNameEn}"; Filename: "{app}\{#MyAppExeName}"; Comment: "系统性能监控与瓶颈诊断"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppName} {#MyAppNameEn}}"; Flags: nowait postinstall skipifsilent
