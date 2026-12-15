@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
 echo Lancez INSTALLER.bat avant de continuer.
 pause
 exit /b 1
)
echo ============================================================
echo  MESRS - Reinscription AUTOMATIQUE (envois reels)
echo  Ctrl+C pendant le compte a rebours pour annuler.
echo ============================================================
".venv\Scripts\python.exe" main.py auto %*
pause
