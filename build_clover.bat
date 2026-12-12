@echo off
REM Builds Clover as a folder (dist\Clover\Clover.exe) plus dist\Clover.zip.
REM Folder build + no UPX = far fewer antivirus false positives than a
REM single-file exe.
REM Needs Python 3 from python.org (tick "Add Python to PATH" and keep the
REM "tcl/tk and IDLE" option on). Keep all files of this folder together.

python -m pip install --upgrade pyinstaller
if errorlevel 1 goto fail

set ICON=
if exist smalland_icon.ico set ICON=--icon smalland_icon.ico

python -m PyInstaller --noconfirm --clean --onedir --windowed --noupx %ICON% --name Clover smalland_gui.py
if errorlevel 1 goto fail

if exist dist\Clover.zip del dist\Clover.zip
powershell -NoProfile -Command "Compress-Archive -Path 'dist\Clover' -DestinationPath 'dist\Clover.zip' -Force"
if errorlevel 1 goto fail

echo.
echo Done.
echo   Program folder: dist\Clover   (run dist\Clover\Clover.exe)
echo   Upload this:    dist\Clover.zip
echo.
echo SHA-256 of Clover.exe and Clover.zip (put it on your download page):
certutil -hashfile dist\Clover\Clover.exe SHA256
certutil -hashfile dist\Clover.zip SHA256
pause
exit /b 0

:fail
echo.
echo Something went wrong. Check that Python is installed and on your PATH.
pause
exit /b 1
