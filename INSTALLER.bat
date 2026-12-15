@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  python -m venv .venv
  if errorlevel 1 goto erreur
)
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto erreur
echo Installation terminee. Edge est utilise par defaut.
pause
exit /b 0
:erreur
echo Installation impossible. Verifiez python --version et votre connexion.
pause
exit /b 1
