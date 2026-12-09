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

The task runs every two hours and at login, without a console window; overlapping scheduled executions are suppressed. It runs only in your interactive user session. No network service is required after installation.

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

See output/rotation.log for errors and crop coordinates (or the configured output folder). Sources are never modified. Images are sampled uniformly by file; small or unreadable sources are skipped. A random crop can include dark or empty regions. The Windows wallpaper position is set to Fill. Current and previous successful output generations are retained; failures may leave partial outputs. Do not move the repository or virtual environment after installation; uninstall and reinstall if moving.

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
