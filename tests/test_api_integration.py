import io
import json
import unittest

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from server import app


class IntegratedAuditApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        image = Image.new("RGB", (640, 800), "#FAF8F4")
        draw = ImageDraw.Draw(image)
        draw.rectangle((55, 70, 585, 735), outline="#059669", width=8)
        draw.ellipse((355, 205, 555, 405), fill="#F472B6")
        draw.text((85, 125), "TITIKRUPA INTEGRATED TEST", fill="#151E2E")
        draw.text((85, 190), "Visual Design Audit", fill="#151E2E")
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        cls.image_bytes = buffer.getvalue()

    def create_session(self):
        response = self.client.post(
            "/api/analyze",
            files={"file": ("integration-test.png", self.image_bytes, "image/png")},
            data={"target_preset": "Instagram feed 4:5", "output_mode": "digital"},
        )
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["session_id"]

    def test_root_serves_the_integrated_studio_assets(self):
        root = self.client.get("/")
        self.assertEqual(root.status_code, 200)
        self.assertIn("cv-workbench", root.text)
        self.assertIn("smartToolsGrid", root.text)
        self.assertIn("cvCompareBtn", root.text)
        self.assertIn("/static/app.js", root.text)
        self.assertEqual(self.client.get("/static/app.css").status_code, 200)
        self.assertEqual(self.client.get("/static/app.js").status_code, 200)

    def test_meta_exposes_seven_cv_chapters_and_presets(self):
        response = self.client.get("/api/meta")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual({item["chapter"] for item in payload["chapters"]}, {"02", "03", "04", "06", "09", "10", "11"})
        self.assertTrue(any(item["name"] == "Instagram feed 4:5" for item in payload["presets"]))
        a4 = next(item for item in payload["presets"] if item["name"] == "A4 portrait")
        self.assertEqual(a4["width_cm"], 21.0)
        self.assertEqual(a4["height_cm"], 29.7)

    def test_audit_response_contains_visual_cv_snapshot(self):
        sid = self.create_session()
        response = self.client.get(f"/api/session/{sid}?page=0")
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertIn("original", payload["images"])
        self.assertIn("heatmap", payload["images"])
        self.assertEqual(len(payload["cv_snapshot"]), 7)
        self.assertTrue(all(item["preview"] for item in payload["cv_snapshot"]))
        self.assertEqual(
            {item["chapter"]: item["operation"] for item in payload["cv_snapshot"]},
            {"02":"upscale_hd","03":"auto_enhance","04":"frequency_cleanup","06":"auto_color_balance",
             "09":"artwork_cleanup","10":"background_remove","11":"layout_guide"},
        )

    def test_cv_operation_runs_on_the_active_audit_page(self):
        sid = self.create_session()
        response = self.client.post(
            f"/api/session/{sid}/cv",
            data={"page": "0", "operation": "fft_spectrum", "params": json.dumps({})},
        )
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["operation"], "fft_spectrum")
        self.assertTrue(payload["image"].startswith("iVBOR"))
        self.assertIn("spectrum_dynamic_range", payload["metrics"])

    def test_crop_and_all_export_formats(self):
        sid = self.create_session()
        crop = self.client.get(f"/api/session/{sid}/crop?page=0&x=80&y=100&w=160&h=90")
        self.assertEqual(crop.status_code, 200)
        self.assertEqual(crop.headers["content-type"], "image/png")
        for fmt, expected_type in [
            ("pdf", "application/pdf"),
            ("csv", "text/csv; charset=utf-8"),
            ("json", "application/json; charset=utf-8"),
            ("zip", "application/zip"),
        ]:
            response = self.client.get(f"/api/session/{sid}/export/{fmt}?page=0")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.headers["content-type"], expected_type)
            self.assertGreater(len(response.content), 100)

    def test_json_export_omits_inline_cv_preview_images(self):
        sid = self.create_session()
        response = self.client.get(f"/api/session/{sid}/export/json?page=0")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload["cv_snapshot"]), 7)
        self.assertTrue(all("preview" not in item for item in payload["cv_snapshot"]))

    def test_practical_cv_tools_run_through_the_active_session(self):
        sid = self.create_session()
        for operation, params in [
            ("upscale_hd", {"scale": 2}),
            ("auto_enhance", {}),
            ("frequency_cleanup", {}),
            ("auto_color_balance", {}),
            ("artwork_cleanup", {}),
            ("layout_guide", {}),
        ]:
            response = self.client.post(
                f"/api/session/{sid}/cv",
                data={"page": "0", "operation": operation, "params": json.dumps(params)},
            )
            self.assertEqual(response.status_code, 200, f"{operation}: {response.text}")
            payload = response.json()
            self.assertEqual(payload["operation"], operation)
            self.assertTrue(payload["image"].startswith("iVBOR"))
            self.assertIn("output_width", payload["metrics"])

        cutout = self.client.post(
            f"/api/session/{sid}/cv",
            data={"page": "0", "operation": "background_remove", "params": json.dumps({"iterations": 2})},
        )
        self.assertEqual(cutout.status_code, 200, cutout.text)
        cutout_payload = cutout.json()
        import base64
        decoded = base64.b64decode(cutout_payload["image"])
        image = Image.open(io.BytesIO(decoded))
        self.assertEqual(image.mode, "RGBA")
        self.assertIn("foreground_percent", cutout_payload["metrics"])

    def test_invalid_cv_operation_returns_structured_json(self):
        sid = self.create_session()
        response = self.client.post(
            f"/api/session/{sid}/cv",
            data={"page": "0", "operation": "not_a_real_operation", "params": "{}"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.headers["content-type"], "application/json")
        self.assertIn("detail", response.json())


if __name__ == "__main__":
    unittest.main()
