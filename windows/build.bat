@echo off
echo Building CipherPie.exe ...
py -m pip install --upgrade pyinstaller || python -m pip install --upgrade pyinstaller
py -m PyInstaller --onefile --noconsole --name CipherPie --icon CipherPie.ico launcher.py || python -m PyInstaller --onefile --noconsole --name CipherPie --icon CipherPie.ico launcher.py
echo.
echo Done. Your app is in the dist folder: dist\CipherPie.exe
pause
