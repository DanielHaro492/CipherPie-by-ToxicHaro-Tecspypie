@echo off
echo Building DaRkSiDeNeT.exe ...
py -m pip install --upgrade pyinstaller || python -m pip install --upgrade pyinstaller
py -m PyInstaller --onefile --noconsole --name DaRkSiDeNeT --icon DaRkSiDeNeT.ico launcher.py || python -m PyInstaller --onefile --noconsole --name DaRkSiDeNeT --icon DaRkSiDeNeT.ico launcher.py
echo.
echo Done. Your app is in the dist folder: dist\DaRkSiDeNeT.exe
pause
