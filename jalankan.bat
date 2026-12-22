@echo off
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\persuratan\venv\Scripts\python.exe"
if not exist "%PY%" goto belum
if exist "%LOCALAPPDATA%\persuratan\tessdata\ind.traineddata" set "TESSDATA_PREFIX=%LOCALAPPDATA%\persuratan\tessdata"
"%PY%" -B alat\mulai.py
if errorlevel 1 pause
exit /b
:belum
echo Belum dipasang. Dobel klik pasang.bat dulu.
pause
