@echo off
rem Double-click to set up (first time only) and start Surplus Match NYC.
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv || python -m venv .venv
  if errorlevel 1 (
    echo Python 3.11 or newer is needed. Get it from python.org, then try again.
    pause
    exit /b 1
  )
)
.venv\Scripts\python -m pip install -q -r requirements.txt
if errorlevel 1 (
  echo Setup could not finish. Check your internet connection and try again.
  pause
  exit /b 1
)
if not exist .env copy .env.example .env >nul
.venv\Scripts\python -m streamlit run app.py
pause
