from datetime import datetime, date
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.models.estate import Estate, Section
from app.models.analysis import ImageAnalysis
from app.models.operations import (
    Worker,
    WorkerAttendance,
    AppSettings,
    HarvestOperation,
    HarvestDailyLog,
    LabourAllocation,
)
from app.services.harvest_service import serialize_operation


SECTION_PALETTE = [
    "#15803d", "#0284c7", "#d97706", "#7c3aed",
    "#dc2626", "#0d9488", "#db2777", "#4f46e5",
]


def get_or_create_settings(db: Session, user_id: int) -> AppSettings:
    cfg = db.query(AppSettings).filter(AppSettings.user_id == user_id).first()
    if not cfg:
        cfg = AppSettings(
            user_id=user_id,
            freshness_days_limit=3,
            due_soon_days=2,
            default_confidence_threshold=0.25,
        )
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def compute_freshness(
    latest_analyzed_at: Optional[datetime],
    freshness_days_limit: int = 3,
    due_soon_days: int = 2,
) -> Tuple[str, Optional[float], bool]:
    """
    Dynamically compute analysis freshness from timestamp.
    Returns (status_label, days_since, is_fresh_for_labour).
    """
    if latest_analyzed_at is None:
        return "Not Analysed", None, False

    age_seconds = max(0.0, (datetime.utcnow() - latest_analyzed_at).total_seconds())
    age_days = round(age_seconds / 86400.0, 2)

    effective_due_soon = min(due_soon_days, max(1, freshness_days_limit - 1)) if freshness_days_limit > 1 else 0

    if age_days > float(freshness_days_limit):
        return "Outdated", age_days, False
    elif age_days > float(effective_due_soon):
        return "Due Soon", age_days, True
    else:
        return "Updated", age_days, True


def compute_evaluable_shares(analysis: ImageAnalysis) -> Dict[str, float]:
    """Compute evaluable percentages (excluding low_visibility_unsure) and corrected ripeness score."""
    eval_total = (
        (analysis.red_count or 0)
        + (analysis.yellow_count or 0)
        + (analysis.green_count or 0)
        + (analysis.dark_brown_count or 0)
    )
    if eval_total <= 0:
        return {
            "evaluable_cherries": 0,
            "evaluable_red_pct": 0.0,
            "evaluable_yellow_pct": 0.0,
            "evaluable_green_pct": 0.0,
            "evaluable_dark_brown_pct": 0.0,
            "plant_ripeness_score": 0,
        }

    red_p = round((analysis.red_count / eval_total) * 100.0, 1)
    yel_p = round((analysis.yellow_count / eval_total) * 100.0, 1)
    grn_p = round((analysis.green_count / eval_total) * 100.0, 1)
    brn_p = round((analysis.dark_brown_count / eval_total) * 100.0, 1)
    score = min(100, round(red_p * 1.0 + brn_p * 1.0 + yel_p * 0.50))

    return {
        "evaluable_cherries": eval_total,
        "evaluable_red_pct": red_p,
        "evaluable_yellow_pct": yel_p,
        "evaluable_green_pct": grn_p,
        "evaluable_dark_brown_pct": brn_p,
        "plant_ripeness_score": score,
    }


def compute_aggregated_section_shares(analyses: List[ImageAnalysis]) -> Optional[Dict[str, Any]]:
    """
    Pool cherry counts across all valid analyses in a section to compute
    accurate aggregated ripeness percentages and score.
    """
    valid = [
        a for a in analyses
        if ((a.red_count or 0) + (a.yellow_count or 0) + (a.green_count or 0) + (a.dark_brown_count or 0)) > 0
    ]
    if not valid:
        return None

    total_cherries = sum(a.total_cherries or 0 for a in valid)
    red_c = sum(a.red_count or 0 for a in valid)
    yel_c = sum(a.yellow_count or 0 for a in valid)
    grn_c = sum(a.green_count or 0 for a in valid)
    brn_c = sum(a.dark_brown_count or 0 for a in valid)
    low_c = sum(a.low_visibility_count or 0 for a in valid)

    eval_total = red_c + yel_c + grn_c + brn_c
    red_p = round((red_c / eval_total) * 100.0, 1)
    yel_p = round((yel_c / eval_total) * 100.0, 1)
    grn_p = round((grn_c / eval_total) * 100.0, 1)
    brn_p = round((brn_c / eval_total) * 100.0, 1)
    low_p = round((low_c / total_cherries) * 100.0, 1) if total_cherries > 0 else 0.0
    score = min(100, round(red_p * 1.0 + brn_p * 1.0 + yel_p * 0.50))

    return {
        "image_count": len(valid),
        "total_cherries": total_cherries,
        "evaluable_cherries": eval_total,
        "red_count": red_c,
        "yellow_count": yel_c,
        "green_count": grn_c,
        "dark_brown_count": brn_c,
        "low_visibility_count": low_c,
        "evaluable_red_pct": red_p,
        "evaluable_yellow_pct": yel_p,
        "evaluable_green_pct": grn_p,
        "evaluable_dark_brown_pct": brn_p,
        "low_visibility_pct": low_p,
        "plant_ripeness_score": score,
    }


