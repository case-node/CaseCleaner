[casecleaner-readme.md](https://github.com/user-attachments/files/36599260/casecleaner-readme.md)
# CASE CLEANER

A lightweight, zero-telemetry Windows 11 system cleaner built with Python and Tkinter. Designed to replace bloated third-party utilities with a fast, transparent, dark-cyan cyberpunk interface.

## Features

* **Zero Telemetry & Offline:** No background services, no auto-updaters, no nag screens.
* **Dry Run / Preview Mode:** Scan all selected targets and preview exact item counts and reclaimable disk space before deleting anything.
* **Safe, High-Value Targets:**
  * User Temp & Windows Temp
  * Windows Update & Delivery Optimization Caches
  * Crash Dumps, Minidumps & Windows Error Reports
  * Legacy Windows Web Cache (`INetCache`)
  * Browser Caches (Chrome, Edge, Brave, Firefox, Waterfox)
  * App Caches & Logs (Discord, Steam Web Cache, Spotify, OneDrive Logs, Snip & Sketch Temp, Sublime Text Cache)
  * Recycle Bin & Windows Thumbnail Cache (automatically restarts Explorer to unlock `thumbcache_*.db`)
* **Performance-Safe by Design:** Intentionally excludes GPU/DirectX shader caches, Windows Prefetch, Font Cache, and `C:\Windows\Installer` so cleaning never causes game stuttering or broken uninstallers.

## Requirements

* Windows 10 / 11
* Python 3.12+ (Standard Library only—no external packages required to run)

## Run from Source

```powershell
py cleaner_gui.pyw
```

## Build Standalone Executable

Requires `pyinstaller` (`py -m pip install pyinstaller`):

```powershell
py -m PyInstaller --onefile --windowed --uac-admin --icon="cleaner.ico" --add-data "cleaner.ico;." --name "CaseCleaner" cleaner_gui.pyw
```
