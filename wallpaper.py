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
                interval_minutes=120, max_zoom_out=6)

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

def render(sources, target, w, h, max_zoom):
    candidates = list(sources)
    random.shuffle(candidates)
    for source in candidates:
        try:
            im = pyvips.Image.new_from_file(str(source), access="random").autorot()
            x, y, cw, ch = crop_box(im.width, im.height, w, h, max_zoom)
            crop = im.crop(x, y, cw, ch)
            crop = crop.colourspace("srgb")
            if crop.hasalpha():
                crop = crop.flatten(background=[0, 0, 0])
            if crop.format != "uchar":
                crop = crop.cast("uchar", shift=True)
            crop = crop.resize(w/cw, vscale=h/ch, kernel="lanczos3")
            if (crop.width, crop.height) != (w, h):
                raise ValueError("Unexpected resized dimensions")
            crop.jpegsave(str(target), Q=96, subsample_mode="off")
            logging.info("Rendered %s from %s: crop %s -> %sx%s",
                         target, source, (x,y,cw,ch), w,h)
            return source, (x,y,cw,ch)
        except (pyvips.Error, ValueError, OSError) as exc:
            logging.warning("Skipping %s: %s", source, exc)
    raise RuntimeError("No usable source images for this monitor")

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

def windows_apply(sources, output, max_zoom, monitor_number=None):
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
    for index, m in enumerate(monitors):
        path = generation / f"monitor-{index}.jpg"
        rendered.append(render(sources, path, m["Width"], m["Height"], max_zoom))
        assignments.append({"Id": m["Id"], "Path": str(path)})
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
            render(sources, output/"preview.jpg", w,h,zoom)
            print(output/"preview.jpg")
        elif sys.platform == "win32":
            windows_apply(sources, output, zoom, args.monitor)
        else:
            raise RuntimeError("Wallpaper application requires Windows; use --preview")
    except Exception:
        logging.exception("Rotation failed")
        raise

if __name__ == "__main__":
    main()
