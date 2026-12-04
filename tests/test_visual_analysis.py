import unittest

import numpy as np
from PIL import Image, ImageDraw

from modules.visual_analysis import (
    detect_visual_elements,
    palette_profile,
    layout_profile,
    draw_analysis_overlay,
    make_palette_image,
    make_weight_heatmap,
)


class VisualAnalysisTests(unittest.TestCase):
    def setUp(self):
        image = Image.new("RGB", (1000, 600), "#F5F1E8")
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((50, 45, 430, 155), radius=18, fill="#173F5F")
        draw.rectangle((570, 90, 930, 470), fill="#D6A342")
        draw.ellipse((650, 160, 850, 360), fill="#C94F45")
        draw.rectangle((80, 310, 420, 535), fill="#2D806F")
        self.image = image
        self.rgb = np.asarray(image, dtype=np.uint8)

    def test_detect_visual_elements_finds_non_text_regions(self):
        elements = detect_visual_elements(self.rgb, [])
        self.assertGreaterEqual(len(elements), 2)
        self.assertIn("x", elements[0])
        self.assertIn("area_percent", elements[0])

    def test_palette_profile_returns_hex_colors(self):
        palette = palette_profile(self.rgb)
        self.assertTrue(palette["colors"])
        self.assertTrue(palette["colors"][0]["hex"].startswith("#"))
        self.assertTrue(palette["harmony"])

    def test_layout_profile_measures_whitespace_and_balance(self):
        elements = detect_visual_elements(self.rgb, [])
        layout = layout_profile(self.rgb, [], elements)
        self.assertGreaterEqual(layout["whitespace_percent"], 0)
        self.assertLessEqual(layout["whitespace_percent"], 100)
        self.assertIn("balance_status", layout)

    def test_overlay_and_graphics_keep_expected_dimensions(self):
        elements = detect_visual_elements(self.rgb, [])
        overlay = draw_analysis_overlay(self.image, [], elements)
        palette = make_palette_image(palette_profile(self.rgb))
        heatmap = make_weight_heatmap(self.rgb)
        self.assertEqual(overlay.size, self.image.size)
        self.assertEqual(palette.size, (1200, 300))
        self.assertGreater(heatmap.width, 0)

    def test_textured_full_bleed_background_is_a_visual_candidate(self):
        rng = np.random.default_rng(7)
        texture = rng.integers(30, 220, (600, 1000, 3), dtype=np.uint8)
        import cv2
        texture = cv2.GaussianBlur(texture, (5, 5), 0)
        elements = detect_visual_elements(texture, [])
        self.assertTrue(any(item["kind"] == "Latar / visual penuh" for item in elements))

    def test_empty_layout_does_not_report_zero_margin(self):
        layout = layout_profile(self.rgb, [], [])
        self.assertEqual(layout["min_margin_percent"], 100.0)


if __name__ == "__main__":
    unittest.main()
