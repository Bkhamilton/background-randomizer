---
name: rotate-wallpaper
description: Run the Background Randomizer immediately when the user asks to change or refresh their wallpaper.
---

# Rotate wallpaper

When the user requests a wallpaper refresh for all displays, run this from the repository root in an interactive Windows user session:

```powershell
.\.venv\Scripts\python.exe .\wallpaper.py
```

For a single display, first run `.\.venv\Scripts\python.exe .\wallpaper.py --list-monitors`. The numbers in the listed Windows device names (such as `DISPLAY2`) are not guaranteed to match Windows Display Settings' Identify numbers. Use the positions and primary indicator to confirm the requested display; ask the user if the mapping is unclear. Then run, for example:

```powershell
.\.venv\Scripts\python.exe .\wallpaper.py --monitor 2
```

Wait for the command to finish and report whether it succeeded. A full rotation changes each detected monitor; a targeted rotation changes only the selected display. Either can take time for large images and does not change the scheduled rotation.

If it fails, report the error and inspect `output\rotation.log` (or the configured output directory). Do not silently retry or install dependencies without resolving the failure. Avoid starting another rotation if one is already running.
