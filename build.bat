@echo off
REM ============================================================
REM  Builds Phoebe-Setup.exe on a Windows 10/11 computer.
REM  Needs: Python 3.11 or 3.12 (tick "Add Python to PATH") and
REM         Inno Setup 6 (free, https://jrsoftware.org/isdl.php)
REM ============================================================
setlocal
cd /d "%~dp0"

echo [1/5] Creating a clean Python environment...
python -m venv .venv || goto :fail
call .venv\Scripts\activate.bat

echo [2/5] Installing Phoebe's parts (this takes a few minutes the first time)...
python -m pip install --upgrade pip || goto :fail
pip install -r requirements.txt pyinstaller || goto :fail

echo [3/5] Drawing the icon...
python tools\make_icon.py || goto :fail

echo [4/5] Building the Phoebe app...
pyinstaller --noconfirm --clean --windowed --name Phoebe ^
  --icon assets\phoebe.ico --add-data "assets;assets" ^
  --collect-all customtkinter --collect-all speech_recognition ^
  --collect-all edge_tts --collect-all pyttsx3 --collect-all pygame ^
  --hidden-import pyttsx3.drivers --hidden-import pyttsx3.drivers.sapi5 ^
  --hidden-import pystray._win32 ^
  main.py || goto :fail

echo [5/5] Making the installer...
set ISCC="%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist %ISCC% set ISCC="%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist %ISCC% (
  echo.
  echo Inno Setup 6 was not found. Install it from https://jrsoftware.org/isdl.php and run build.bat again.
  echo The app itself is ready in dist\Phoebe\Phoebe.exe
  goto :end
)
%ISCC% installer\phoebe.iss || goto :fail

echo.
echo ============================================================
echo  DONE!  Your installer is:  installer\Output\Phoebe-Setup.exe
echo ============================================================
goto :end

:fail
echo.
echo Something went wrong. Please read the message above, or see README.md - Troubleshooting.
:end
pause
