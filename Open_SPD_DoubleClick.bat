@echo off
cd /d "C:\Users\Mostain\SmartPatternDesignStudio"
if exist "venv\Scripts\activate.bat" call "venv\Scripts\activate.bat"
start "" pythonw.exe "C:\Users\Mostain\SmartPatternDesignStudio\main.py" "%~1"
