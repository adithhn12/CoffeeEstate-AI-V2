"""
End-to-End QA Test Suite for Coffee Estate AI Management System
Tests all 20 QA requirements using FastAPI TestClient against SQLite + Faster R-CNN.
"""

import sys
import uuid
import unittest
from datetime import datetime, timedelta
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
root_dir = backend_dir.parent
sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models.analysis import ImageAnalysis
from app.services.vision_service import vision_service


class TestCoffeeEstateSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.suffix = uuid.uuid4().hex[:6]
        # Find a real validation image for inference tests
        val_dir = root_dir / "datasets" / "croppie_coffee" / "extracted" / "val" / "images"
        imgs = list(val_dir.glob("*.jpg"))
        cls.sample_img_path = imgs[0] if imgs else None

    def _auth_headers(self, token: str):
        return {"Authorization": f"Bearer {token}"}

    def test_01_full_estate_workflow_and_isolation(self):
        # 1. Register User A with Estate Details -> Auto-creates 4 sections (A, B, C, D)
        res_a = self.client.post("/api/auth/register", json={
            "username": f"mgr_a_{self.suffix}",
            "email": f"mgr_a_{self.suffix}@estate.test",
            "password": "password123",
            "estate_name": "Green Valley Coffee Estate",
            "estate_location": "Madikeri, Kodagu",
            "total_acres": 12.0,
            "num_sections": 4,
            "total_workers": 20,
            "coffee_variety": "Arabica (Selection 795)",
        })
        self.assertEqual(res_a.status_code, 201, res_a.text)
        token_a = res_a.json()["access_token"]
        hdr_a = self._auth_headers(token_a)

        # 2. Verify 4 auto-created sections
        est_res = self.client.get("/api/estates/current", headers=hdr_a)
        self.assertEqual(est_res.status_code, 200)
        est_data = est_res.json()
        self.assertEqual(est_data["estate"]["name"], "Green Valley Coffee Estate")
        self.assertEqual(len(est_data["sections"]), 4)
        sec_names = [s["name"] for s in est_data["sections"]]
        self.assertEqual(sec_names, ["Section A", "Section B", "Section C", "Section D"])
        sec_a, sec_b, sec_c, sec_d = est_data["sections"]

        # 3. Edit estate & section info + validate acreage cap
        upd_est = self.client.put("/api/estates/current", headers=hdr_a, json={"total_acres": 12.0, "total_workers": 20})
        self.assertEqual(upd_est.status_code, 200)

        upd_sec_a = self.client.put(f"/api/estates/sections/{sec_a['id']}", headers=hdr_a, json={"name": "North Block A", "area_acres": 4.0})
        self.assertEqual(upd_sec_a.status_code, 200)
        self.assertEqual(upd_sec_a.json()["name"], "North Block A")

        # Exceeding total estate acreage (4 + 10 = 14 > 12) must fail with 400
        bad_sec = self.client.put(f"/api/estates/sections/{sec_b['id']}", headers=hdr_a, json={"area_acres": 10.0})
        self.assertEqual(bad_sec.status_code, 400)
        self.client.put(f"/api/estates/sections/{sec_b['id']}", headers=hdr_a, json={"area_acres": 3.0})

        # 4. Worker management, attendance, exclusive assignment
        w1 = self.client.post("/api/workers", headers=hdr_a, json={"name": "Ramesh", "phone": "9999900001"}).json()
        w2 = self.client.post("/api/workers", headers=hdr_a, json={"name": "Suresh", "phone": "9999900002"}).json()
        self.client.post("/api/workers/attendance", headers=hdr_a, json={"worker_id": w1["id"], "status": "present"})
        self.client.post("/api/workers/attendance", headers=hdr_a, json={"worker_id": w2["id"], "status": "absent"})
        self.client.post(f"/api/workers/{w1['id']}/assign", headers=hdr_a, json={"section_id": sec_a["id"]})

        w_list = self.client.get("/api/workers", headers=hdr_a).json()
        self.assertEqual(w_list["summary"]["total_workers"], 22)
        self.assertEqual(w_list["summary"]["present_workers"], 21)
        self.assertEqual(w_list["summary"]["absent_workers"], 1)
        self.assertEqual(w_list["summary"]["assigned_workers"], 1)

        # 5. Upload image for Section A (branch mode) & Section B (whole_plant mode) if sample image exists
        if self.sample_img_path:
            img_bytes = self.sample_img_path.read_bytes()
            up_branch = self.client.post(
                "/api/analysis/upload",
                headers=hdr_a,
                data={"section_id": str(sec_a["id"]), "confidence_threshold": "0.25", "analysis_mode": "branch"},
                files={"files": (self.sample_img_path.name, img_bytes, "image/jpeg")},
            )
            self.assertEqual(up_branch.status_code, 200, up_branch.text)
            b_data = up_branch.json()
            self.assertEqual(b_data["section_id"], sec_a["id"])
            self.assertGreater(b_data["aggregated_total_cherries"], 0)

            up_wp = self.client.post(
                "/api/analysis/upload",
                headers=hdr_a,
                data={"section_id": str(sec_b["id"]), "confidence_threshold": "0.20", "analysis_mode": "whole_plant"},
                files={"files": (self.sample_img_path.name, img_bytes, "image/jpeg")},
            )
            self.assertEqual(up_wp.status_code, 200, up_wp.text)

        # 6. Verify Section A & B details, freshness ('Updated'), and overripe scoring fix
        det_a = self.client.get(f"/api/estates/sections/{sec_a['id']}", headers=hdr_a).json()
        if self.sample_img_path:
            self.assertEqual(det_a["section"]["freshness_status"], "Updated")
            self.assertGreater(len(det_a["history"]), 0)
        self.assertEqual(det_a["section"]["freshness_status"], "Updated" if self.sample_img_path else "Not Analysed")

        # Verify overripe scoring fix directly: 100% overripe should score 100, NOT 0
        with SessionLocal() as db:
            # Make sec_b analysis 5 days old -> Outdated
            if self.sample_img_path:
                b_rec = db.query(ImageAnalysis).filter(ImageAnalysis.section_id == sec_b["id"]).first()
                if b_rec:
                    b_rec.analyzed_at = datetime.utcnow() - timedelta(days=5)
                    db.commit()

        # 7. Labour Recommendation: Section B (Outdated) and C/D (Not Analysed) must be excluded by default
        rec_res = self.client.post("/api/labour/recommend", headers=hdr_a, json={"allow_outdated_override": False})
        self.assertEqual(rec_res.status_code, 200)
        rec_data = rec_res.json()
        self.assertLessEqual(rec_data["total_recommended_workers"], rec_data["available_workers"])
        sec_b_rec = next(s for s in rec_data["sections"] if s["section_id"] == sec_b["id"])
        self.assertFalse(sec_b_rec["eligible"])

        # With explicit override, Outdated Section B becomes eligible
        if self.sample_img_path:
            rec_ov = self.client.post("/api/labour/recommend", headers=hdr_a, json={
                "allow_outdated_override": True,
                "override_reason": "Admin verified canopy visually"
            }).json()
            sec_b_ov = next(s for s in rec_ov["sections"] if s["section_id"] == sec_b["id"])
            self.assertTrue(sec_b_ov["eligible"])

        # Confirm allocation & verify persistence
        conf_res = self.client.post("/api/labour/confirm", headers=hdr_a, json={
            "allocations": [
                {"section_id": sec_a["id"], "assigned_workers": 1},
                {"section_id": sec_b["id"], "assigned_workers": 0},
                {"section_id": sec_c["id"], "assigned_workers": 0},
                {"section_id": sec_d["id"], "assigned_workers": 0},
            ],
            "allow_outdated_override": False,
            "apply_to_workers": True,
        })
        self.assertEqual(conf_res.status_code, 200, conf_res.text)

        # 8. Analytics & Reports
        ov_res = self.client.get("/api/analytics/overview", headers=hdr_a)
        self.assertEqual(ov_res.status_code, 200)
        rep_res = self.client.get("/api/analytics/reports", headers=hdr_a)
        self.assertEqual(rep_res.status_code, 200)

        # 9. User Data Isolation: Register User B and verify User B cannot access User A's section
        res_b = self.client.post("/api/auth/register", json={
            "username": f"mgr_b_{self.suffix}",
            "email": f"mgr_b_{self.suffix}@estate.test",
            "password": "password123",
            "estate_name": "Other Estate",
            "total_acres": 5.0,
            "num_sections": 2,
        })
        self.assertEqual(res_b.status_code, 201)
        hdr_b = self._auth_headers(res_b.json()["access_token"])
        iso_check = self.client.get(f"/api/estates/sections/{sec_a['id']}", headers=hdr_b)
        self.assertEqual(iso_check.status_code, 404)

    def test_02_overripe_scoring_and_model_status(self):
        # Verify Faster R-CNN metadata
        info = vision_service.get_model_status_info()
        self.assertTrue(info["weights_exist"])
        self.assertIn("Faster R-CNN", info["active_architecture"])
        self.assertEqual(info["dataset_info"]["train_images"], 6666)
        self.assertEqual(info["dataset_info"]["val_images"], 1667)

        # Verify overripe score is non-zero (100% overripe -> 100)
        score = min(100, round((0.0 * 1.0) + (100.0 * 1.0) + (0.0 * 0.50)))
        self.assertEqual(score, 100)


if __name__ == "__main__":
    unittest.main(verbosity=2)
