from datetime import date, datetime
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.user import User
from app.models.estate import Section
from app.models.operations import Worker, WorkerAttendance, WorkerAssignmentHistory
from app.routes.estates import _get_user_estate
from app.services.estate_service import get_available_worker_count

router = APIRouter(prefix="/api/workers", tags=["Worker Management"])


class WorkerCreateRequest(BaseModel):
    name: str
    phone: Optional[str] = ""
    worker_code: Optional[str] = None
    employment_status: Optional[str] = "active"
    current_section_id: Optional[int] = None


class WorkerUpdateRequest(BaseModel):
    name: Optional[str] = None
    phone: Optional[str] = None
    employment_status: Optional[str] = None


class AttendanceItemRequest(BaseModel):
    worker_id: int
    status: str  # 'present' | 'absent' | 'half_day' | 'leave'
    attendance_date: Optional[date] = None
    notes: Optional[str] = None


class AssignWorkerRequest(BaseModel):
    section_id: Optional[int] = None  # None = unassign
    notes: Optional[str] = None


def _sync_section_worker_counts(db: Session, estate_id: int):
    sections = db.query(Section).filter(Section.estate_id == estate_id).all()
    for sec in sections:
        cnt = db.query(Worker).filter(
            Worker.current_section_id == sec.id,
            Worker.employment_status == "active",
        ).count()
        sec.available_workers = cnt


