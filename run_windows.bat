@echo off
cd /d "%~dp0"
if not exist .venv (
  echo First run: setting up...
  python -m venv .venv || (echo Python 3 not found & pause & exit /b 1)
  .venv\Scripts\pip install --quiet -r requirements.txt
)
.venv\Scripts\python app.py
