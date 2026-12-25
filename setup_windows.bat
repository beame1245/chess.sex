@echo off
setlocal
cd /d "%~dp0"

echo Creating virtual environment with Python 3.12...
py -3.12 -m venv .venv
if errorlevel 1 (
  echo Could not create the environment. Install Python 3.12 and enable the Python Launcher.
  pause
  exit /b 1
)

call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if errorlevel 1 goto failed
pip install -r requirements.txt
if errorlevel 1 goto failed

echo.
echo Setup complete. Starting Chess Companion...
python app.py
goto done

:failed
echo.
echo Setup failed. Check the error above and your internet connection.
pause
exit /b 1

:done
pause
