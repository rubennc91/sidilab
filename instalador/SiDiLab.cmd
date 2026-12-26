@echo off
rem SiDiLab instalado con el instalador de Windows (distribución WSL «SiDiLab»).
chcp 65001 >nul
title SiDiLab URJC
set "D=SiDiLab"
set "P=8000"
set "U=http://localhost:%P%"
rem Las comprobaciones van a 127.0.0.1: tras cerrar SiDiLab, WSL puede dejar ::1 colgado un rato.
set "L=http://127.0.0.1:%P%"

wsl.exe -d %D% -e true >nul 2>&1
if errorlevel 1 goto falta

rem ¿Ya está abierto? Entonces solo se abre el navegador.
curl.exe -fs -o nul --max-time 2 %L%/api/version
if not errorlevel 1 (
  start "" %U%
  exit /b
)
rem Solo está ocupado si otro programa contesta de verdad (curl devuelve 0); sin respuesta, está libre.
curl.exe -s -o nul --max-time 2 %L%/
if errorlevel 1 goto libre
echo.
echo  Otro programa está usando el puerto %P%. Ciérralo y vuelve a abrir SiDiLab URJC.
echo  (Si tienes abierta la versión de Docker de SiDiLab, ciérrala primero.)
echo.
pause
exit /b 1

:libre
echo.
echo  SiDiLab URJC se está abriendo en el navegador (%U%).
echo  Deja esta ventana abierta mientras lo uses. Para salir, ciérrala.
echo  Tus proyectos se guardan en el navegador: usa también «Guardar proyecto».
echo.
set "ABRE=1"
:inicio
if "%ABRE%"=="1" start "" /min powershell.exe -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 120;$i++){try{Invoke-WebRequest -UseBasicParsing '%L%/api/version' -TimeoutSec 2 | Out-Null; Start-Process '%U%'; break}catch{Start-Sleep 1}}"
set "ABRE=0"
wsl.exe -d %D% -u lab --cd /app -e env RENODE=/opt/renode EMBEDDEDSW=/opt/embeddedsw SIDILAB_CACHE=/cache PYTHONDONTWRITEBYTECODE=1 python3 servidor.py --puerto %P%
if errorlevel 3 if not errorlevel 4 goto actualiza
echo.
echo  SiDiLab URJC se ha detenido.
wsl.exe --terminate %D% >nul 2>&1
pause
exit /b

:actualiza
echo.
echo  Instalando la actualización...
wsl.exe -d %D% -u root -e python3 /app/windows/actualiza.py --aplica
goto inicio

:falta
echo.
echo  SiDiLab URJC no está bien instalado. Vuelve a ejecutar el instalador.
echo.
pause
exit /b 1
