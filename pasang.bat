@echo off
rem Pemasangan sekali saja (Windows). Butuh internet.
setlocal
cd /d "%~dp0"
set "VENV=%LOCALAPPDATA%\persuratan\venv"
set "TD=%LOCALAPPDATA%\persuratan\tessdata"

set "PY="
py -3 -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && set "PY=python"
if not defined PY goto tanpa_python

echo [1/3] Menyiapkan Python...
if not exist "%VENV%\Scripts\python.exe" %PY% -m venv "%VENV%"
if errorlevel 1 goto gagal
"%VENV%\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto gagal

echo [2/3] Tesseract OCR (hanya untuk menu Pembetulan)...
if exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" goto bahasa
winget install -e --id UB-Mannheim.TesseractOCR --accept-source-agreements --accept-package-agreements
if not exist "%ProgramFiles%\Tesseract-OCR\tesseract.exe" goto tanpa_tesseract

:bahasa
if not exist "%TD%" mkdir "%TD%"
copy /y "%ProgramFiles%\Tesseract-OCR\tessdata\eng.traineddata" "%TD%" >nul
if not exist "%TD%\ind.traineddata" curl -fL -o "%TD%\ind.traineddata" https://github.com/tesseract-ocr/tessdata_fast/raw/main/ind.traineddata
if errorlevel 1 echo PERINGATAN: data bahasa Indonesia gagal diunduh. Jalankan pasang.bat lagi nanti.
goto selesai

:tanpa_tesseract
echo PERINGATAN: Tesseract belum terpasang. Menu Monum tetap bisa dipakai, Pembetulan belum.

:selesai
echo [3/3] Selesai. Dobel klik jalankan.bat
if defined PERSURATAN_BUKA start "" explorer "%CD%"
pause
exit /b 0

:tanpa_python
echo Python belum ada. Mencoba memasang...
winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
echo.
echo Setelah Python terpasang, tutup jendela ini lalu dobel klik pasang.bat sekali lagi.
echo Kalau gagal, pasang Python dari python.org dan centang "Add python.exe to PATH".
if defined PERSURATAN_BUKA start "" explorer "%CD%"
pause
exit /b 1

:gagal
echo.
echo Pemasangan gagal. Foto pesan di atas lalu kirimkan.
pause
exit /b 1
