import json
from datetime import datetime, date
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.user import User
from app.models.estate import Section
from app.models.operations import Worker, WorkerAttendance, LabourAllocation, WorkerAssignmentHistory
from app.routes.estates import _get_user_estate
from app.routes.workers import _sync_section_worker_counts
from app.services.estate_service import get_or_create_settings, get_available_worker_count
from app.services.labour_service import generate_labour_recommendation

router = APIRouter(prefix="/api/labour", tags=["Labour Optimisation"])


class RecommendRequest(BaseModel):
    allow_outdated_override: bool = False
    override_reason: Optional[str] = None


class SectionAllocationInput(BaseModel):
    section_id: int
    assigned_workers: int = Field(ge=0)


class ConfirmAllocationRequest(BaseModel):
    allocations: List[SectionAllocationInput]
    allow_outdated_override: bool = False
    override_reason: Optional[str] = None
    apply_to_workers: bool = True


def _ensure_worker_roster(db: Session, estate_id: int, user_id: int, capacity: int):
    """If estate has capacity > 0 but no Worker rows yet, provision actual Worker rows."""
    existing = db.query(Worker).filter(Worker.estate_id == estate_id).count()
    if existing == 0 and capacity > 0:
        for i in range(capacity):
            db.add(Worker(
                user_id=user_id,
                estate_id=estate_id,
                worker_code=f"W-{i + 1:03d}",
                name=f"Worker {i + 1}",
                phone="",
                employment_status="active",
            ))
        db.flush()


