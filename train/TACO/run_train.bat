@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo [1/4] Checking Python...
where python >nul 2>nul
if errorlevel 1 (
  echo ERROR: Python was not found in PATH.
  echo Install Python 3.10+ and check "Add Python to PATH", then run again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [2/4] Creating virtual environment...
  python -m venv .venv
  if errorlevel 1 (
    echo ERROR: Failed to create virtual environment.
    pause
    exit /b 1
  )
) else (
  echo [2/4] Virtual environment already exists.
)

echo [3/4] Installing dependencies...
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 (
  echo ERROR: Failed to upgrade pip.
  pause
  exit /b 1
)

pip install -r requirements.txt
if errorlevel 1 (
  echo ERROR: Failed to install dependencies.
  pause
  exit /b 1
)

echo [4/4] Starting training...
python train_model.py
if errorlevel 1 (
  echo ERROR: Training failed.
  pause
  exit /b 1
)

echo.
echo Training completed successfully.
echo Model file: model\best.pt
pause
exit /b 0
