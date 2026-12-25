# CASE CLEANER v2.0

A lightweight, zero-telemetry Windows 10/11 system cleaner built with Python and Tkinter. Features a `netrecon`-inspired neon cyan & purple cyber-ops interface with real-time size analysis, multi-profile browser support, age-threshold filtering, and cleanup history.

## What's New in v2.0

* **Neon Cyber-Ops UI (`netrecon` Style):** Windows 10/11 dark DWM titlebar, bracketed telemetry HUD cards, segmented view tabs (`Targets`, `System Log`, `History`), quick-filter chips, search bar, and toggleable plain-English hover hints (`HINTS: ON / OFF`).
* **Automatic Pre-Scan Analysis:** Non-destructively calculates real disk usage and file counts per target on startup—including actual Recycle Bin size via `SHQueryRecycleBinW`.
* **Multi-Profile Browser Detection:** Automatically discovers caches across *all* profiles (`Default`, `Profile 1`, etc.) for Chrome, Edge, Brave, Vivaldi, Opera/GX, Firefox, and Waterfox.
* **Age-Threshold Filter:** Optionally restrict cleanup to files older than `1`, `7`, or `30` days so active session files stay untouched.
* **Developer & Custom Targets:** Opt-in developer caches (`pip`, `npm`, `uv`, `NuGet`) plus persistent user-added custom folders (`cleaner_config.json`).
* **Cleanup History & Exports:** Tracks cumulative lifetime reclaimed space (`cleaner_history.json`) and exports reports to CSV or JSON.
* **Performance-Safe by Design:** Intentionally excludes GPU/DirectX shader caches, Windows Prefetch, Font Cache, and `C:\Windows\Installer` so cleaning never causes game stuttering or broken uninstallers.

## Requirements

* Windows 10 / 11
* Python 3.12+ (Standard Library only—no external packages required to run)

## Run from Source

Keep `cleaner_gui.pyw` and `case_theme.py` in the same folder:

```powershell
py cleaner_gui.pyw
```

## Build Standalone Executable

Requires `pyinstaller` (`py -m pip install pyinstaller`):

```powershell
py -m PyInstaller --onefile --windowed --uac-admin --icon="cleaner.ico" --add-data "cleaner.ico;." --hidden-import case_theme --name "CaseCleaner" cleaner_gui.pyw
```
