; Installatore di AudioLab - VinylRecord per Windows (Inno Setup 6).
;
; Si compila nella compilazione automatica, dopo che la cartella dist\VinylRecord
; (base + cartella app) è pronta:
;   ISCC.exe /DVersione=0.3.4 installatore\VinylRecord.iss
;
; Installa nella cartella dell'utente (AppData\Local\Programs), senza chiedere i
; permessi di amministratore: così il pulsante Aggiorna del programma può
; sostituire la cartella app. Le bozze e le registrazioni (Documenti) non si
; toccano, né installando né disinstallando.

#ifndef Versione
  #define Versione "0.0"
#endif

[Setup]
AppId={{F688D0B8-7468-4FD1-AD99-6F781BF3EF93}
AppName=AudioLab VinylRecord
AppVersion={#Versione}
AppVerName=AudioLab VinylRecord {#Versione}
AppPublisher=AudioLab
AppPublisherURL=https://github.com/paolopapinutto-rgb/AudioLab-VinylRecord
AppSupportURL=https://github.com/paolopapinutto-rgb/AudioLab-VinylRecord/releases
SourceDir=..
DefaultDirName={localappdata}\Programs\AudioLab VinylRecord
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=.
OutputBaseFilename=VinylRecord_Setup
SetupIconFile=assets\icona\icona.ico
UninstallDisplayIcon={app}\VinylRecord.exe
UninstallDisplayName=AudioLab VinylRecord
LicenseFile=LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; una base nuova sostituisce del tutto quella vecchia (niente librerie avanzate)
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "dist\VinylRecord\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LEGGIMI.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "src\Guida_VinylRecord.pdf"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\AudioLab VinylRecord"; Filename: "{app}\VinylRecord.exe"
Name: "{autoprograms}\Guida di VinylRecord"; Filename: "{app}\Guida_VinylRecord.pdf"
Name: "{autodesktop}\AudioLab VinylRecord"; Filename: "{app}\VinylRecord.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\VinylRecord.exe"; Description: "{cm:LaunchProgram,AudioLab VinylRecord}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; cartelle create dal pulsante Aggiorna
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\app_precedente"