@router.post("/recommend")
def recommend_labour(
    req: RecommendRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    return generate_labour_recommendation(
        db=db,
        estate=estate,
        user_id=current_user.id,
        allow_outdated_override=req.allow_outdated_override,
        override_reason=req.override_reason,
    )


@router.post("/confirm")
def confirm_labour_allocation(
    req: ConfirmAllocationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    cfg = get_or_create_settings(db, current_user.id)

    try:
        _ensure_worker_roster(db, estate.id, current_user.id, estate.total_workers or 0)
        worker_stats = get_available_worker_count(db, estate)
        available_workers = worker_stats["available_workers"]

        total_requested = sum(a.assigned_workers for a in req.allocations)
        if total_requested > available_workers:
            raise HTTPException(
                status_code=400,
                detail=f"Total assigned workers ({total_requested}) exceeds available present workforce ({available_workers}).",
            )

        rec = generate_labour_recommendation(
            db=db,
            estate=estate,
            user_id=current_user.id,
            allow_outdated_override=req.allow_outdated_override,
            override_reason=req.override_reason,
        )
        rec_map = {s["section_id"]: s for s in rec["sections"]}
        sections = {
            s.id: s
            for s in db.query(Section).filter(Section.estate_id == estate.id).all()
        }

        target_by_section = {}
        stored_rows = []
        for item in req.allocations:
            if item.section_id not in sections:
                raise HTTPException(status_code=404, detail=f"Section ID {item.section_id} not found in your estate.")
            if item.section_id in target_by_section:
                raise HTTPException(status_code=400, detail=f"Duplicate section ID {item.section_id} in allocation request.")
            target_by_section[item.section_id] = item.assigned_workers
            base_info = rec_map.get(item.section_id, {})
            stored_rows.append({
                "section_id": item.section_id,
                "section_name": sections[item.section_id].name,
                "ripe_pct": base_info.get("ripe_pct", 0.0),
                "overripe_pct": base_info.get("overripe_pct", 0.0),
                "freshness_status": base_info.get("freshness_status", "Unknown"),
                "recommended_workers": base_info.get("recommended_workers", 0),
                "assigned_workers": item.assigned_workers,
                "explanation": base_info.get("explanation", ""),
            })

        allocation_record = LabourAllocation(
            user_id=current_user.id,
            estate_id=estate.id,
            confirmed_at=datetime.utcnow(),
            status="overridden" if req.allow_outdated_override else "confirmed",
            total_available_workers=available_workers,
            total_allocated_workers=total_requested,
            freshness_days_limit=cfg.freshness_days_limit,
            override_used=req.allow_outdated_override,
            override_reason=req.override_reason,
            allocations_json=json.dumps(stored_rows),
        )
        db.add(allocation_record)
        db.flush()

        if req.apply_to_workers:
            today = date.today()
            todays_att = {
                a.worker_id: a.status
                for a in db.query(WorkerAttendance).filter(
                    WorkerAttendance.estate_id == estate.id,
                    WorkerAttendance.attendance_date == today,
                ).all()
            }
            active_workers = db.query(Worker).filter(
                Worker.estate_id == estate.id,
                Worker.employment_status == "active",
            ).order_by(Worker.id).all()

            present_workers = [
                w for w in active_workers
                if todays_att.get(w.id, "present") in ("present", "half_day")
            ]

            # Preserve existing section assignments first, then release surplus & fill deficits
            kept_worker_ids = set()
            for sec_id, needed in target_by_section.items():
                current_here = [w for w in present_workers if w.current_section_id == sec_id]
                for w in current_here[:needed]:
                    kept_worker_ids.add(w.id)

            # Release workers who are no longer kept on their old section
            free_pool = []
            for w in present_workers:
                if w.id not in kept_worker_ids:
                    if w.current_section_id is not None and w.current_section_id not in target_by_section:
                        pass
                    free_pool.append(w)

            # Assign from free_pool to sections with remaining demand
            pool_idx = 0
            for sec_id, needed in target_by_section.items():
                sec_name = sections[sec_id].name
                already_kept = sum(1 for w in present_workers if w.id in kept_worker_ids and w.current_section_id == sec_id)
                deficit = max(0, needed - already_kept)
                for _ in range(deficit):
                    if pool_idx >= len(free_pool):
                        break
                    w = free_pool[pool_idx]
                    pool_idx += 1
                    old_sec = w.current_section_id
                    w.current_section_id = sec_id
                    if old_sec != sec_id:
                        db.add(WorkerAssignmentHistory(
                            worker_id=w.id,
                            estate_id=estate.id,
                            section_id=sec_id,
                            section_name=sec_name,
                            allocation_id=allocation_record.id,
                            notes=f"Confirmed labour plan #{allocation_record.id}",
                        ))

            # Unassign any remaining workers in free_pool who are still pointing to a section
            while pool_idx < len(free_pool):
                w = free_pool[pool_idx]
                pool_idx += 1
                if w.current_section_id is not None:
                    w.current_section_id = None
                    db.add(WorkerAssignmentHistory(
                        worker_id=w.id,
                        estate_id=estate.id,
                        section_id=None,
                        section_name="Unassigned",
                        allocation_id=allocation_record.id,
                        notes=f"Released by labour plan #{allocation_record.id}",
                    ))

            _sync_section_worker_counts(db, estate.id)

        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to confirm allocation: {exc}")

    return {
        "message": "Labour allocation confirmed and worker assignments synchronized.",
        "allocation_id": allocation_record.id,
        "total_allocated_workers": total_requested,
        "available_workers": available_workers,
        "allocations": stored_rows,
    }


@router.get("/history")
def get_labour_history(
    limit: int = 30,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    records = (
        db.query(LabourAllocation)
        .filter(LabourAllocation.estate_id == estate.id)
        .order_by(LabourAllocation.created_at.desc())
        .limit(limit)
        .all()
    )
    out = []
    for r in records:
        try:
            allocs = json.loads(r.allocations_json)
        except Exception:
            allocs = []
        out.append({
            "id": r.id,
            "created_at": r.created_at.isoformat(),
            "confirmed_at": r.confirmed_at.isoformat() if r.confirmed_at else None,
            "status": r.status,
            "total_available_workers": r.total_available_workers,
            "total_allocated_workers": r.total_allocated_workers,
            "freshness_days_limit": r.freshness_days_limit,
            "override_used": r.override_used,
            "override_reason": r.override_reason,
            "allocations": allocs,
        })
    return out
