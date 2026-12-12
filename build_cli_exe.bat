@echo off
REM OPTIONAL: builds the command-line editor as dist\smalland_edit\smalland_edit.exe
python -m pip install --upgrade pyinstaller
if errorlevel 1 goto fail
python -m PyInstaller --noconfirm --clean --onedir --console --noupx --name smalland_edit smalland_edit.py
if errorlevel 1 goto fail
echo.
echo Done. Program folder: dist\smalland_edit
pause
exit /b 0
:fail
echo Something went wrong. Check that Python is installed and on your PATH.
pause
exit /b 1
