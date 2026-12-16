#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
DaRkSiDeNeT launcher for Windows.

Opens DaRkSiDeNeT as its own clean app window (no browser tabs or address bar),
using Edge or Chrome in "app mode" so camera and microphone work normally for
video calls. Falls back to the default browser if neither is found.

Build it into DaRkSiDeNeT.exe with build.bat (PyInstaller).

by ToxicHaro & Tecspypie.
"""
import os
import sys
import shutil
import subprocess
import webbrowser

URL = "https://cipherpie.ample.run"

# Edge and Chrome both support --app mode (a framed window) and full WebRTC.
CANDIDATES = [
    shutil.which("msedge"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    shutil.which("chrome"),
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
]


def main():
    for exe in CANDIDATES:
        if exe and os.path.exists(exe):
            try:
                subprocess.Popen([exe, f"--app={URL}", "--window-size=440,820"])
                return
            except Exception:
                pass
    # Fallback: whatever the default browser is.
    webbrowser.open(URL)


if __name__ == "__main__":
    main()
    sys.exit(0)
