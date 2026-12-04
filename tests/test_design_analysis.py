
import unittest
import numpy as np

from modules.design_analysis import (
    contrast_ratio,
    displayed_text_height,
    classify_text_size,
    analyze_hierarchy,
)


class DesignAnalysisTests(unittest.TestCase):
    def test_black_white_contrast_is_21(self):
        self.assertAlmostEqual(contrast_ratio(0.0, 1.0), 21.0, places=5)

    def test_displayed_text_height_scales(self):
        item = {"h": 20}
        self.assertAlmostEqual(displayed_text_height(item, 1000, 500), 10.0)

    def test_text_size_buckets(self):
        self.assertEqual(classify_text_size(10)[0], "Sangat kecil")
        self.assertEqual(classify_text_size(18)[0], "Cukup")

    def test_hierarchy_detects_largest_line(self):
        items = [
            {"h": 10, "y": 200, "text": "Isi"},
            {"h": 30, "y": 40, "text": "Judul"},
            {"h": 12, "y": 240, "text": "Catatan"},
        ]
        result = analyze_hierarchy(items, 500)
        self.assertEqual(result["candidate_index"], 1)


if __name__ == "__main__":
    unittest.main()
