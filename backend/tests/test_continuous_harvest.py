"""
End-to-End Continuous Harvest Management Cycle QA Test
Tests all 14 steps of the continuous harvest, worker sync, daily logs,
post-harvest re-analysis, and labour reallocation workflow.
"""

import sys
import uuid
import unittest
from datetime import date, timedelta
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
root_dir = backend_dir.parent
sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient
from app.main import app


class TestContinuousHarvestCycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)
        cls.suffix = uuid.uuid4().hex[:6]
        val_dir = root_dir / "datasets" / "croppie_coffee" / "extracted" / "val" / "images"
        imgs = list(val_dir.glob("*.jpg"))
        cls.sample_img_path = imgs[0] if imgs else None

    def test_01_continuous_harvest_cycle(self):
        # 1. Register estate with 10 workers and 4 sections
        reg = self.client.post("/api/auth/register", json={
            "username": f"harv_{self.suffix}",
            "email": f"harv_{self.suffix}@estate.test",
            "password": "password123",
            "estate_name": "Continuous Harvest Estate",
            "total_acres": 12.0,
            "num_sections": 4,
            "total_workers": 10,
            "coffee_variety": "Arabica (Selection 795)",
        })
        self.assertEqual(reg.status_code, 201, reg.text)
        hdr = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # Verify 10 actual Worker records were auto-provisioned
        w_res = self.client.get("/api/workers", headers=hdr).json()
        self.assertEqual(w_res["summary"]["total_workers"], 10)
        self.assertEqual(w_res["summary"]["available_workers"], 10)

        est = self.client.get("/api/estates/current", headers=hdr).json()
        sec_a, sec_b, sec_c, sec_d = est["sections"]

        # 2. Analyse Section A & Section B with real Faster R-CNN inference
        self.assertIsNotNone(self.sample_img_path, "Validation image required for E2E test")
        img_bytes = self.sample_img_path.read_bytes()
        for sec in (sec_a, sec_b):
            up = self.client.post(
                "/api/analysis/upload",
                headers=hdr,
                data={"section_id": str(sec["id"]), "confidence_threshold": "0.25", "analysis_mode": "branch"},
                files={"files": (self.sample_img_path.name, img_bytes, "image/jpeg")},
            )
            self.assertEqual(up.status_code, 200, up.text)

        # 3. Generate labour recommendations & confirm actual worker assignments
        rec1 = self.client.post("/api/labour/recommend", headers=hdr, json={"allow_outdated_override": False}).json()
        self.assertEqual(rec1["total_recommended_workers"], 10)

        conf1 = self.client.post("/api/labour/confirm", headers=hdr, json={
            "allocations": [
                {"section_id": sec_a["id"], "assigned_workers": 6},
                {"section_id": sec_b["id"], "assigned_workers": 4},
                {"section_id": sec_c["id"], "assigned_workers": 0},
                {"section_id": sec_d["id"], "assigned_workers": 0},
            ],
            "allow_outdated_override": False,
            "apply_to_workers": True,
        })
        self.assertEqual(conf1.status_code, 200, conf1.text)

        # 4. Verify real worker synchronization across Workers, Sections, and Labour
        est_after = self.client.get("/api/estates/current", headers=hdr).json()
        sec_map = {s["id"]: s for s in est_after["sections"]}
        self.assertEqual(sec_map[sec_a["id"]]["assigned_workers"], 6)
        self.assertEqual(sec_map[sec_b["id"]]["assigned_workers"], 4)

        # Starting Section C (0 workers) without manual_override must fail with 400
        bad_op = self.client.post("/api/harvest/operations", headers=hdr, json={
            "section_id": sec_c["id"],
            "start_immediately": True,
            "manual_override": False,
        })
        self.assertEqual(bad_op.status_code, 400)

        # 5. Start harvesting for Section A with target 100 kg
        op_res = self.client.post("/api/harvest/operations", headers=hdr, json={
            "section_id": sec_a["id"],
            "expected_target_kg": 100.0,
            "start_immediately": True,
            "notes": "Pass 1 selective picking",
        })
        self.assertEqual(op_res.status_code, 201, op_res.text)
        op_id = op_res.json()["id"]
        self.assertEqual(op_res.json()["status"], "in_progress")

        # 6. Record two daily harvest logs (40 kg + 35 kg = 75 kg)
        today_str = date.today().isoformat()
        yest_str = (date.today() - timedelta(days=1)).isoformat()
        self.client.post(f"/api/harvest/operations/{op_id}/logs", headers=hdr, json={
            "log_date": yest_str, "workers_present": 6, "workers_absent": 0, "quantity_kg": 40.0, "working_hours": 8.0
        })
        log2 = self.client.post(f"/api/harvest/operations/{op_id}/logs", headers=hdr, json={
            "log_date": today_str, "workers_present": 5, "workers_absent": 1, "quantity_kg": 35.0, "working_hours": 7.5
        })
        self.assertEqual(log2.status_code, 201, log2.text)
        op_data = log2.json()
        self.assertEqual(op_data["actual_harvested_kg"], 75.0)
        self.assertEqual(op_data["remaining_kg"], 25.0)
        self.assertEqual(op_data["progress_pct"], 75.0)
        self.assertEqual(op_data["total_working_days"], 2)
        self.assertEqual(op_data["total_worker_days"], 11)

        # 7. Complete Section A operation -> releases workers & sets needs_reanalysis=True
        comp = self.client.post(f"/api/harvest/operations/{op_id}/status", headers=hdr, json={
            "status": "completed", "release_workers": True
        })
        self.assertEqual(comp.status_code, 200, comp.text)
        self.assertTrue(comp.json()["needs_reanalysis"])
        self.assertEqual(comp.json()["assigned_workers_live"], 0)

        # 8. Continuous Labour Reallocation: Section A is excluded (needs_reanalysis), workers shift to Section B
        rec2 = self.client.post("/api/labour/recommend", headers=hdr, json={"allow_outdated_override": False}).json()
        rec2_map = {s["section_id"]: s for s in rec2["sections"]}
        self.assertFalse(rec2_map[sec_a["id"]]["eligible"])
        self.assertEqual(rec2_map[sec_b["id"]]["recommended_workers"], 10)
        self.assertEqual(rec2_map[sec_b["id"]]["move_delta"], 6)

        # 9. Re-analyse Section A -> clears needs_reanalysis & computes ripeness comparison
        reup = self.client.post(
            "/api/analysis/upload",
            headers=hdr,
            data={"section_id": str(sec_a["id"]), "confidence_threshold": "0.25", "analysis_mode": "branch"},
            files={"files": (self.sample_img_path.name, img_bytes, "image/jpeg")},
        )
        self.assertEqual(reup.status_code, 200)

        det_a = self.client.get(f"/api/estates/sections/{sec_a['id']}", headers=hdr).json()
        self.assertIsNotNone(det_a["ripeness_comparison"])
        self.assertFalse(det_a["harvest_operations"][0]["needs_reanalysis"])

        # 10. Dashboard & Reports reflect Cycle #1 completed: current_cycle=0, cumulative=75
        ov = self.client.get("/api/analytics/overview", headers=hdr).json()
        self.assertEqual(ov["harvest_summary"]["current_cycle_harvested_kg"], 0.0)
        self.assertEqual(ov["harvest_summary"]["total_harvested_kg"], 75.0)
        self.assertEqual(ov["harvest_summary"]["completed_operations_count"], 1)

        logs_rep = self.client.get("/api/harvest/logs", headers=hdr).json()
        self.assertEqual(logs_rep["total_kg"], 75.0)

        # 11. Consecutive Cycle #2: reassign workers to Section A and start Cycle #2
        conf2 = self.client.post("/api/labour/confirm", headers=hdr, json={
            "allocations": [
                {"section_id": sec_a["id"], "assigned_workers": 5},
                {"section_id": sec_b["id"], "assigned_workers": 5},
                {"section_id": sec_c["id"], "assigned_workers": 0},
                {"section_id": sec_d["id"], "assigned_workers": 0},
            ],
            "allow_outdated_override": False,
            "apply_to_workers": True,
        })
        self.assertEqual(conf2.status_code, 200)

        op2_res = self.client.post("/api/harvest/operations", headers=hdr, json={
            "section_id": sec_a["id"],
            "expected_target_kg": 60.0,
            "start_immediately": True,
            "notes": "Cycle 2 second pass",
        })
        self.assertEqual(op2_res.status_code, 201, op2_res.text)
        op2_id = op2_res.json()["id"]
        self.assertEqual(op2_res.json()["cycle_number"], 2)
        self.assertEqual(op2_res.json()["actual_harvested_kg"], 0.0)

        # Log 25 kg in Cycle #2 -> current_cycle=25, cumulative=100, Cycle #1 untouched at 75
        log_c2 = self.client.post(f"/api/harvest/operations/{op2_id}/logs", headers=hdr, json={
            "log_date": today_str, "workers_present": 5, "workers_absent": 0, "quantity_kg": 25.0, "working_hours": 6.0
        })
        self.assertEqual(log_c2.status_code, 201)
        self.assertEqual(log_c2.json()["actual_harvested_kg"], 25.0)

        ov2 = self.client.get("/api/analytics/overview", headers=hdr).json()
        self.assertEqual(ov2["harvest_summary"]["current_cycle_harvested_kg"], 25.0)
        self.assertEqual(ov2["harvest_summary"]["total_harvested_kg"], 100.0)

        ops_a = self.client.get(f"/api/harvest/operations?section_id={sec_a['id']}", headers=hdr).json()["operations"]
        self.assertEqual(len(ops_a), 2)
        c1 = next(o for o in ops_a if o["cycle_number"] == 1)
        c2 = next(o for o in ops_a if o["cycle_number"] == 2)
        self.assertEqual(c1["actual_harvested_kg"], 75.0)
        self.assertEqual(len(c1["daily_logs"]), 2)
        self.assertEqual(c2["actual_harvested_kg"], 25.0)
        self.assertEqual(len(c2["daily_logs"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
