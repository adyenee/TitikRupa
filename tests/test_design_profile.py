
import unittest

from modules.design_profile import (
    aspect_profile,
    composition_profile,
    effective_ppi,
    hierarchy_profile,
)


class DesignProfileTests(unittest.TestCase):
    def test_60x80_ratio_matches_three_by_four_image(self):
        profile = aspect_profile(6885, 9180, 60, 80)
        self.assertEqual(profile["status"], "Sesuai")
        self.assertAlmostEqual(profile["delta_percent"], 0.0, places=5)

    def test_effective_ppi_for_6885x9180_at_60x80(self):
        profile = effective_ppi(6885, 9180, 60, 80, 300)
        self.assertAlmostEqual(profile["ppi_effective"], 291.465, places=2)
        self.assertEqual(profile["status"], "Mendekati target PPI")

    def test_cover_and_contain_ppi_change_for_different_aspect(self):
        cover = effective_ppi(1000, 1500, 10, 10, 300, "cover")
        contain = effective_ppi(1000, 1500, 10, 10, 300, "contain")
        self.assertAlmostEqual(cover["ppi_effective"], 254.0, places=5)
        self.assertAlmostEqual(contain["ppi_effective"], 381.0, places=5)

    def test_text_box_coverage(self):
        boxes = [
            {"x": 0, "y": 0, "w": 50, "h": 50},
            {"x": 25, "y": 25, "w": 50, "h": 50},
        ]
        profile = composition_profile(boxes, 100, 100)
        self.assertAlmostEqual(profile["text_coverage_percent"], 43.75, places=2)

    def test_hierarchy_returns_ratio(self):
        items = [
            {"h": 60}, {"h": 55}, {"h": 28}, {"h": 25},
            {"h": 12}, {"h": 10}, {"h": 8},
        ]
        profile = hierarchy_profile(items)
        self.assertIsNotNone(profile["title_body_ratio"])
        self.assertGreater(profile["title_body_ratio"], 1.0)


if __name__ == "__main__":
    unittest.main()
