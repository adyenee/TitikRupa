import unittest

from modules.explanation_library import explain


class ExplanationLibraryTests(unittest.TestCase):
    def test_new_design_guides_have_meaning_why_and_action(self):
        for key in ("balance", "alignment", "spacing", "color", "whitespace"):
            guide = explain(key)
            self.assertTrue(guide["meaning"])
            self.assertTrue(guide["why"])
            self.assertTrue(guide["action"])

    def test_unknown_key_returns_safe_generic_guidance(self):
        guide = explain("not-a-real-metric")
        self.assertTrue(guide["name"])
        self.assertTrue(guide["action"])


if __name__ == "__main__":
    unittest.main()
