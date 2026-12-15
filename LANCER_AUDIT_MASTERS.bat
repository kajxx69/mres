@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Lancez INSTALLER.bat avant de continuer.
 pause
 exit /b 1
)
".venv\Scripts\python.exe" main.py audit --feuille M1 --feuille M2 --niveau M1-M2 --colonne-cni Actenais_Elev
pause
