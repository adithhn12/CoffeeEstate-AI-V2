import string
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.user import User
from app.models.estate import Estate, Section
from app.models.analysis import ImageAnalysis
from app.models.operations import Worker, HarvestOperation
from app.services.harvest_service import serialize_operation
from app.services.estate_service import (
    get_or_create_settings,
    enrich_section,
    get_available_worker_count,
    compute_evaluable_shares,
    compute_aggregated_section_shares,
    SECTION_PALETTE,
)

router = APIRouter(prefix="/api/estates", tags=["Estate & Sections"])


class EstateCreateRequest(BaseModel):
    name: str
    location: str = "Madikeri, Kodagu, Karnataka"
    total_acres: float = Field(gt=0)
    num_sections: int = Field(default=4, ge=1, le=26)
    total_workers: int = Field(default=0, ge=0)
    coffee_variety: str = "Arabica (Selection 795)"


class EstateUpdateRequest(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    total_acres: Optional[float] = Field(default=None, gt=0)
    total_workers: Optional[int] = Field(default=None, ge=0)
    coffee_variety: Optional[str] = None
    description: Optional[str] = None


class SectionCreateRequest(BaseModel):
    name: str
    section_code: Optional[str] = None
    area_acres: Optional[float] = Field(default=None, gt=0)
    coffee_variety: Optional[str] = None
    notes: Optional[str] = None


class SectionUpdateRequest(BaseModel):
    name: Optional[str] = None
    section_code: Optional[str] = None
    area_acres: Optional[float] = Field(default=None, ge=0)
    clear_acreage: Optional[bool] = False
    coffee_variety: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None


def _get_user_estate(db: Session, user: User) -> Estate:
    estate = db.query(Estate).filter(Estate.user_id == user.id).first()
    if not estate:
        # Auto-create default estate for legacy accounts created before estate onboarding
        estate = Estate(
            user_id=user.id,
            name=f"{user.username}'s Coffee Estate",
            location="Madikeri, Kodagu, Karnataka",
            total_acres=12.0,
            coffee_variety="Arabica (Selection 795)",
            total_workers=0,
            manager_name=user.username,
        )
        db.add(estate)
        db.commit()
        db.refresh(estate)
        for i in range(4):
            code = string.ascii_uppercase[i]
            db.add(Section(
                estate_id=estate.id,
                name=f"Section {code}",
                section_code=code,
                area_acres=None,
                color=SECTION_PALETTE[i],
                coffee_variety=estate.coffee_variety,
            ))
        db.commit()
    return estate


def _validate_section_acreage(db: Session, estate: Estate, new_acres: Optional[float], exclude_section_id: Optional[int] = None):
    if new_acres is None:
        return
    sections = db.query(Section).filter(Section.estate_id == estate.id).all()
    other_sum = sum(
        (s.area_acres or 0.0)
        for s in sections
        if s.id != exclude_section_id and s.area_acres is not None
    )
    if other_sum + new_acres > estate.total_acres + 1e-6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Sum of section acreages ({other_sum + new_acres:.2f} acres) cannot exceed "
                f"total estate area ({estate.total_acres:.2f} acres)."
            ),
        )


