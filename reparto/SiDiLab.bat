@echo off
rem SiDiLab para alumnos con Docker Desktop. Solo hace falta este fichero.
chcp 65001 >nul
title SiDiLab URJC
set "IMAGEN=ghcr.io/rubennc91/sidilab:latest"
set "PUERTO=8000"

where docker >nul 2>&1
if errorlevel 1 goto sindocker

docker info >nul 2>&1
if not errorlevel 1 goto listo
echo Arrancando Docker Desktop...
if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
if exist "%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe" start "" "%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe"
for /l %%i in (1,1,60) do (
  timeout /t 3 /nobreak >nul
  docker info >nul 2>&1 && goto listo
)
echo.
echo  Docker Desktop no arranca. Abrelo a mano, espera a que diga "Engine running" y vuelve a lanzar SiDiLab.
pause
exit /b 1

:listo
echo Buscando actualizaciones de SiDiLab (la primera vez tarda unos minutos)...
docker pull %IMAGEN%
if errorlevel 1 echo  No se ha podido actualizar; se usa la version ya descargada.
docker rm -f sidilab >nul 2>&1
:puerto
rem Si algo responde en el puerto (otra copia, WSL...), se prueba el siguiente. curl devuelve 7 si no hay nadie.
curl -s -o nul --max-time 2 http://127.0.0.1:%PUERTO%/
if errorlevel 7 if not errorlevel 8 goto libre
set /a PUERTO+=1
if %PUERTO% lss 8020 goto puerto
:libre
docker run -d --rm --name sidilab -p 127.0.0.1:%PUERTO%:8000 %IMAGEN% >nul
if errorlevel 1 goto fallo

for /l %%i in (1,1,30) do (
  curl -fs http://localhost:%PUERTO%/api/catalogo >nul 2>&1 && goto abre
  timeout /t 1 /nobreak >nul
)
:abre
start "" http://localhost:%PUERTO%
echo.
echo  SiDiLab esta abierto en http://localhost:%PUERTO%
echo  Guarda tu trabajo con "Guardar proyecto" antes de cerrar.
echo.
echo  Pulsa una tecla en esta ventana para cerrar SiDiLab.
pause >nul
docker stop sidilab >nul 2>&1
exit /b 0

:fallo
echo.
echo  No se ha podido arrancar SiDiLab. Si el puerto %PUERTO% esta ocupado, cierra otra copia de SiDiLab.
pause
exit /b 1

:sindocker
echo.
echo  Falta Docker Desktop (solo se instala una vez):
echo    1. Descargalo de https://www.docker.com/products/docker-desktop/
echo    2. Instalalo con las opciones por defecto y reinicia si lo pide.
echo    3. Abrelo una vez y acepta las condiciones.
echo    4. Vuelve a hacer doble clic en SiDiLab.bat
echo.
start "" https://www.docker.com/products/docker-desktop/
pause
exit /b 1
