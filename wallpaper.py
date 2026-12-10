"""Generate native-resolution wallpapers using libvips and Windows IDesktopWallpaper."""
import argparse
import json
import logging
import math
import random
import sys
import uuid
from pathlib import Path
import pyvips

ROOT = Path(__file__).resolve().parent
EXTENSIONS = {".jpg", ".jpeg", ".tif", ".tiff", ".png"}
DEFAULTS = dict(image_directory="images", output_directory="output",
                interval_minutes=120, max_zoom_out=6,
                reject_blank_regions=True, black_pixel_threshold=3,
                max_blank_fraction=0.005, max_tile_blank_fraction=0.9,
                max_crop_attempts=30)

def crop_box(sw, sh, w, h, max_zoom, rng=random):
    # Exact output aspect ratio, with integer source dimensions.
    g = math.gcd(w, h)
    a, b = w // g, h // g
    limit = min(sw // a, sh // b, int(g * max_zoom))
    if limit < g:
        raise ValueError("Source is smaller than native resolution")
    scale = rng.randint(g, limit)
    cw, ch = a * scale, b * scale
    return rng.randint(0, sw-cw), rng.randint(0, sh-ch), cw, ch

class NoValidCrop(RuntimeError):
    pass


def blank_fractions(crop, threshold):
    # Classify before reducing the mask so bright stars cannot hide padding.
    rgb = crop.colourspace("srgb")
    if rgb.format != "uchar":
        rgb = rgb.cast("uchar", shift=True)
    bands = rgb.bandsplit()
    mask = (bands[0] <= threshold) & (bands[1] <= threshold) & (bands[2] <= threshold)
    if rgb.hasalpha():
        mask = mask | (bands[-1] <= threshold)
    mask = mask.cast("float") / 255.0
    overall = mask.avg()
    sx = (crop.width + 15) // 16
    sy = (crop.height + 15) // 16
    padded_width = ((crop.width + sx - 1) // sx) * sx
    padded_height = ((crop.height + sy - 1) // sy) * sy
    # Normalize partial edge cells by their real pixel count.
    padded_mask = mask.embed(0, 0, padded_width, padded_height)
    coverage = (pyvips.Image.black(crop.width, crop.height) + 1).cast("float")
    coverage = coverage.embed(0, 0, padded_width, padded_height)
    local = (padded_mask.shrink(sx, sy) / coverage.shrink(sx, sy)).max()
    return overall, local


def validate_settings(config):
    if not isinstance(config["reject_blank_regions"], bool):
        raise ValueError("reject_blank_regions must be a boolean")
    for key, low, high in (("black_pixel_threshold", 0, 255),
                           ("max_crop_attempts", 1, 1000)):
        value = config[key]
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"{key} must be an integer between {low} and {high}")
    for key in ("max_blank_fraction", "max_tile_blank_fraction"):
        value = config[key]
        if type(value) not in (int, float) or not 0 <= value <= 1:
            raise ValueError(f"{key} must be between 0 and 1")


def render(sources, target, w, h, max_zoom, config=None):
    config = DEFAULTS | (config or {})
    candidates = list(sources)
    random.shuffle(candidates)
    rejected = 0
    attempts = 0
    attempt_limit = max(config["max_crop_attempts"], len(candidates))
    # Cycle through shuffled sources so retries do not repeatedly select
    # one bad file while other sources remain untried.
    while candidates and attempts < attempt_limit:
        source = candidates.pop(0)
        attempts += 1
        try:
            im = pyvips.Image.new_from_file(str(source), access="random").autorot()
            x, y, cw, ch = crop_box(im.width, im.height, w, h, max_zoom)
            crop = im.crop(x, y, cw, ch)
            if config["reject_blank_regions"]:
                overall, local = blank_fractions(crop, config["black_pixel_threshold"])
                if overall > config["max_blank_fraction"] or local > config["max_tile_blank_fraction"]:
                    rejected += 1
                    logging.info("Rejected crop from %s: %s; blank %.4f, local %.4f; attempt %d",
                                 source, (x,y,cw,ch), overall, local, attempts)
                    candidates.append(source)
                    continue
            crop = crop.colourspace("srgb")
            if crop.hasalpha():
                crop = crop.flatten(background=[0, 0, 0])
            if crop.format != "uchar":
                crop = crop.cast("uchar", shift=True)
            crop = crop.resize(w/cw, vscale=h/ch, kernel="lanczos3")
            if (crop.width, crop.height) != (w, h):
                raise ValueError("Unexpected resized dimensions")
            crop.jpegsave(str(target), Q=96, subsample_mode="off")
            logging.info("Rendered %s from %s: crop %s -> %sx%s; attempt %d",
                         target, source, (x,y,cw,ch), w,h, attempts)
            return source, (x,y,cw,ch)
        except (pyvips.Error, ValueError, OSError) as exc:
            logging.warning("Skipping %s: %s", source, exc)
    raise NoValidCrop(f"No usable crop after {attempts} attempts ({rejected} blank rejections)")


def desktop_invoke(*args):
    import subprocess
    helper = ROOT / "desktop.ps1"
    result = subprocess.run(["powershell.exe", "-NoProfile", "-STA",
        "-ExecutionPolicy", "Bypass", "-File", str(helper), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.stderr.strip():
        logging.warning("Desktop helper %s: %s", args[1], result.stderr.strip())
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or "No diagnostic output"
        raise RuntimeError(f"Desktop helper {args[1]} failed (exit {result.returncode}): {detail}")
    return result.stdout

def list_monitors():
    monitors = json.loads(desktop_invoke("-Mode", "List"))
    if isinstance(monitors, dict):
        monitors = [monitors]
    if not monitors:
        raise RuntimeError("No active monitors found")
    return monitors

def session_unlocked():
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.OpenInputDesktop.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    user32.OpenInputDesktop.restype = wintypes.HANDLE
    user32.GetUserObjectInformationW.argtypes = [
        wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID,
        wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    user32.GetUserObjectInformationW.restype = wintypes.BOOL
    user32.CloseDesktop.argtypes = [wintypes.HANDLE]
    user32.CloseDesktop.restype = wintypes.BOOL
    desktop = user32.OpenInputDesktop(0, False, 1)
    if not desktop:
        error = ctypes.get_last_error()
        if error == 5:
            logging.info("Input desktop is inaccessible; session may be locked")
            return False
        raise ctypes.WinError(error)
    try:
        name = ctypes.create_unicode_buffer(256)
        needed = wintypes.DWORD()
        if not user32.GetUserObjectInformationW(
                desktop, 2, name, ctypes.sizeof(name), ctypes.byref(needed)):
            raise ctypes.WinError(ctypes.get_last_error())
        return name.value.casefold() == "default"
    finally:
        if not user32.CloseDesktop(desktop):
            raise ctypes.WinError(ctypes.get_last_error())

def windows_apply(sources, output, max_zoom, monitor_number=None, config=None):
    if not session_unlocked():
        logging.info("Skipping rotation: session is locked or the desktop is not interactive")
        return
    monitors = list_monitors()
    if monitor_number is not None:
        selected = [m for m in monitors if m["Number"] == monitor_number]
        if len(selected) != 1:
            raise ValueError(f"Monitor {monitor_number} is unavailable or ambiguous; use --list-monitors")
        monitors = selected
    generation = output / uuid.uuid4().hex
    generation.mkdir()
    assignments = []
    rendered = []
    try:
        for index, m in enumerate(monitors):
            path = generation / f"monitor-{index}.jpg"
            rendered.append(render(sources, path, m["Width"], m["Height"], max_zoom, config))
            assignments.append({"Id": m["Id"], "Path": str(path)})
    except NoValidCrop:
        import shutil
        shutil.rmtree(generation, ignore_errors=True)
        raise
    if not session_unlocked():
        logging.info("Skipping wallpaper application: session locked during generation")
        import shutil
        shutil.rmtree(generation)
        return
    manifest = generation / "assignments.json"
    manifest.write_text(json.dumps(assignments), encoding="utf-8")
    args = ["-Mode", "Apply", "-Manifest", str(manifest)]
    if monitor_number is not None:
        args.append("-PreservePosition")
    desktop_invoke(*args)
    for index, (assignment, (source, box)) in enumerate(zip(assignments, rendered)):
        logging.info("Applied display %s (ID %s): wallpaper %s; source %s; crop %s",
                     monitors[index]["Name"], assignment["Id"], assignment["Path"], source, box)
    if monitor_number is not None:
        return
    # Keep current and previous generation; never delete unrelated files.
    import shutil
    old = sorted((p for p in output.iterdir() if p.is_dir()
                  and len(p.name)==32 and all(c in "0123456789abcdef" for c in p.name)
                  and (p/"assignments.json").is_file() and p != generation),
                 key=lambda p:p.stat().st_mtime, reverse=True)
    for p in old[1:]:
        shutil.rmtree(p, ignore_errors=True)

def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--preview", nargs=2, type=int, metavar=("WIDTH","HEIGHT"))
    mode.add_argument("--monitor", type=int, metavar="NUMBER",
                      help="refresh only the given Windows DISPLAY number")
    mode.add_argument("--list-monitors", action="store_true", help="list active Windows displays")
    args = parser.parse_args()
    if args.monitor is not None and args.monitor < 1:
        parser.error("--monitor must be a positive number")
    config = DEFAULTS.copy()
    if (ROOT/"config.json").exists():
        config.update(json.loads((ROOT/"config.json").read_text(encoding="utf-8-sig")))
    validate_settings(config)
    zoom = float(config["max_zoom_out"])
    if not math.isfinite(zoom) or not 1 <= zoom <= 100:
        raise ValueError("max_zoom_out must be between 1 and 100")
    output = (ROOT / config["output_directory"]).resolve()
    output.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=output/"rotation.log", level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    try:
        if args.list_monitors:
            if sys.platform != "win32":
                raise RuntimeError("Listing monitors requires Windows")
            for m in list_monitors():
                print(f"{m['Name'] or 'Unmapped'}: number {m['Number']}, "
                      f"position ({m['Left']}, {m['Top']}), "
                      f"{m['Width']}x{m['Height']}"
                      f"{' (primary)' if m['Primary'] else ''}; ID {m['Id']}")
            return
        directory = (ROOT / config["image_directory"]).resolve()
        sources = [p for p in directory.rglob("*") if p.is_file()
                   and p.suffix.lower() in EXTENSIONS and not p.is_relative_to(output)]
        if not sources:
            raise RuntimeError(f"No images found in {directory}")
        pyvips.cache_set_max_mem(128 * 1024 * 1024)
        pyvips.cache_set_max(0)
        if args.preview:
            w,h = args.preview
            if min(w,h) <= 0:
                raise ValueError("Preview dimensions must be positive")
            render(sources, output/"preview.jpg", w,h,zoom,config)
            print(output/"preview.jpg")
        elif sys.platform == "win32":
            windows_apply(sources, output, zoom, args.monitor, config)
        else:
            raise RuntimeError("Wallpaper application requires Windows; use --preview")
    except NoValidCrop as exc:
        logging.warning("%s; keeping existing wallpaper", exc)
        print(f"{exc}; no wallpaper changed", file=sys.stderr)
        return 1
    except Exception:
        logging.exception("Rotation failed")
        raise

if __name__ == "__main__":
    sys.exit(main())
