import csv
import io
from datetime import datetime, date
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.user import User
from app.models.estate import Section
from app.models.operations import (
    HarvestOperation,
    HarvestDailyLog,
    OperationWorkerAssignment,
    Worker,
    WorkerAssignmentHistory,
)
from app.routes.estates import _get_user_estate
from app.routes.workers import _sync_section_worker_counts
from app.services.harvest_service import serialize_operation

router = APIRouter(prefix="/api/harvest", tags=["Harvest Operations"])

VALID_STATUSES = {"not_started", "ready_to_start", "in_progress", "paused", "completed"}


class OperationCreateRequest(BaseModel):
    section_id: int
    expected_target_kg: Optional[float] = Field(default=None, gt=0)
    start_immediately: bool = True
    manual_override: bool = False
    notes: Optional[str] = None


class OperationStatusRequest(BaseModel):
    status: str
    manual_override: bool = False
    release_workers: bool = True
    notes: Optional[str] = None


class DailyLogCreateRequest(BaseModel):
    log_date: Optional[date] = None
    workers_present: int = Field(ge=0)
    workers_absent: int = Field(default=0, ge=0)
    quantity_kg: float = Field(ge=0)
    working_hours: float = Field(default=8.0, gt=0, le=24)
    notes: Optional[str] = None


