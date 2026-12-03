"""
Multi-Image Section-Wise Ripeness Aggregation, Deletion & Isolation Tests
"""

import sys
import uuid
import unittest
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
root_dir = backend_dir.parent
sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient
from app.main import app


class TestMultiImageSectionAggregation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.suffix = uuid.uuid4().hex[:6]
        val_dir = root_dir / "datasets" / "croppie_coffee" / "extracted" / "val" / "images"
        cls.val_imgs = sorted(list(val_dir.glob("*.jpg")))[:3]

    def test_01_multi_upload_average_delete_recalc_and_isolation(self):
        self.assertGreaterEqual(len(self.val_imgs), 2, "Need at least 2 validation images")

        reg = self.client.post("/api/auth/register", json={
            "username": f"multi_{self.suffix}",
            "email": f"multi_{self.suffix}@estate.test",
            "password": "password123",
            "estate_name": "Multi Upload Estate",
            "total_acres": 10.0,
            "num_sections": 2,
            "total_workers": 10,
        })
        self.assertEqual(reg.status_code, 201, reg.text)
        hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        est = self.client.get("/api/estates/current", headers=hdr).json()
        sec_a, sec_b = est["sections"]

        # 1. Upload 2 images in a batch to Section A, then 1 more image separately
        img0 = self.val_imgs[0].read_bytes()
        img1 = self.val_imgs[1].read_bytes()

        up1 = self.client.post(
            "/api/analysis/upload",
            headers=hdr,
            data={"section_id": str(sec_a["id"]), "confidence_threshold": "0.25", "analysis_mode": "branch"},
            files=[
                ("files", (self.val_imgs[0].name, img0, "image/jpeg")),
                ("files", (self.val_imgs[1].name, img1, "image/jpeg")),
            ],
        )
        self.assertEqual(up1.status_code, 200, up1.text)
        self.assertEqual(up1.json()["total_images_analyzed"], 2)

        up2 = self.client.post(
            "/api/analysis/upload",
            headers=hdr,
            data={"section_id": str(sec_a["id"]), "confidence_threshold": "0.25", "analysis_mode": "branch"},
            files=[("files", (self.val_imgs[0].name, img0, "image/jpeg"))],
        )
        self.assertEqual(up2.status_code, 200, up2.text)

        # 2. Verify all 3 analyses are preserved separately & aggregated average matches pooled counts
        det_a = self.client.get(f"/api/estates/sections/{sec_a['id']}", headers=hdr).json()
        self.assertEqual(len(det_a["history"]), 3)
        self.assertEqual(det_a["section"]["analysis_count"], 3)
        self.assertEqual(det_a["section"]["latest_analysis"]["image_count"], 3)

        # Check Section B is still Not Analysed (cross-section isolation)
        det_b = self.client.get(f"/api/estates/sections/{sec_b['id']}", headers=hdr).json()
        self.assertEqual(len(det_b["history"]), 0)
        self.assertEqual(det_b["section"]["freshness_status"], "Not Analysed")

        # Verify Estate Analytics & Labour Optimisation use Section A's aggregated total cherries
        ov = self.client.get("/api/analytics/overview", headers=hdr).json()
        self.assertEqual(
            ov["summary"]["total_detected_cherries"],
            det_a["section"]["latest_analysis"]["total_cherries"],
        )

        rec = self.client.post("/api/labour/recommend", headers=hdr, json={"allow_outdated_override": False}).json()
        rec_a = next(s for s in rec["sections"] if s["section_id"] == sec_a["id"])
        self.assertEqual(rec_a["ripe_pct"], det_a["section"]["latest_analysis"]["red_pct"])

        # 3. Delete one individual analysis and verify average & total cherries recalculate
        total_before = det_a["section"]["latest_analysis"]["total_cherries"]
        id_to_delete = det_a["history"][1]["id"]
        del_res = self.client.delete(f"/api/analysis/history/{id_to_delete}", headers=hdr)
        self.assertEqual(del_res.status_code, 200)

        det_a_after = self.client.get(f"/api/estates/sections/{sec_a['id']}", headers=hdr).json()
        self.assertEqual(len(det_a_after["history"]), 2)
        self.assertEqual(det_a_after["section"]["latest_analysis"]["image_count"], 2)
        self.assertLess(det_a_after["section"]["latest_analysis"]["total_cherries"], total_before)

        # 4. Cross-user isolation: another user cannot delete remaining analysis
        reg2 = self.client.post("/api/auth/register", json={
            "username": f"multi2_{self.suffix}",
            "email": f"multi2_{self.suffix}@estate.test",
            "password": "password123",
            "estate_name": "Other Estate",
            "total_acres": 5.0,
            "num_sections": 1,
        })
        hdr2 = {"Authorization": f"Bearer {reg2.json()['access_token']}"}
        rem_id = det_a_after["history"][0]["id"]
        iso_del = self.client.delete(f"/api/analysis/history/{rem_id}", headers=hdr2)
        self.assertEqual(iso_del.status_code, 404)

        # 5. General Analysis (save_to_section=false) returns results without saving to any section
        gen_up = self.client.post(
            "/api/analysis/upload",
            headers=hdr,
            data={"confidence_threshold": "0.25", "analysis_mode": "branch", "save_to_section": "false"},
            files=[("files", (self.val_imgs[0].name, img0, "image/jpeg"))],
        )
        self.assertEqual(gen_up.status_code, 200, gen_up.text)
        gen_data = gen_up.json()
        self.assertIsNone(gen_data["section_id"])
        self.assertEqual(gen_data["section_name"], "General Preview")
        self.assertGreater(gen_data["aggregated_total_cherries"], 0)
        self.assertEqual(gen_data["individual_results"][0]["id"], 0)

        # Confirm Section A & Section B counts were NOT affected by General Analysis
        det_a_final = self.client.get(f"/api/estates/sections/{sec_a['id']}", headers=hdr).json()
        det_b_final = self.client.get(f"/api/estates/sections/{sec_b['id']}", headers=hdr).json()
        self.assertEqual(len(det_a_final["history"]), 2)
        self.assertEqual(len(det_b_final["history"]), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