def compute_harvest_priority_from_shares(
    shares: Optional[Dict[str, Any]],
    freshness_status: str,
    harvest_ready_threshold: float = 65.0,
) -> str:
    if shares is None:
        return "Needs Analysis"
    if freshness_status == "Outdated":
        return "Re-Analysis Required"
    if shares["evaluable_dark_brown_pct"] >= 15.0:
        return "Critical (Overripe Risk)"
    if shares["evaluable_red_pct"] >= harvest_ready_threshold or (shares["evaluable_red_pct"] + shares["evaluable_dark_brown_pct"]) >= (harvest_ready_threshold + 5.0):
        return "Ready for Harvest"
    if (shares["evaluable_red_pct"] + shares["evaluable_yellow_pct"]) >= 45.0:
        return "Medium (Approaching)"
    return "Low (Monitoring)"


def compute_harvest_priority(
    latest_analysis: Optional[ImageAnalysis],
    freshness_status: str,
) -> str:
    if latest_analysis is None:
        return "Needs Analysis"
    return compute_harvest_priority_from_shares(compute_evaluable_shares(latest_analysis), freshness_status)


def get_available_worker_count(db: Session, estate: Estate) -> Dict[str, int]:
    """
    Compute live worker counts for an estate.
    If individual worker records exist, uses active workers + today's attendance.
    Otherwise falls back to estate.total_workers capacity.
    """
    workers = db.query(Worker).filter(Worker.estate_id == estate.id).all()
    if not workers:
        cap = estate.total_workers or 0
        return {
            "roster_count": 0,
            "total_workers": cap,
            "present_workers": cap,
            "absent_workers": 0,
            "assigned_workers": 0,
            "unassigned_workers": cap,
            "available_workers": cap,
            "using_capacity_fallback": True,
        }

    active_workers = [w for w in workers if w.employment_status == "active"]
    today = date.today()
    todays_att = {
        att.worker_id: att.status
        for att in db.query(WorkerAttendance).filter(
            WorkerAttendance.estate_id == estate.id,
            WorkerAttendance.attendance_date == today,
        ).all()
    }

    present_count = 0
    absent_count = 0
    assigned_present_count = 0
    for w in active_workers:
        att_status = todays_att.get(w.id, "present")  # default present unless marked absent/leave
        if att_status in ("present", "half_day"):
            present_count += 1
            if w.current_section_id is not None:
                assigned_present_count += 1
        else:
            absent_count += 1

    return {
        "roster_count": len(workers),
        "total_workers": len(active_workers),
        "present_workers": present_count,
        "absent_workers": absent_count,
        "assigned_workers": assigned_present_count,
        "unassigned_workers": max(0, present_count - assigned_present_count),
        "available_workers": max(0, present_count),
        "using_capacity_fallback": False,
    }


