@echo off
rem Abre la aplicacion solo para este equipo: otros equipos de la red no pueden entrar.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Falta el entorno .venv. Sigue "Instalar y abrir en Windows" del README.
  exit /b 1
)
".venv\Scripts\python.exe" -m streamlit run app.py --server.address localhost %*
