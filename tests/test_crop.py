import random
import unittest
from wallpaper import crop_box

class CropTests(unittest.TestCase):
    def test_bounds_and_aspect(self):
        rng = random.Random(42)
        for w,h in [(1920,1080),(2560,1440),(1080,1920),(3440,1440)]:
            for _ in range(100):
                x,y,cw,ch = crop_box(45680,28406,w,h,6,rng)
                self.assertGreaterEqual(min(x,y),0)
                self.assertLessEqual(x+cw,45680)
                self.assertLessEqual(y+ch,28406)
                self.assertEqual(cw*h,ch*w)
                self.assertGreaterEqual(cw,w)
                self.assertLessEqual(cw,6*w)
    def test_exact_size(self):
        self.assertEqual(crop_box(1920,1080,1920,1080,6),(0,0,1920,1080))
    def test_too_small(self):
        with self.assertRaises(ValueError):
            crop_box(100,100,1920,1080,6)

if __name__ == "__main__":
    unittest.main()
