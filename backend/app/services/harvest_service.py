from typing import Dict, Any, List
from sqlalchemy.orm import Session

from app.models.estate import Section
from app.models.operations import (
    HarvestOperation,
    HarvestDailyLog,
    Worker,
)


def serialize_operation(db: Session, op: HarvestOperation, section: Section) -> Dict[str, Any]:
    logs = (
        db.query(HarvestDailyLog)
        .filter(HarvestDailyLog.operation_id == op.id)
        .order_by(HarvestDailyLog.log_date.desc(), HarvestDailyLog.id.desc())
        .all()
    )
    live_assigned = (
        db.query(Worker)
        .filter(Worker.current_section_id == op.section_id, Worker.employment_status == "active")
        .count()
    )

    total_kg = round(sum(l.quantity_kg for l in logs), 2)
    distinct_days = len({l.log_date for l in logs})
    total_worker_days = sum(l.workers_present for l in logs)
    avg_per_worker_day = round(total_kg / total_worker_days, 2) if total_worker_days > 0 else 0.0

    remaining_kg = None
    progress_pct = None
    if op.expected_target_kg is not None and op.expected_target_kg > 0:
        remaining_kg = round(max(0.0, op.expected_target_kg - total_kg), 2)
        progress_pct = round(min(100.0, (total_kg / op.expected_target_kg) * 100.0), 1)

    return {
        "id": op.id,
        "estate_id": op.estate_id,
        "section_id": op.section_id,
        "section_name": section.name if section else f"Section #{op.section_id}",
        "section_code": section.section_code if section else "",
        "cycle_number": getattr(op, "cycle_number", 1) or 1,
        "status": op.status,
        "expected_target_kg": op.expected_target_kg,
        "actual_harvested_kg": total_kg,
        "remaining_kg": remaining_kg,
        "progress_pct": progress_pct,
        "assigned_workers_live": live_assigned,
        "assigned_workers_snapshot": op.assigned_workers_snapshot,
        "manual_override_used": op.manual_override_used,
        "needs_reanalysis": op.needs_reanalysis,
        "total_working_days": distinct_days,
        "total_worker_days": total_worker_days,
        "avg_kg_per_worker_day": avg_per_worker_day,
        "start_date": op.start_date.isoformat() if op.start_date else None,
        "completed_at": op.completed_at.isoformat() if op.completed_at else None,
        "created_at": op.created_at.isoformat(),
        "notes": op.notes,
        "daily_logs": [
            {
                "id": l.id,
                "operation_id": l.operation_id,
                "section_id": l.section_id,
                "log_date": l.log_date.isoformat(),
                "workers_present": l.workers_present,
                "workers_absent": l.workers_absent,
                "quantity_kg": l.quantity_kg,
                "working_hours": l.working_hours,
                "notes": l.notes,
                "created_at": l.created_at.isoformat(),
            }
            for l in logs
        ],
    }
