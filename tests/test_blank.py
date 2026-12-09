import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pyvips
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

    def test_settings(self):
        with self.assertRaises(ValueError):
            validate_settings(DEFAULTS | {"max_crop_attempts": 0})

if __name__ == "__main__":
    unittest.main()