def enrich_section(
    db: Session,
    section: Section,
    user_id: int,
    freshness_days_limit: int = 3,
    due_soon_days: int = 2,
    harvest_ready_threshold: float = 65.0,
) -> Dict[str, Any]:
    analyses = (
        db.query(ImageAnalysis)
        .filter(ImageAnalysis.section_id == section.id, ImageAnalysis.user_id == user_id)
        .order_by(ImageAnalysis.analyzed_at.desc())
        .all()
    )
    latest = analyses[0] if analyses else None
    agg_shares = compute_aggregated_section_shares(analyses)
    freshness_status, days_since, is_fresh = compute_freshness(
        latest.analyzed_at if latest else None,
        freshness_days_limit=freshness_days_limit,
        due_soon_days=due_soon_days,
    )
    priority = compute_harvest_priority_from_shares(agg_shares, freshness_status, harvest_ready_threshold)

    assigned_workers = (
        db.query(Worker)
        .filter(
            Worker.current_section_id == section.id,
            Worker.employment_status == "active",
        )
        .count()
    )

    section_ops = (
        db.query(HarvestOperation)
        .filter(HarvestOperation.section_id == section.id)
        .order_by(HarvestOperation.created_at.desc())
        .all()
    )
    latest_op = section_ops[0] if section_ops else None
    active_op_dict = serialize_operation(db, latest_op, section) if latest_op else None
    cumulative_harvested_kg = round(sum(op.actual_harvested_kg for op in section_ops), 2)
    current_cycle_harvested_kg = (
        latest_op.actual_harvested_kg
        if (latest_op and latest_op.status in ("in_progress", "paused", "ready_to_start", "not_started"))
        else 0.0
    )
    completed_cycles_count = sum(1 for op in section_ops if op.status == "completed")

    has_active_harvest = latest_op is not None and latest_op.status in ("in_progress", "paused", "ready_to_start")
    is_harvest_ready = priority in ("Ready for Harvest", "Critical (Overripe Risk)")
    is_monitoring = (not has_active_harvest) and (not is_harvest_ready) and not (
        latest_op is not None and latest_op.status == "completed" and latest_op.needs_reanalysis
    )
    analyzed_today = latest is not None and latest.analyzed_at.date() == date.today()
    daily_monitoring_due = is_monitoring and (not analyzed_today)
    pending_reanalysis = bool(
        (latest_op is not None and latest_op.status == "completed" and latest_op.needs_reanalysis)
        or freshness_status == "Outdated"
        or daily_monitoring_due
    )

    # Clear workflow stage distinction
    if latest_op and latest_op.status == "in_progress":
        workflow_stage = "Harvesting in Progress"
    elif latest_op and latest_op.status == "paused":
        workflow_stage = "Harvesting Paused"
    elif latest_op and latest_op.status == "completed" and latest_op.needs_reanalysis:
        workflow_stage = "Harvesting Completed — Re-Analysis Required"
    elif freshness_status == "Outdated":
        workflow_stage = "Re-Analysis Required"
    elif latest is None:
        workflow_stage = "Needs Initial Analysis"
    elif is_harvest_ready and assigned_workers == 0:
        workflow_stage = "Ready for Harvest"
    elif assigned_workers > 0:
        workflow_stage = "Workers Assigned"
    else:
        workflow_stage = "Monitoring"

    latest_dict = None
    if latest and agg_shares:
        latest_dict = {
            "id": latest.id,
            "image_count": agg_shares["image_count"],
            "analyzed_at": latest.analyzed_at.isoformat(),
            "analysis_mode": latest.analysis_mode or "branch",
            "total_cherries": agg_shares["total_cherries"],
            "evaluable_cherries": agg_shares["evaluable_cherries"],
            "red_count": agg_shares["red_count"],
            "yellow_count": agg_shares["yellow_count"],
            "green_count": agg_shares["green_count"],
            "dark_brown_count": agg_shares["dark_brown_count"],
            "low_visibility_count": agg_shares["low_visibility_count"],
            "red_pct": agg_shares["evaluable_red_pct"],
            "yellow_pct": agg_shares["evaluable_yellow_pct"],
            "green_pct": agg_shares["evaluable_green_pct"],
            "dark_brown_pct": agg_shares["evaluable_dark_brown_pct"],
            "low_visibility_pct": agg_shares["low_visibility_pct"],
            "plant_ripeness_score": agg_shares["plant_ripeness_score"],
            "maturity_stage": latest.maturity_stage,
            "maturity_notes": latest.maturity_notes,
            "annotated_storage_path": latest.annotated_storage_path,
            "storage_path": latest.storage_path,
        }

    return {
        "id": section.id,
        "estate_id": section.estate_id,
        "name": section.name,
        "section_code": section.section_code,
        "area_acres": section.area_acres,
        "coffee_variety": section.coffee_variety,
        "color": section.color,
        "status": section.status,
        "notes": section.notes,
        "assigned_workers": assigned_workers,
        "analysis_count": len(analyses),
        "latest_analysis_at": latest.analyzed_at.isoformat() if latest else None,
        "freshness_status": freshness_status,
        "days_since_analysis": days_since,
        "is_fresh_for_labour": is_fresh,
        "harvest_priority": priority,
        "workflow_stage": workflow_stage,
        "is_monitoring": is_monitoring,
        "daily_monitoring_due": daily_monitoring_due,
        "pending_reanalysis": pending_reanalysis,
        "last_analysis_date": latest.analyzed_at.date().isoformat() if latest else None,
        "current_cycle_harvested_kg": round(current_cycle_harvested_kg, 2),
        "cumulative_harvested_kg": cumulative_harvested_kg,
        "completed_cycles_count": completed_cycles_count,
        "active_operation": active_op_dict,
        "latest_analysis": latest_dict,
    }


