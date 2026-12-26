; Instalador de SiDiLab para Windows: instala la imagen de los alumnos como distribución WSL «SiDiLab».
; No se compila a mano: lo hace construye.py, que prepara el .tar y pasa Version, Tar y la carpeta de salida (/O).

[Setup]
AppId={{8D3A61F2-7C45-4B19-A0E6-5F92C1D74B38}
AppName=SiDiLab URJC
AppVersion={#Version}
AppPublisher=Universidad Rey Juan Carlos
AppComments=Laboratorio virtual de la Zybo Z7-10
DefaultDirName={localappdata}\Programs\SiDiLab URJC
DefaultGroupName=SiDiLab URJC
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=SiDiLab-URJC-instalador
SetupIconFile=sidilab.ico
UninstallDisplayIcon={app}\sidilab.ico
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
WizardStyle=modern
; La distribución ocupa unos 1,5 GB y la copia temporal otro tanto.
ExtraDiskSpaceRequired=1700000000

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el escritorio"

[Files]
Source: "SiDiLab.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "sidilab.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Tar}"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Icons]
Name: "{group}\SiDiLab URJC"; Filename: "{app}\SiDiLab.cmd"; IconFilename: "{app}\sidilab.ico"; Comment: "Laboratorio virtual de diseño digital con FPGA"
Name: "{userdesktop}\SiDiLab URJC"; Filename: "{app}\SiDiLab.cmd"; IconFilename: "{app}\sidilab.ico"; Tasks: escritorio

[Run]
Filename: "{app}\SiDiLab.cmd"; Description: "Abrir SiDiLab URJC"; Flags: postinstall nowait shellexec skipifsilent

[UninstallRun]
Filename: "{sys}\wsl.exe"; Parameters: "--unregister SiDiLab"; Flags: runhidden; RunOnceId: "QuitaDistro"

[Code]
const
  DISTRO = 'SiDiLab';

function Wsl(const Param: String): Integer;
var
  R: Integer;
begin
  if not Exec(ExpandConstant('{sys}\wsl.exe'), Param, '', SW_HIDE, ewWaitUntilTerminated, R) then
    R := -1;
  Result := R;
end;

function InitializeSetup(): Boolean;
var
  R: Integer;
begin
  Result := True;
  // Sin WSL: se activa (pide administrador) y hay que reiniciar y volver a abrir el instalador.
  if Wsl('--status') <> 0 then
  begin
    if MsgBox('SiDiLab URJC necesita el Subsistema de Windows para Linux (WSL), que no está activado en este equipo.' + #13#10#13#10 +
              'Pulsa Sí para activarlo. Windows pedirá permiso de administrador. Después reinicia el equipo y vuelve a abrir este instalador.',
              mbConfirmation, MB_YESNO) = IDYES then
    begin
      if not ShellExec('runas', ExpandConstant('{sys}\wsl.exe'), '--install --no-distribution', '', SW_SHOW, ewWaitUntilTerminated, R) or (R <> 0) then
        MsgBox('No se ha podido activar WSL. Comprueba que la virtualización está activada en la BIOS y prueba otra vez.', mbError, MB_OK)
      else
        MsgBox('WSL activado. Reinicia el equipo y vuelve a abrir el instalador de SiDiLab URJC.', mbInformation, MB_OK);
    end;
    Result := False;
    exit;
  end;
  if Wsl('-d ' + DISTRO + ' -e true') = 0 then
  begin
    if MsgBox('SiDiLab URJC ya está instalado. ¿Quieres sustituirlo por esta versión?' + #13#10#13#10 +
              'Tus proyectos se guardan en el navegador y no se pierden.', mbConfirmation, MB_YESNO) = IDNO then
      Result := False;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  R: Integer;
begin
  if CurStep = ssPostInstall then
  begin
    WizardForm.StatusLabel.Caption := 'Preparando el laboratorio (puede tardar unos minutos)...';
    Wsl('--terminate ' + DISTRO);
    Wsl('--unregister ' + DISTRO);
    R := Wsl('--import ' + DISTRO + ' "' + ExpandConstant('{app}\distro') + '" "' + ExpandConstant('{tmp}\sidilab.tar') + '" --version 2');
    if R <> 0 then
      MsgBox('No se ha podido preparar el laboratorio en WSL (código ' + IntToStr(R) + ').' + #13#10 +
             'Comprueba que WSL 2 funciona (en PowerShell: wsl --status) y vuelve a ejecutar el instalador.', mbError, MB_OK);
  end;
end;