@router.get("")
def list_workers(
    attendance_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    target_date = attendance_date or date.today()

    workers = db.query(Worker).filter(Worker.estate_id == estate.id).order_by(Worker.id).all()
    sections = {s.id: s.name for s in db.query(Section).filter(Section.estate_id == estate.id).all()}
    att_map = {
        a.worker_id: a
        for a in db.query(WorkerAttendance).filter(
            WorkerAttendance.estate_id == estate.id,
            WorkerAttendance.attendance_date == target_date,
        ).all()
    }

    items = []
    for w in workers:
        att = att_map.get(w.id)
        items.append({
            "id": w.id,
            "worker_code": w.worker_code,
            "name": w.name,
            "phone": w.phone,
            "employment_status": w.employment_status,
            "current_section_id": w.current_section_id,
            "current_section_name": sections.get(w.current_section_id) if w.current_section_id else None,
            "attendance_status": att.status if att else "present",
            "attendance_recorded": att is not None,
            "created_at": w.created_at.isoformat(),
        })

    stats = get_available_worker_count(db, estate)
    return {
        "date": target_date.isoformat(),
        "summary": stats,
        "workers": items,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_worker(
    req: WorkerCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    if not req.name.strip():
        raise HTTPException(status_code=400, detail="Worker name is required.")

    if req.current_section_id is not None:
        sec = db.query(Section).filter(Section.id == req.current_section_id, Section.estate_id == estate.id).first()
        if not sec:
            raise HTTPException(status_code=404, detail="Selected section not found in your estate.")

    count = db.query(Worker).filter(Worker.estate_id == estate.id).count()
    code = (req.worker_code or "").strip() or f"W-{count + 1:03d}"

    worker = Worker(
        user_id=current_user.id,
        estate_id=estate.id,
        worker_code=code,
        name=req.name.strip(),
        phone=(req.phone or "").strip(),
        employment_status=req.employment_status or "active",
        current_section_id=req.current_section_id,
    )
    db.add(worker)
    db.commit()
    db.refresh(worker)

    if req.current_section_id is not None:
        sec_obj = db.query(Section).filter(Section.id == req.current_section_id).first()
        db.add(WorkerAssignmentHistory(
            worker_id=worker.id,
            estate_id=estate.id,
            section_id=req.current_section_id,
            section_name=sec_obj.name if sec_obj else None,
            notes="Initial assignment",
        ))
        _sync_section_worker_counts(db, estate.id)
        db.commit()

    return {"id": worker.id, "worker_code": worker.worker_code, "name": worker.name}


@router.put("/{worker_id}")
def update_worker(
    worker_id: int,
    req: WorkerUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    worker = db.query(Worker).filter(Worker.id == worker_id, Worker.estate_id == estate.id).first()
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")

    if req.name is not None and req.name.strip():
        worker.name = req.name.strip()
    if req.phone is not None:
        worker.phone = req.phone.strip()
    if req.employment_status in ("active", "inactive"):
        worker.employment_status = req.employment_status
        if req.employment_status == "inactive":
            worker.current_section_id = None

    _sync_section_worker_counts(db, estate.id)
    db.commit()
    return {"message": "Worker updated successfully"}


@router.delete("/{worker_id}")
def delete_worker(
    worker_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    worker = db.query(Worker).filter(Worker.id == worker_id, Worker.estate_id == estate.id).first()
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")

    db.delete(worker)
    db.commit()
    _sync_section_worker_counts(db, estate.id)
    db.commit()
    return {"message": "Worker removed successfully"}


@router.post("/attendance")
def record_attendance(
    req: AttendanceItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    worker = db.query(Worker).filter(Worker.id == req.worker_id, Worker.estate_id == estate.id).first()
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")
    if req.status not in ("present", "absent", "half_day", "leave"):
        raise HTTPException(status_code=400, detail="Invalid attendance status.")

    target_date = req.attendance_date or date.today()
    existing = db.query(WorkerAttendance).filter(
        WorkerAttendance.worker_id == worker.id,
        WorkerAttendance.attendance_date == target_date,
    ).first()

    if existing:
        existing.status = req.status
        existing.notes = req.notes
        existing.recorded_at = datetime.utcnow()
    else:
        db.add(WorkerAttendance(
            worker_id=worker.id,
            estate_id=estate.id,
            attendance_date=target_date,
            status=req.status,
            notes=req.notes,
        ))
    db.commit()
    return {"message": "Attendance recorded", "worker_id": worker.id, "status": req.status, "date": target_date.isoformat()}


@router.post("/{worker_id}/assign")
def assign_worker(
    worker_id: int,
    req: AssignWorkerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    worker = db.query(Worker).filter(Worker.id == worker_id, Worker.estate_id == estate.id).first()
    if not worker:
        raise HTTPException(status_code=404, detail="Worker not found")
    if worker.employment_status != "active" and req.section_id is not None:
        raise HTTPException(status_code=400, detail="Cannot assign an inactive worker to a section.")

    sec_name = None
    if req.section_id is not None:
        sec = db.query(Section).filter(Section.id == req.section_id, Section.estate_id == estate.id).first()
        if not sec:
            raise HTTPException(status_code=404, detail="Section not found in your estate.")
        sec_name = sec.name

    worker.current_section_id = req.section_id
    db.add(WorkerAssignmentHistory(
        worker_id=worker.id,
        estate_id=estate.id,
        section_id=req.section_id,
        section_name=sec_name or "Unassigned",
        notes=req.notes or ("Assigned to " + sec_name if sec_name else "Unassigned from section"),
    ))
    db.commit()
    _sync_section_worker_counts(db, estate.id)
    db.commit()
    return {"message": "Assignment updated", "section_id": req.section_id, "section_name": sec_name}


@router.get("/history")
def get_worker_history(
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    workers = {w.id: w for w in db.query(Worker).filter(Worker.estate_id == estate.id).all()}

    assignments = (
        db.query(WorkerAssignmentHistory)
        .filter(WorkerAssignmentHistory.estate_id == estate.id)
        .order_by(WorkerAssignmentHistory.assigned_at.desc())
        .limit(limit)
        .all()
    )
    attendance = (
        db.query(WorkerAttendance)
        .filter(WorkerAttendance.estate_id == estate.id)
        .order_by(WorkerAttendance.attendance_date.desc(), WorkerAttendance.recorded_at.desc())
        .limit(limit)
        .all()
    )

    return {
        "assignment_history": [
            {
                "id": a.id,
                "worker_id": a.worker_id,
                "worker_name": workers[a.worker_id].name if a.worker_id in workers else "Unknown",
                "worker_code": workers[a.worker_id].worker_code if a.worker_id in workers else "",
                "section_id": a.section_id,
                "section_name": a.section_name,
                "assigned_at": a.assigned_at.isoformat(),
                "notes": a.notes,
            }
            for a in assignments
        ],
        "attendance_records": [
            {
                "id": att.id,
                "worker_id": att.worker_id,
                "worker_name": workers[att.worker_id].name if att.worker_id in workers else "Unknown",
                "attendance_date": att.attendance_date.isoformat(),
                "status": att.status,
                "notes": att.notes,
            }
            for att in attendance
        ],
    }