@router.get("/current")
def get_current_estate(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    cfg = get_or_create_settings(db, current_user.id)
    sections = db.query(Section).filter(Section.estate_id == estate.id).order_by(Section.id).all()
    enriched = [enrich_section(db, s, current_user.id, cfg.freshness_days_limit, cfg.due_soon_days) for s in sections]
    worker_stats = get_available_worker_count(db, estate)
    allocated_acres = sum(s["area_acres"] for s in enriched if s["area_acres"] is not None)

    return {
        "estate": {
            "id": estate.id,
            "name": estate.name,
            "location": estate.location,
            "total_acres": estate.total_acres,
            "allocated_acres": round(allocated_acres, 2),
            "coffee_variety": estate.coffee_variety,
            "total_workers": worker_stats["total_workers"],
            "available_workers": worker_stats["available_workers"],
            "assigned_workers": worker_stats["assigned_workers"],
            "capacity_workers": estate.total_workers,
            "num_sections": len(enriched),
            "description": estate.description,
            "created_at": estate.created_at.isoformat(),
        },
        "sections": enriched,
        "freshness_config": {
            "freshness_days_limit": cfg.freshness_days_limit,
            "due_soon_days": cfg.due_soon_days,
        },
    }


@router.put("/current")
def update_current_estate(
    req: EstateUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    if req.total_acres is not None:
        sections = db.query(Section).filter(Section.estate_id == estate.id).all()
        used_acres = sum(s.area_acres for s in sections if s.area_acres is not None)
        if req.total_acres < used_acres - 1e-6:
            raise HTTPException(
                status_code=400,
                detail=f"Total estate area ({req.total_acres} ac) cannot be smaller than already assigned section area ({used_acres:.2f} ac).",
            )
        estate.total_acres = req.total_acres

    if req.name is not None and req.name.strip():
        estate.name = req.name.strip()
    if req.location is not None:
        estate.location = req.location.strip()
    if req.total_workers is not None:
        estate.total_workers = req.total_workers
    if req.coffee_variety is not None:
        estate.coffee_variety = req.coffee_variety.strip()
    if req.description is not None:
        estate.description = req.description

    db.commit()
    db.refresh(estate)
    return {"message": "Estate updated successfully", "estate_id": estate.id}


@router.post("/sections", status_code=status.HTTP_201_CREATED)
def create_section(
    req: SectionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    _validate_section_acreage(db, estate, req.area_acres)

    existing_count = db.query(Section).filter(Section.estate_id == estate.id).count()
    code = (req.section_code or "").strip() or (
        string.ascii_uppercase[existing_count] if existing_count < 26 else f"S{existing_count + 1}"
    )

    sec = Section(
        estate_id=estate.id,
        name=req.name.strip(),
        section_code=code,
        area_acres=req.area_acres,
        color=SECTION_PALETTE[existing_count % len(SECTION_PALETTE)],
        coffee_variety=req.coffee_variety or estate.coffee_variety or "Arabica (Selection 795)",
        notes=req.notes,
        status="active",
    )
    db.add(sec)
    db.commit()
    db.refresh(sec)
    cfg = get_or_create_settings(db, current_user.id)
    return enrich_section(db, sec, current_user.id, cfg.freshness_days_limit, cfg.due_soon_days)


@router.get("/sections/{section_id}")
def get_section_details(
    section_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    sec = db.query(Section).filter(Section.id == section_id, Section.estate_id == estate.id).first()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found")

    cfg = get_or_create_settings(db, current_user.id)
    ready_thresh = getattr(cfg, "harvest_ready_threshold_pct", 65.0) or 65.0
    enriched = enrich_section(db, sec, current_user.id, cfg.freshness_days_limit, cfg.due_soon_days, ready_thresh)

    analyses = (
        db.query(ImageAnalysis)
        .filter(ImageAnalysis.section_id == sec.id, ImageAnalysis.user_id == current_user.id)
        .order_by(ImageAnalysis.analyzed_at.desc())
        .all()
    )

    history = []
    for a in analyses:
        sh = compute_evaluable_shares(a)
        history.append({
            "id": a.id,
            "original_filename": a.original_filename,
            "storage_path": a.storage_path,
            "annotated_storage_path": a.annotated_storage_path,
            "analyzed_at": a.analyzed_at.isoformat(),
            "analysis_mode": a.analysis_mode or "branch",
            "total_cherries": a.total_cherries,
            "evaluable_cherries": sh["evaluable_cherries"],
            "red_pct": sh["evaluable_red_pct"],
            "yellow_pct": sh["evaluable_yellow_pct"],
            "green_pct": sh["evaluable_green_pct"],
            "dark_brown_pct": sh["evaluable_dark_brown_pct"],
            "low_visibility_pct": a.low_visibility_pct,
            "plant_ripeness_score": sh["plant_ripeness_score"],
            "maturity_stage": a.maturity_stage,
            "inference_time_ms": a.inference_time_ms,
        })

    workers = db.query(Worker).filter(Worker.current_section_id == sec.id).all()
    worker_list = [
        {"id": w.id, "worker_code": w.worker_code, "name": w.name, "phone": w.phone, "employment_status": w.employment_status}
        for w in workers
    ]

    # Harvest operations for this section
    ops = (
        db.query(HarvestOperation)
        .filter(HarvestOperation.section_id == sec.id)
        .order_by(HarvestOperation.created_at.desc())
        .all()
    )
    harvest_ops = [serialize_operation(db, op, sec) for op in ops]

    # Ripeness comparison: latest vs previous analysis
    ripeness_comparison = None
    if len(history) >= 2:
        curr_h = history[0]
        prev_h = history[1]
        ripeness_comparison = {
            "current_date": curr_h["analyzed_at"],
            "previous_date": prev_h["analyzed_at"],
            "delta_ripe_pct": round(curr_h["red_pct"] - prev_h["red_pct"], 1),
            "delta_semi_ripe_pct": round(curr_h["yellow_pct"] - prev_h["yellow_pct"], 1),
            "delta_unripe_pct": round(curr_h["green_pct"] - prev_h["green_pct"], 1),
            "delta_overripe_pct": round(curr_h["dark_brown_pct"] - prev_h["dark_brown_pct"], 1),
            "delta_score": curr_h["plant_ripeness_score"] - prev_h["plant_ripeness_score"],
        }

    # Day-by-day ripeness progression (grouped by calendar date, preserving all analyses)
    by_day = {}
    for a in analyses:
        d_str = a.analyzed_at.date().isoformat()
        by_day.setdefault(d_str, []).append(a)
    daily_trend = []
    prev_ripe = None
    for d_str in sorted(by_day.keys()):
        day_shares = compute_aggregated_section_shares(by_day[d_str])
        if not day_shares:
            continue
        delta_ripe = round(day_shares["evaluable_red_pct"] - prev_ripe, 1) if prev_ripe is not None else None
        prev_ripe = day_shares["evaluable_red_pct"]
        daily_trend.append({
            "date": d_str,
            "image_count": day_shares["image_count"],
            "total_cherries": day_shares["total_cherries"],
            "ripe_pct": day_shares["evaluable_red_pct"],
            "semi_ripe_pct": day_shares["evaluable_yellow_pct"],
            "unripe_pct": day_shares["evaluable_green_pct"],
            "overripe_pct": day_shares["evaluable_dark_brown_pct"],
            "ripeness_score": day_shares["plant_ripeness_score"],
            "delta_ripe_from_prev_day": delta_ripe,
        })

    return {
        "section": enriched,
        "history": history,
        "assigned_worker_list": worker_list,
        "harvest_operations": harvest_ops,
        "ripeness_comparison": ripeness_comparison,
        "daily_trend": daily_trend,
    }


@router.put("/sections/{section_id}")
def update_section(
    section_id: int,
    req: SectionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    sec = db.query(Section).filter(Section.id == section_id, Section.estate_id == estate.id).first()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found")

    if req.clear_acreage:
        sec.area_acres = None
    elif req.area_acres is not None:
        val = None if req.area_acres == 0 else req.area_acres
        _validate_section_acreage(db, estate, val, exclude_section_id=sec.id)
        sec.area_acres = val

    if req.name is not None and req.name.strip():
        sec.name = req.name.strip()
    if req.section_code is not None and req.section_code.strip():
        sec.section_code = req.section_code.strip()
    if req.coffee_variety is not None:
        sec.coffee_variety = req.coffee_variety.strip()
    if req.notes is not None:
        sec.notes = req.notes
    if req.status is not None:
        sec.status = req.status

    db.commit()
    db.refresh(sec)
    cfg = get_or_create_settings(db, current_user.id)
    return enrich_section(db, sec, current_user.id, cfg.freshness_days_limit, cfg.due_soon_days)


@router.delete("/sections/{section_id}")
def delete_section(
    section_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    sec = db.query(Section).filter(Section.id == section_id, Section.estate_id == estate.id).first()
    if not sec:
        raise HTTPException(status_code=404, detail="Section not found")

    # Unassign workers first
    db.query(Worker).filter(Worker.current_section_id == sec.id).update({"current_section_id": None})
    db.delete(sec)
    db.commit()
    return {"message": f"Section '{sec.name}' deleted successfully"}
