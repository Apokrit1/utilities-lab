@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto ready
where py >nul 2>nul
if errorlevel 1 goto python
py -3 -m venv .venv
if errorlevel 1 goto failed
goto ready
:python
where python >nul 2>nul
if errorlevel 1 goto missing
python -m venv .venv
if errorlevel 1 goto failed
:ready
".venv\Scripts\python.exe" -c "import edge_tts; from importlib.metadata import version; assert version('edge-tts') == '7.4.2'; import tkinter" >nul 2>nul
if not errorlevel 1 goto run
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
:run
".venv\Scripts\python.exe" batch_tts.py
if errorlevel 1 goto failed
exit /b 0
:missing
echo Python 3 is required. Install Python from https://www.python.org/downloads/windows/ and run again.
pause
exit /b 1
:failed
echo Setup or startup failed. Review the error above. No API key is required; internet access is required.
pause
exit /b 1
