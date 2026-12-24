"""Headless tests for the image layers used by both reminder types."""
import unittest

import adhkar
import glass_banner


class SurfaceTest(unittest.TestCase):
    def test_light_surfaces_preserve_mask_and_cached_dark_images(self):
        for module in (adhkar, glass_banner):
            for flag in (False, True):
                with self.subTest(module=module.__name__, flag=flag):
                    dark = module.banner_surface(flag, "dark")
                    light = module.banner_surface(flag, "light")
                    self.assertEqual(dark.getchannel("A"), light.getchannel("A"))
                    self.assertEqual(light.getpixel((0, 0))[3], 0)
                    center = (dark.width // 2, dark.height // 2)
                    self.assertGreater(light.getpixel(center)[0], dark.getpixel(center)[0])
                    self.assertEqual(dark, module.banner_surface(flag, "dark"))
