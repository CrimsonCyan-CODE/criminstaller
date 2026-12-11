@echo off
setlocal
cd /d "%~dp0"
echo.
echo ===== Crim+ installer build =====
echo.

where python >nul 2>&1
if errorlevel 1 goto :nopython

echo [1/5] Installing build tools (PyInstaller, pygame-ce, pydub)...
python -m pip install --upgrade pyinstaller pygame-ce pydub
if errorlevel 1 goto :fail
rem pydub needs audioop, which Python removed in 3.13
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 13) else 1)"
if not errorlevel 1 python -m pip install audioop-lts

echo [2/5] Packing the VS Code extension...
if exist build rmdir /s /q build
mkdir build
python make_vsix.py
if errorlevel 1 goto :fail

echo [3/5] Building crim.exe (this takes a few minutes)...
python -m PyInstaller --noconfirm --clean --onedir --console --name crim ^
  --distpath "%~dp0build\dist" --workpath "%~dp0build\work" --specpath "%~dp0build" ^
  --paths "%~dp0src" --paths "%~dp0extension" ^
  --hidden-import rose --hidden-import check --hidden-import cobra_stdlib --hidden-import pygame --hidden-import pydub ^
  --icon "%~dp0extension\tools\crim-logo.ico" ^
  "%~dp0src\crim_main.py"
if errorlevel 1 goto :fail

echo [4/5] Quick test of crim.exe...
"%~dp0build\dist\crim\crim.exe" --version
if errorlevel 1 goto :fail
"%~dp0build\dist\crim\crim.exe" rose list
if errorlevel 1 goto :fail

echo [5/5] Making the installer...
set "ISCC="
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
if exist "%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe" set "ISCC=%ProgramFiles(x86)%\Inno Setup 7\ISCC.exe"
if exist "%ProgramFiles%\Inno Setup 7\ISCC.exe" set "ISCC=%ProgramFiles%\Inno Setup 7\ISCC.exe"
if exist "%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe" set "ISCC=%LOCALAPPDATA%\Programs\Inno Setup 7\ISCC.exe"
if not defined ISCC goto :noinno
"%ISCC%" "%~dp0installer\CrimPlus.iss"
if errorlevel 1 goto :fail

echo.
echo Done! Your installer is in the dist folder.
goto :end

:nopython
echo Python wasn't found. Install it from python.org (tick "Add Python to PATH") and run this again.
goto :end

:noinno
echo.
echo crim.exe and the extension are built, but Inno Setup wasn't found.
echo Install it from https://jrsoftware.org/isdl.php  and run this again.
goto :end

:fail
echo.
echo Something went wrong (see the messages above).

:end
endlocal
if not defined CI pause
