# Build DaRkSiDeNeT.exe (Windows)

This makes a single `DaRkSiDeNeT.exe` that opens DaRkSiDeNeT in its own app window.

## One-time: install Python
If you don't have it, get Python from https://python.org (tick **"Add Python to PATH"** during install).

## Build
1. Put `launcher.py`, `build.bat` and `DaRkSiDeNeT.ico` in the same folder.
2. Double-click **`build.bat`** (or run it in a terminal).
3. When it finishes, your app is at **`dist\DaRkSiDeNeT.exe`**.

That's it — double-click `DaRkSiDeNeT.exe` to launch DaRkSiDeNeT. You can pin it to the
taskbar or Start menu, and right-click → Send to → Desktop to make a shortcut.

## No-build alternative (easiest of all)
DaRkSiDeNeT is also a PWA, so you don't actually need an .exe:
1. Open **https://cipherpie.ample.run** in Edge or Chrome.
2. Click the **Install** icon in the address bar (or menu → *Apps → Install this site*).
3. It becomes a Start-menu app with its own window and icon — same result, no build.

## Notes
- The .exe is a small launcher: it opens the live site in an app window using Edge
  or Chrome so camera/microphone work for video calls. It needs an internet
  connection (the app is hosted on your Ample account).
- Windows SmartScreen may warn the first time because the .exe isn't code-signed —
  click *More info → Run anyway*. (Signing needs a paid certificate.)

*by ToxicHaro & Tecspypie*
