import unittest
import numpy as np
import cv2

from modules.cv_lab import OPERATION_CATALOG, run_operation


class ComputerVisionLabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h, w = 160, 220
        yy, xx = np.indices((h, w))
        gray = np.clip(110 + 65*np.sin(xx/17) + 42*np.cos(yy/12), 0, 255).astype(np.uint8)
        cls.image = np.dstack([gray, np.roll(gray, 13, axis=1), np.roll(gray, 9, axis=0)])
        cv2.rectangle(cls.image, (25, 25), (100, 125), (245, 55, 75), -1)
        cv2.circle(cls.image, (160, 80), 34, (40, 220, 155), -1)
        cls.second = np.roll(cls.image, 7, axis=1)

    def test_catalog_covers_seven_module_chapters(self):
        self.assertEqual({g['chapter'] for g in OPERATION_CATALOG}, {'02','03','04','06','09','10','11'})

    def test_every_catalogued_operation_runs(self):
        seen = set()
        for group in OPERATION_CATALOG:
            for item in group['items']:
                operation = item['id']
                if operation in seen:
                    continue
                seen.add(operation)
                params = {}
                if operation == 'pixel_neighborhood': params = {'x':80, 'y':80}
                if operation == 'region_grow': params = {'seed_x':80, 'seed_y':80, 'tolerance':30}
                if operation == 'color_slice': params = {'rgb':[245,55,75], 'tolerance':75}
                second = self.second if operation in {'logical_ops','motion_difference'} else None
                output, metrics = run_operation(self.image, operation, params, second)
                self.assertEqual(output.ndim, 3, operation)
                expected_channels = 4 if operation == "background_remove" else 3
                self.assertEqual(output.shape[2], expected_channels, operation)
                self.assertIn('output_width', metrics, operation)
                self.assertGreater(output.size, 0, operation)

    def test_region_growing_returns_seed_metadata(self):
        output, metrics = run_operation(self.image, 'region_grow', {'seed_x':80,'seed_y':80,'tolerance':25})
        self.assertEqual(metrics['seed_coordinate'], [80,80])
        self.assertIn('region_pixels', metrics)

    def test_shape_descriptors_include_topology(self):
        output, metrics = run_operation(self.image, 'shape_descriptors')
        self.assertIn('area_px', metrics)
        self.assertIn('circularity', metrics)
        self.assertIn('euler_number', metrics)

    def test_notch_filter_preserves_original_dimensions(self):
        output, metrics = run_operation(self.image, 'freq_notch', {'notch_x':30,'notch_y':0,'notch_radius':6})
        self.assertEqual(output.shape[:2], self.image.shape[:2])
        self.assertIn('frequency_mask_mean', metrics)

    def test_practical_tools_return_expected_results(self):
        upscale, up_metrics = run_operation(self.image, 'upscale_hd', {'scale':2})
        self.assertEqual(upscale.shape[:2], (320, 440))
        self.assertFalse(up_metrics['detail_reconstruction'])

        enhanced, enhance_metrics = run_operation(self.image, 'auto_enhance', {})
        self.assertEqual(enhanced.shape, self.image.shape)
        self.assertIn('contrast_std_after', enhance_metrics)

        cleaned, freq_metrics = run_operation(self.image, 'frequency_cleanup', {})
        self.assertEqual(cleaned.shape, self.image.shape)
        self.assertIn('high_frequency_energy_reduction_percent', freq_metrics)

        balanced, color_metrics = run_operation(self.image, 'auto_color_balance', {})
        self.assertEqual(balanced.shape, self.image.shape)
        self.assertIn('red_gain', color_metrics)

        artwork, morph_metrics = run_operation(self.image, 'artwork_cleanup', {})
        self.assertEqual(artwork.shape, self.image.shape)
        self.assertIn('pixels_adjusted_percent', morph_metrics)

        cutout, cutout_metrics = run_operation(self.image, 'background_remove', {'iterations':2})
        self.assertEqual(cutout.shape, (160, 220, 4))
        self.assertIn('foreground_percent', cutout_metrics)
        self.assertTrue(np.any(cutout[:, :, 3] < 255))

        guide, guide_metrics = run_operation(self.image, 'layout_guide', {})
        self.assertEqual(guide.shape, self.image.shape)
        self.assertIn('visual_center_x_percent', guide_metrics)


if __name__ == '__main__':
    unittest.main()
