"""
Daily Ripeness Monitoring Tests:
- End-of-day prompt when Monitoring section hasn't been analysed today
- Ripeness never artificially increases with elapsed time
- Day-by-day measured trend & preservation of prior analyses
- Configurable harvest_ready_threshold_pct transitions section to Ready for Harvest
- Active harvest operations do NOT receive monitoring prompts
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


class TestDailyRipenessMonitoring(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.suffix = uuid.uuid4().hex[:6]
        val_dir = root_dir / "datasets" / "croppie_coffee" / "extracted" / "val" / "images"
        cls.val_img = sorted(list(val_dir.glob("*.jpg")))[0]

    def test_01_daily_monitoring_lifecycle(self):
        reg = self.client.post("/api/auth/register", json={
            "username": f"mon_{self.suffix}",
            "email": f"mon_{self.suffix}@estate.test",
            "password": "password123",
            "estate_name": "Monitoring Test Estate",
            "total_acres": 8.0,
            "num_sections": 2,
            "total_workers": 6,
        })
        self.assertEqual(reg.status_code, 201)
        hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        est = self.client.get("/api/estates/current", headers=hdr).json()
        sec_a, sec_b = est["sections"]

        # Set high harvest-ready threshold (90%) so Section A starts in Monitoring
        upd_set = self.client.put("/api/settings", headers=hdr, json={
            "freshness_days_limit": 3,
            "due_soon_days": 2,
            "default_confidence_threshold": 0.25,
            "harvest_ready_threshold_pct": 90.0,
        })
        self.assertEqual(upd_set.status_code, 200)

        # Upload analysis for Section A and backdate it by 1 day (yesterday)
        img_bytes = self.val_img.read_bytes()
        up = self.client.post(
            "/api/analysis/upload",
            headers=hdr,
            data={"section_id": str(sec_a["id"]), "confidence_threshold": "0.25", "analysis_mode": "branch"},
            files=[("files", (self.val_img.name, img_bytes, "image/jpeg"))],
        )
        self.assertEqual(up.status_code, 200)

        with SessionLocal() as db:
            rec = db.query(ImageAnalysis).filter(ImageAnalysis.section_id == sec_a["id"]).first()
            # Force monitoring-level counts (30 red, 70 green = 30% ripe) from yesterday
            rec.red_count = 30
            rec.green_count = 70
            rec.yellow_count = 0
            rec.dark_brown_count = 0
            rec.total_cherries = 100
            rec.analyzed_at = datetime.utcnow() - timedelta(days=1)
            db.commit()

        # Verify: Section A is in Monitoring, daily_monitoring_due=True, ripe_pct still 30.0% (never inflated by time!)
        est_yest = self.client.get("/api/estates/current", headers=hdr).json()
        s_a = next(s for s in est_yest["sections"] if s["id"] == sec_a["id"])
        self.assertTrue(s_a["is_monitoring"])
        self.assertTrue(s_a["daily_monitoring_due"])
        self.assertTrue(s_a["pending_reanalysis"])
        self.assertEqual(s_a["latest_analysis"]["red_pct"], 30.0)

        # Re-analyse Section A today with a real image -> clears daily_monitoring_due and records 2-day trend
        up2 = self.client.post(
            "/api/analysis/upload",
            headers=hdr,
            data={"section_id": str(sec_a["id"]), "confidence_threshold": "0.25", "analysis_mode": "branch"},
            files=[("files", (self.val_img.name, img_bytes, "image/jpeg"))],
        )
        self.assertEqual(up2.status_code, 200)

        det_a = self.client.get(f"/api/estates/sections/{sec_a['id']}", headers=hdr).json()
        self.assertFalse(det_a["section"]["daily_monitoring_due"])
        self.assertEqual(len(det_a["history"]), 2)
        self.assertEqual(len(det_a["daily_trend"]), 2)
        self.assertIsNotNone(det_a["daily_trend"][1]["delta_ripe_from_prev_day"])

        # Lower harvest-ready threshold to 40% -> Section A (if >=40% ripe) transitions to Ready for Harvest
        ripe_now = det_a["section"]["latest_analysis"]["red_pct"]
        self.client.put("/api/settings", headers=hdr, json={
            "freshness_days_limit": 3,
            "due_soon_days": 2,
            "default_confidence_threshold": 0.25,
            "harvest_ready_threshold_pct": max(20.0, ripe_now - 5.0),
        })
        det_ready = self.client.get(f"/api/estates/sections/{sec_a['id']}", headers=hdr).json()
        self.assertEqual(det_ready["section"]["harvest_priority"], "Ready for Harvest")
        self.assertFalse(det_ready["section"]["is_monitoring"])

        # Section B with active harvest operation (manual override) must NOT receive monitoring prompts
        op_b = self.client.post("/api/harvest/operations", headers=hdr, json={
            "section_id": sec_b["id"], "start_immediately": True, "manual_override": True
        })
        self.assertEqual(op_b.status_code, 201)
        est_act = self.client.get("/api/estates/current", headers=hdr).json()
        s_b = next(s for s in est_act["sections"] if s["id"] == sec_b["id"])
        self.assertFalse(s_b["is_monitoring"])
        self.assertFalse(s_b["daily_monitoring_due"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