def compute_estate_analytics(db: Session, estate: Estate, user_id: int) -> Dict[str, Any]:
    cfg = get_or_create_settings(db, user_id)
    ready_thresh = getattr(cfg, "harvest_ready_threshold_pct", 65.0) or 65.0
    sections = db.query(Section).filter(Section.estate_id == estate.id).order_by(Section.id).all()
    enriched = [
        enrich_section(db, s, user_id, cfg.freshness_days_limit, cfg.due_soon_days, ready_thresh)
        for s in sections
    ]

    worker_stats = get_available_worker_count(db, estate)

    # Determine average known section acreage for fallback weighting when some sections lack acreage
    known_acres = [s["area_acres"] for s in enriched if s["area_acres"] is not None and s["area_acres"] > 0]
    fallback_acres = (sum(known_acres) / len(known_acres)) if known_acres else (
        (estate.total_acres / len(enriched)) if enriched and estate.total_acres else 1.0
    )

    analysed_sections = [s for s in enriched if s["latest_analysis"] is not None]
    fresh_sections = [s for s in enriched if s["is_fresh_for_labour"]]
    outdated_sections = [s for s in enriched if s["freshness_status"] == "Outdated"]
    unanalyzed_sections = [s for s in enriched if s["freshness_status"] == "Not Analysed"]

    # Weighted ripeness across analysed sections (weighted by section acreage)
    total_weight = 0.0
    w_red = w_yel = w_grn = w_brn = w_score = 0.0
    total_detected_cherries = 0
    analysed_acres = 0.0

    ready_count = 0
    approaching_count = 0
    monitoring_count = 0

    for s in analysed_sections:
        la = s["latest_analysis"]
        sec_acres = s["area_acres"] if (s["area_acres"] is not None and s["area_acres"] > 0) else fallback_acres
        if s["area_acres"] is not None and s["area_acres"] > 0:
            analysed_acres += s["area_acres"]

        total_weight += sec_acres
        w_red += la["red_pct"] * sec_acres
        w_yel += la["yellow_pct"] * sec_acres
        w_grn += la["green_pct"] * sec_acres
        w_brn += la["dark_brown_pct"] * sec_acres
        w_score += la["plant_ripeness_score"] * sec_acres
        total_detected_cherries += la["total_cherries"]

        prio = s["harvest_priority"]
        if prio.startswith("Ready") or prio.startswith("High") or prio.startswith("Critical"):
            ready_count += 1
        elif prio.startswith("Medium"):
            approaching_count += 1
        elif prio.startswith("Low"):
            monitoring_count += 1

    if total_weight > 0:
        est_red = round(w_red / total_weight, 1)
        est_yel = round(w_yel / total_weight, 1)
        est_grn = round(w_grn / total_weight, 1)
        est_brn = round(w_brn / total_weight, 1)
        est_score = round(w_score / total_weight)
    else:
        est_red = est_yel = est_grn = est_brn = 0.0
        est_score = 0

    # Historical ripeness trend across all analyses for this user's estate sections
    section_ids = [s.id for s in sections]
    trend_points = []
    if section_ids:
        all_analyses = (
            db.query(ImageAnalysis)
            .filter(ImageAnalysis.section_id.in_(section_ids), ImageAnalysis.user_id == user_id)
            .order_by(ImageAnalysis.analyzed_at.asc())
            .limit(100)
            .all()
        )
        sec_map = {s.id: s.name for s in sections}
        for a in all_analyses:
            sh = compute_evaluable_shares(a)
            trend_points.append({
                "id": a.id,
                "date": a.analyzed_at.strftime("%Y-%m-%d %H:%M"),
                "section_id": a.section_id,
                "section_name": sec_map.get(a.section_id, "Section"),
                "ripe_pct": sh["evaluable_red_pct"],
                "semi_ripe_pct": sh["evaluable_yellow_pct"],
                "unripe_pct": sh["evaluable_green_pct"],
                "overripe_pct": sh["evaluable_dark_brown_pct"],
                "ripeness_score": sh["plant_ripeness_score"],
                "total_cherries": a.total_cherries,
            })

    coverage_pct = round((len(analysed_sections) / len(enriched)) * 100.0, 1) if enriched else 0.0

    # Harvest operations summary for dashboard
    all_ops = (
        db.query(HarvestOperation)
        .filter(HarvestOperation.estate_id == estate.id)
        .order_by(HarvestOperation.created_at.desc())
        .all()
    )
    sec_name_map = {s.id: s.name for s in sections}
    recent_logs = (
        db.query(HarvestDailyLog)
        .filter(HarvestDailyLog.estate_id == estate.id)
        .order_by(HarvestDailyLog.log_date.desc(), HarvestDailyLog.id.desc())
        .limit(6)
        .all()
    )
    latest_alloc = (
        db.query(LabourAllocation)
        .filter(LabourAllocation.estate_id == estate.id)
        .order_by(LabourAllocation.created_at.desc())
        .first()
    )

    total_harvested_kg = round(sum(op.actual_harvested_kg for op in all_ops), 2)
    current_cycle_harvested_kg = round(
        sum(op.actual_harvested_kg for op in all_ops if op.status in ("in_progress", "paused", "ready_to_start", "not_started")),
        2,
    )
    in_progress_ops = [op for op in all_ops if op.status == "in_progress"]
    completed_ops = [op for op in all_ops if op.status == "completed"]
    reanalysis_needed = [s for s in enriched if s["workflow_stage"].endswith("Re-Analysis Required")]
    awaiting_harvest = [
        s for s in enriched
        if s["workflow_stage"] in ("Workers Assigned", "Not Yet Assigned")
        and (s["harvest_priority"].startswith("High") or s["harvest_priority"].startswith("Critical") or s["harvest_priority"].startswith("Medium"))
    ]

    return {
        "estate": {
            "id": estate.id,
            "name": estate.name,
            "location": estate.location,
            "total_acres": estate.total_acres,
            "coffee_variety": estate.coffee_variety,
            "total_workers": worker_stats["total_workers"],
            "available_workers": worker_stats["available_workers"],
            "assigned_workers": worker_stats["assigned_workers"],
            "num_sections": len(enriched),
        },
        "freshness_config": {
            "freshness_days_limit": cfg.freshness_days_limit,
            "due_soon_days": cfg.due_soon_days,
            "harvest_ready_threshold_pct": ready_thresh,
        },
        "summary": {
            "total_sections": len(enriched),
            "analysed_sections": len(analysed_sections),
            "fresh_sections": len(fresh_sections),
            "outdated_sections": len(outdated_sections),
            "unanalyzed_sections": len(unanalyzed_sections),
            "section_coverage_pct": coverage_pct,
            "analysed_acres": round(analysed_acres, 2),
            "total_detected_cherries": total_detected_cherries,
            "weighted_ripe_pct": est_red,
            "weighted_semi_ripe_pct": est_yel,
            "weighted_unripe_pct": est_grn,
            "weighted_overripe_pct": est_brn,
            "weighted_ripeness_score": est_score,
            "harvest_ready_sections": ready_count,
            "approaching_sections": approaching_count,
            "monitoring_sections": monitoring_count,
            "weighting_note": (
                "Estate-wide ripeness shares are acreage-weighted averages of the latest measured sample "
                f"across {len(analysed_sections)} of {len(enriched)} sections ({coverage_pct}% section coverage). "
                "Measured photographic samples indicate cluster maturity and do not represent every plant in unanalyzed areas."
            ),
        },
        "sections": enriched,
        "trend_history": trend_points,
        "harvest_summary": {
            "active_operations_count": len(in_progress_ops),
            "completed_operations_count": len(completed_ops),
            "awaiting_harvest_count": len(awaiting_harvest),
            "reanalysis_required_count": len(reanalysis_needed),
            "current_cycle_harvested_kg": current_cycle_harvested_kg,
            "total_harvested_kg": total_harvested_kg,
            "recent_harvest_logs": [
                {
                    "id": l.id,
                    "operation_id": l.operation_id,
                    "section_name": sec_name_map.get(l.section_id, "Section"),
                    "log_date": l.log_date.isoformat(),
                    "quantity_kg": l.quantity_kg,
                    "workers_present": l.workers_present,
                }
                for l in recent_logs
            ],
            "latest_labour_allocation": {
                "id": latest_alloc.id,
                "created_at": latest_alloc.created_at.isoformat(),
                "total_allocated_workers": latest_alloc.total_allocated_workers,
                "total_available_workers": latest_alloc.total_available_workers,
                "status": latest_alloc.status,
            } if latest_alloc else None,
        },
    }
