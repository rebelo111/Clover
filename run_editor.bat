@echo off
REM Runs the editor straight from the source (no exe needed).
REM Needs Python 3 from python.org with "tcl/tk and IDLE" enabled.
python smalland_gui.py
if errorlevel 1 pause
