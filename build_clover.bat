@echo off
REM Builds Clover as a folder (dist\Clover\Clover.exe) plus Clover.zip.
REM Folder build + no UPX = far fewer antivirus false positives than a
REM single-file exe.
REM Needs Python 3 from python.org (tick "Add Python to PATH" and keep the
REM "tcl/tk and IDLE" option on). Keep all files of this folder together.

python -m pip install --upgrade pyinstaller
if errorlevel 1 goto fail

set ICON=
if exist smalland_icon.ico set ICON=--icon smalland_icon.ico
if not exist clover_icons.zip echo NOTE: clover_icons.zip is missing - the inventory will show letters instead of pictures.

python -m PyInstaller --noconfirm --clean --onedir --windowed --noupx %ICON% --add-data "clover_icons.zip;." --name Clover smalland_gui.py
if errorlevel 1 goto fail

if exist Clover.zip del Clover.zip
powershell -NoProfile -Command "Compress-Archive -Path 'dist\Clover' -DestinationPath 'Clover.zip' -Force"
if errorlevel 1 goto fail

echo.
echo Done.
echo   Program folder: dist\Clover   (run dist\Clover\Clover.exe)
echo   Upload this:    Clover.zip  (next to the dist folder, not inside it)
echo.
echo SHA-256 of Clover.exe and Clover.zip (put it on your download page):
certutil -hashfile dist\Clover\Clover.exe SHA256
certutil -hashfile Clover.zip SHA256
pause
exit /b 0

:fail
echo.
echo Something went wrong. Check that Python is installed and on your PATH.
pause
exit /b 1
