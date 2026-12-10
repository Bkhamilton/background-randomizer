import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pyvips
import wallpaper
from wallpaper import blank_fractions, render, NoValidCrop, DEFAULTS, validate_settings

def solid(value):
    return (pyvips.Image.black(192, 108, bands=3) + value).cast("uchar").copy(interpretation="srgb")

class BlankTests(unittest.TestCase):
    def test_black(self):
        self.assertEqual(blank_fractions(solid(0), 3), (1.0, 1.0))

    def test_dark_valid(self):
        self.assertEqual(blank_fractions(solid(12), 3), (0.0, 0.0))

    def test_black_corner(self):
        im = solid(20).insert(solid(0).crop(0, 0, 48, 36), 0, 0)
        overall, local = blank_fractions(im, 3)
        self.assertAlmostEqual(overall, 48*36/(192*108), places=5)
        self.assertGreater(local, .9)

    def test_transparent(self):
        im = solid(20).bandjoin(0)
        self.assertEqual(blank_fractions(im, 3), (1.0, 1.0))

    def test_partial_edge_blocks(self):
        for image_width, x, y, width, height in ((1920, 0, 1013, 120, 67),
                                                  (1935, 1814, 0, 121, 68)):
            with self.subTest(image_width=image_width, x=x, y=y):
                image = (pyvips.Image.black(image_width, 1080, bands=3) + 20).cast("uchar").copy(interpretation="srgb")
                blank = pyvips.Image.black(width, height, bands=3).copy(interpretation="srgb")
                overall, local = blank_fractions(image.insert(blank, x, y), 3)
                self.assertLess(overall, DEFAULTS["max_blank_fraction"])
                self.assertGreater(local, DEFAULTS["max_tile_blank_fraction"])

    def test_retry_and_exhaustion(self):
        with tempfile.TemporaryDirectory() as directory:
            bad = Path(directory)/"bad.png"
            good = Path(directory)/"good.png"
            target = Path(directory)/"target.jpg"
            solid(0).pngsave(str(bad))
            solid(20).pngsave(str(good))
            with patch("wallpaper.random.shuffle"):
                source, _ = render([bad, good], target, 192, 108, 1)
            self.assertEqual(source, good)
            self.assertTrue(target.exists())
            original = target.read_bytes()
            with self.assertRaises(NoValidCrop):
                render([bad], target, 192, 108, 1, {"max_crop_attempts": 2})
            self.assertEqual(target.read_bytes(), original)

    def test_all_sources_tried_even_when_over_attempt_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            black, small, good = (root / name for name in ("black.png", "small.png", "good.png"))
            solid(0).pngsave(str(black))
            solid(0).crop(0, 0, 10, 10).pngsave(str(small))
            solid(20).pngsave(str(good))
            for enabled, bad in ((True, black), (False, small)):
                with self.subTest(rejection_enabled=enabled), patch("wallpaper.random.shuffle"):
                    source, _ = render([bad, bad, good], root / "target.jpg", 192, 108, 1,
                                       {"max_crop_attempts": 2, "reject_blank_regions": enabled})
                    self.assertEqual(source, good)

    def test_preview_exhaustion_exits_nonzero_and_preserves_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "images").mkdir()
            (root / "output").mkdir()
            solid(0).pngsave(str(root / "images" / "black.png"))
            target = root / "output" / "preview.jpg"
            target.write_bytes(b"existing preview")
            (root / "config.json").write_text(json.dumps({"max_crop_attempts": 1}))
            code = ("import sys, pathlib, wallpaper; "
                    "wallpaper.ROOT = pathlib.Path(sys.argv[1]); "
                    "sys.argv = ['wallpaper.py', '--preview', '192', '108']; "
                    "sys.exit(wallpaper.main())")
            result = subprocess.run([sys.executable, "-c", code, str(root)],
                                    cwd=Path(wallpaper.__file__).parent,
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("no wallpaper changed", result.stderr)
            self.assertEqual(target.read_bytes(), b"existing preview")

    def test_exhaustion_does_not_apply_partial_rotation(self):
        monitors = [
            {"Id": "a", "Width": 192, "Height": 108},
            {"Id": "b", "Width": 192, "Height": 108},
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            existing = root / "existing.jpg"
            existing.write_bytes(b"existing wallpaper")

            def render_crop(sources, target, width, height, zoom, config):
                if target.name == "monitor-1.jpg":
                    raise NoValidCrop("no usable crop")
                target.write_bytes(b"new wallpaper")
                return Path("source.png"), (0, 0, width, height)

            with patch.object(wallpaper, "session_unlocked", return_value=True), \
                 patch.object(wallpaper, "list_monitors", return_value=monitors), \
                 patch.object(wallpaper, "render", side_effect=render_crop), \
                 patch.object(wallpaper, "desktop_invoke") as invoke, \
                 self.assertRaises(NoValidCrop):
                wallpaper.windows_apply([], root, 1)
            invoke.assert_not_called()
            self.assertEqual(existing.read_bytes(), b"existing wallpaper")
            self.assertEqual(list(root.iterdir()), [existing])

    def test_settings(self):
        with self.assertRaises(ValueError):
            validate_settings(DEFAULTS | {"max_crop_attempts": 0})

if __name__ == "__main__":
    unittest.main()
