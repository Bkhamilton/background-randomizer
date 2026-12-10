# Background Randomizer

Windows 10/11 wallpaper rotation from trusted local JPEG, TIFF and PNG images. Each active monitor receives an independent crop at its current display resolution. Random crop sizes range from native resolution to six times larger per axis (limited by the source dimensions), with Lanczos downsampling and no upscaling. libvips reduces memory pressure compared with loading whole images into Pillow; very large non-tiled files can still require significant temporary disk space and processing time.

## Install

Requires 64-bit Python 3.10+ and Windows PowerShell. Clone this repository into a permanent folder, then from PowerShell in that folder:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
```

The installer creates a local virtual environment, installs dependencies, creates config.json and the image folder, and registers a per-user interactive Windows scheduled task. No administrator elevation is intended. Add trusted images to images/ (subfolders are supported), then run:

```powershell
.\.venv\Scripts\python.exe wallpaper.py
```

Alternatively, start the registered task:

```powershell
Start-ScheduledTask -TaskName 'Background Randomizer'
```

For an on-demand refresh through a supported coding agent, use the repository's `rotate-wallpaper` skill. It runs the same wallpaper script without changing the schedule.

To refresh only one display, first list the active Windows display names and their desktop positions:

```powershell
.\.venv\Scripts\python.exe wallpaper.py --list-monitors
.\.venv\Scripts\python.exe wallpaper.py --monitor 2
```

`--monitor` selects the number in the Windows device name (for example, `DISPLAY2`). These numbers are not guaranteed to match the numbers shown by Windows Display Settings' Identify button. Check the listed positions and primary indicator before selecting a display. An unavailable or ambiguous number is rejected. Without `--monitor`, all active displays are refreshed as before; with one active display, that display is refreshed.

The task runs every two hours and at login, without a console window; overlapping scheduled executions are suppressed. It runs only in your interactive user session. No network service is required after installation.

Wallpaper rotations skip image generation when the session is locked or Windows is showing a secure desktop (such as a UAC prompt), and log the skip. The task may still briefly launch to check this state. If you lock during generation, the in-progress rendering may finish, but the script checks again before applying wallpapers. Skipped rotations wait for the next scheduled run; unlocking does not trigger a catch-up run. Preview generation and monitor listing remain available. Existing installations use this check automatically without reinstalling the task.

## Settings

Edit config.json (created from config.example.json). Paths can be relative to the repository or absolute. Use forward slashes or escaped backslashes in JSON.

- image_directory: source image folder, default images.
- output_directory: dedicated generated wallpaper folder, default output. Do not put sources here.
- interval_minutes: 120 by default; rerun install.ps1 after changing the interval.
- max_zoom_out: 6 by default; 1 means exact native-size crops.

For example, a 2560 x 1440 display can get a crop between 2560 x 1440 and 15360 x 8640, if the source is large enough. Current display modes are detected on each run; the program does not change display settings.

Preview without changing the desktop:

```powershell
.\.venv\Scripts\python.exe wallpaper.py --preview 1920 1080
```

See output/rotation.log for errors and, after each successful rotation, the display name, monitor ID, wallpaper file, full source image path and crop coordinates for each assignment (or check the configured output folder). Sources are never modified. Images are sampled uniformly by file; small or unreadable sources are skipped. Blank-region rejection is enabled by default; genuine dark areas can still be misclassified because RGB alone cannot prove missing data. Full rotations set the Windows wallpaper position to Fill; single-display rotations preserve the existing position. Full rotations retain the current and previous output generations; single-display rotations defer cleanup so that other monitors' wallpapers remain available. Failures may leave partial outputs. Do not move the repository or virtual environment after installation; uninstall and reinstall if moving.

## Blank-region rejection

The generator checks near-black RGB pixels and transparent pixels before downsampling. It measures the overall fraction and the worst local block of the mask. A rejected candidate is replaced by a new random crop, with a finite attempt limit. If any display cannot obtain a valid crop, no new wallpapers are applied. Existing config files automatically inherit the defaults.

- reject_blank_regions: true; set false to disable validation.
- black_pixel_threshold: 3 (8-bit RGB channels must all be at or below this value).
- max_blank_fraction: 0.005 (0.5% overall).
- max_tile_blank_fraction: 0.9 (90% within a local block).
- max_crop_attempts: 30 per display or preview, or the number of sources if greater, so each source is tried at least once.

These are heuristics, not a scientific footprint mask. Small padding slivers may pass, and very dark real data may be rejected. Adjust the thresholds if needed. Large crops require additional decoding and retries can take time. See rotation.log for rejected crop coordinates and fractions. No new dependencies or scheduler changes are required.

## Remove automatic rotation

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1
```

This preserves the images, current wallpaper and configuration.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Crop geometry tests cover landscape, portrait and ultrawide resolutions. Windows COM wallpaper application and Task Scheduler installation require testing on a real interactive Windows desktop. This project has not yet been validated on the target machine.

### LINKS

https://www.stsci.edu/contents/media/images/01M8PM9JKER78TDVV13JWZ9ATC - Large Megellanic Cloud
https://www.stsci.edu/contents/media/images/01M8PNH1R695ME1QFH6XFKF164 - Carina Nebula
https://www.stsci.edu/contents/media/images/01M8PPJS9E6ZSF1JZAN96VHMBM - Fornax A
https://www.stsci.edu/contents/media/images/01M8PR7VW15VN734N59F9GHHET - Abell 3218