@router.get("/operations")
def list_operations(
    section_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    sections = {s.id: s for s in db.query(Section).filter(Section.estate_id == estate.id).all()}

    query = db.query(HarvestOperation).filter(HarvestOperation.estate_id == estate.id)
    if section_id is not None:
        query = query.filter(HarvestOperation.section_id == section_id)
    if status_filter is not None:
        query = query.filter(HarvestOperation.status == status_filter)

    ops = query.order_by(HarvestOperation.created_at.desc()).all()
    items = [serialize_operation(db, op, sections.get(op.section_id)) for op in ops]

    total_harvested = round(sum(i["actual_harvested_kg"] for i in items), 2)
    current_cycle_harvested = round(
        sum(i["actual_harvested_kg"] for i in items if i["status"] in ("in_progress", "paused", "ready_to_start", "not_started")),
        2,
    )
    in_progress = sum(1 for i in items if i["status"] == "in_progress")
    paused = sum(1 for i in items if i["status"] == "paused")
    completed = sum(1 for i in items if i["status"] == "completed")
    awaiting = sum(1 for i in items if i["status"] in ("not_started", "ready_to_start"))

    return {
        "summary": {
            "total_operations": len(items),
            "in_progress": in_progress,
            "paused": paused,
            "completed": completed,
            "awaiting_start": awaiting,
            "current_cycle_harvested_kg": current_cycle_harvested,
            "total_harvested_kg": total_harvested,
        },
        "operations": items,
    }


@router.post("/operations", status_code=status.HTTP_201_CREATED)
def create_operation(
    req: OperationCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    section = db.query(Section).filter(
        Section.id == req.section_id,
        Section.estate_id == estate.id,
    ).first()
    if not section:
        raise HTTPException(status_code=404, detail="Section not found in your estate.")

    # Prevent concurrent active operation on the same section
    active_existing = db.query(HarvestOperation).filter(
        HarvestOperation.section_id == section.id,
        HarvestOperation.status.in_(["not_started", "ready_to_start", "in_progress", "paused"]),
    ).first()
    if active_existing:
        raise HTTPException(
            status_code=400,
            detail=f"{section.name} already has an active harvest operation (#{active_existing.id}, status={active_existing.status}). Complete it before starting a new cycle.",
        )

    # Require post-harvest re-analysis before starting a new cycle (unless manual override)
    last_completed = db.query(HarvestOperation).filter(
        HarvestOperation.section_id == section.id,
        HarvestOperation.status == "completed",
    ).order_by(HarvestOperation.created_at.desc()).first()
    if last_completed and last_completed.needs_reanalysis and not req.manual_override:
        raise HTTPException(
            status_code=400,
            detail=f"{section.name} completed Cycle #{last_completed.cycle_number} and requires fresh ripeness re-analysis before starting the next harvest cycle.",
        )

    next_cycle_num = db.query(HarvestOperation).filter(HarvestOperation.section_id == section.id).count() + 1

    assigned_workers = db.query(Worker).filter(
        Worker.current_section_id == section.id,
        Worker.employment_status == "active",
    ).all()

    if req.start_immediately and len(assigned_workers) == 0 and not req.manual_override:
        raise HTTPException(
            status_code=400,
            detail=f"Cannot start harvesting for {section.name}: 0 workers assigned. Confirm labour allocation first or enable manual override.",
        )

    init_status = "in_progress" if req.start_immediately else ("ready_to_start" if assigned_workers else "not_started")
    try:
        op = HarvestOperation(
            user_id=current_user.id,
            estate_id=estate.id,
            section_id=section.id,
            cycle_number=next_cycle_num,
            status=init_status,
            expected_target_kg=req.expected_target_kg,
            actual_harvested_kg=0.0,
            assigned_workers_snapshot=len(assigned_workers),
            manual_override_used=req.manual_override,
            needs_reanalysis=False,
            start_date=datetime.utcnow() if init_status == "in_progress" else None,
            notes=req.notes,
        )
        db.add(op)
        db.flush()

        for w in assigned_workers:
            db.add(OperationWorkerAssignment(
                operation_id=op.id,
                worker_id=w.id,
                is_active=True,
            ))
        db.commit()
        db.refresh(op)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Could not create harvest operation: {exc}")

    return serialize_operation(db, op, section)


@router.post("/operations/{operation_id}/status")
def update_operation_status(
    operation_id: int,
    req: OperationStatusRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    op = db.query(HarvestOperation).filter(
        HarvestOperation.id == operation_id,
        HarvestOperation.estate_id == estate.id,
    ).first()
    if not op:
        raise HTTPException(status_code=404, detail="Harvest operation not found.")
    if req.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status '{req.status}'.")

    section = db.query(Section).filter(Section.id == op.section_id).first()

    try:
        if req.status == "in_progress":
            assigned_cnt = db.query(Worker).filter(
                Worker.current_section_id == op.section_id,
                Worker.employment_status == "active",
            ).count()
            if assigned_cnt == 0 and not req.manual_override:
                raise HTTPException(
                    status_code=400,
                    detail="Cannot start harvesting with 0 assigned workers unless manual override is enabled.",
                )
            if op.start_date is None:
                op.start_date = datetime.utcnow()
            op.manual_override_used = op.manual_override_used or req.manual_override
            op.assigned_workers_snapshot = max(op.assigned_workers_snapshot, assigned_cnt)

        elif req.status == "completed":
            op.completed_at = datetime.utcnow()
            op.needs_reanalysis = True
            # Release workers assigned to this section so they are free for reallocation
            section_workers = db.query(Worker).filter(
                Worker.current_section_id == op.section_id,
                Worker.employment_status == "active",
            ).all()
            for w in section_workers:
                w.current_section_id = None
                db.add(WorkerAssignmentHistory(
                    worker_id=w.id,
                    estate_id=estate.id,
                    section_id=None,
                    section_name="Unassigned",
                    notes=f"Released upon completion of Harvest Operation #{op.id} ({section.name if section else ''})",
                ))
            db.query(OperationWorkerAssignment).filter(
                OperationWorkerAssignment.operation_id == op.id,
                OperationWorkerAssignment.is_active == True,
            ).update({"is_active": False, "released_at": datetime.utcnow()})
            _sync_section_worker_counts(db, estate.id)

        elif req.status == "paused" and req.release_workers:
            section_workers = db.query(Worker).filter(
                Worker.current_section_id == op.section_id,
                Worker.employment_status == "active",
            ).all()
            for w in section_workers:
                w.current_section_id = None
                db.add(WorkerAssignmentHistory(
                    worker_id=w.id,
                    estate_id=estate.id,
                    section_id=None,
                    section_name="Unassigned",
                    notes=f"Released while Harvest Operation #{op.id} paused",
                ))
            db.query(OperationWorkerAssignment).filter(
                OperationWorkerAssignment.operation_id == op.id,
                OperationWorkerAssignment.is_active == True,
            ).update({"is_active": False, "released_at": datetime.utcnow()})
            _sync_section_worker_counts(db, estate.id)

        op.status = req.status
        if req.notes:
            op.notes = req.notes
        db.commit()
        db.refresh(op)
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to update operation status: {exc}")

    return serialize_operation(db, op, section)


@router.post("/operations/{operation_id}/logs", status_code=status.HTTP_201_CREATED)
def add_daily_harvest_log(
    operation_id: int,
    req: DailyLogCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    op = db.query(HarvestOperation).filter(
        HarvestOperation.id == operation_id,
        HarvestOperation.estate_id == estate.id,
    ).first()
    if not op:
        raise HTTPException(status_code=404, detail="Harvest operation not found.")

    try:
        log = HarvestDailyLog(
            operation_id=op.id,
            user_id=current_user.id,
            estate_id=estate.id,
            section_id=op.section_id,
            log_date=req.log_date or date.today(),
            workers_present=req.workers_present,
            workers_absent=req.workers_absent,
            quantity_kg=round(req.quantity_kg, 2),
            working_hours=req.working_hours,
            notes=req.notes,
        )
        db.add(log)
        db.flush()

        # Recalculate total harvested kg from all logs on this operation
        all_logs = db.query(HarvestDailyLog).filter(HarvestDailyLog.operation_id == op.id).all()
        op.actual_harvested_kg = round(sum(l.quantity_kg for l in all_logs), 2)
        if op.status in ("not_started", "ready_to_start"):
            op.status = "in_progress"
            if op.start_date is None:
                op.start_date = datetime.utcnow()

        db.commit()
        db.refresh(op)
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to save daily log: {exc}")

    section = db.query(Section).filter(Section.id == op.section_id).first()
    return serialize_operation(db, op, section)


@router.get("/logs")
def get_all_daily_logs(
    section_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: int = 200,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    sections = {s.id: s.name for s in db.query(Section).filter(Section.estate_id == estate.id).all()}

    query = db.query(HarvestDailyLog).filter(HarvestDailyLog.estate_id == estate.id)
    if section_id is not None:
        query = query.filter(HarvestDailyLog.section_id == section_id)
    if start_date is not None:
        query = query.filter(HarvestDailyLog.log_date >= start_date)
    if end_date is not None:
        query = query.filter(HarvestDailyLog.log_date <= end_date)

    logs = query.order_by(HarvestDailyLog.log_date.desc(), HarvestDailyLog.id.desc()).limit(limit).all()

    return {
        "count": len(logs),
        "total_kg": round(sum(l.quantity_kg for l in logs), 2),
        "logs": [
            {
                "id": l.id,
                "operation_id": l.operation_id,
                "section_id": l.section_id,
                "section_name": sections.get(l.section_id, f"Section #{l.section_id}"),
                "log_date": l.log_date.isoformat(),
                "workers_present": l.workers_present,
                "workers_absent": l.workers_absent,
                "quantity_kg": l.quantity_kg,
                "working_hours": l.working_hours,
                "notes": l.notes,
            }
            for l in logs
        ],
    }


@router.get("/logs/export")
def export_daily_logs_csv(
    section_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = get_all_daily_logs(section_id, start_date, end_date, limit=500, current_user=current_user, db=db)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Log ID", "Operation ID", "Date", "Section",
        "Workers Present", "Workers Absent", "Harvested (kg)", "Working Hours", "Notes"
    ])
    for r in data["logs"]:
        writer.writerow([
            r["id"], r["operation_id"], r["log_date"], r["section_name"],
            r["workers_present"], r["workers_absent"], r["quantity_kg"], r["working_hours"], r["notes"] or ""
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=coffee_estate_harvest_logs.csv"},
    )


@router.delete("/logs/{log_id}")
def delete_daily_harvest_log(
    log_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete an erroneous daily harvest log and recalculate operation totals."""
    estate = _get_user_estate(db, current_user)
    log = db.query(HarvestDailyLog).filter(
        HarvestDailyLog.id == log_id,
        HarvestDailyLog.estate_id == estate.id,
    ).first()
    if not log:
        raise HTTPException(status_code=404, detail="Harvest log not found.")

    op = db.query(HarvestOperation).filter(HarvestOperation.id == log.operation_id).first()
    try:
        db.delete(log)
        db.flush()
        if op:
            remaining_logs = db.query(HarvestDailyLog).filter(HarvestDailyLog.operation_id == op.id).all()
            op.actual_harvested_kg = round(sum(l.quantity_kg for l in remaining_logs), 2)
        db.commit()
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Failed to delete harvest log: {exc}")

    return {"message": "Daily harvest log deleted and totals recalculated."}
