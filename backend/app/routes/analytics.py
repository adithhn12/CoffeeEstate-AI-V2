import csv
import io
from datetime import datetime, date
from typing import Optional
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.user import User
from app.models.estate import Section
from app.models.analysis import ImageAnalysis
from app.routes.estates import _get_user_estate
from app.services.estate_service import compute_estate_analytics, compute_evaluable_shares

router = APIRouter(prefix="/api/analytics", tags=["Estate Analytics & Reports"])


@router.get("/overview")
def get_estate_analytics_overview(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    return compute_estate_analytics(db, estate, current_user.id)


@router.get("/reports")
def get_filtered_reports(
    section_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    limit: int = 100,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    estate = _get_user_estate(db, current_user)
    sections = {s.id: s.name for s in db.query(Section).filter(Section.estate_id == estate.id).all()}

    query = db.query(ImageAnalysis).filter(ImageAnalysis.user_id == current_user.id)
    if section_id is not None:
        query = query.filter(ImageAnalysis.section_id == section_id)
    if start_date is not None:
        query = query.filter(ImageAnalysis.analyzed_at >= datetime.combine(start_date, datetime.min.time()))
    if end_date is not None:
        query = query.filter(ImageAnalysis.analyzed_at <= datetime.combine(end_date, datetime.max.time()))

    analyses = query.order_by(ImageAnalysis.analyzed_at.desc()).limit(limit).all()

    rows = []
    for a in analyses:
        sh = compute_evaluable_shares(a)
        rows.append({
            "id": a.id,
            "section_id": a.section_id,
            "section_name": sections.get(a.section_id, "Unassigned"),
            "original_filename": a.original_filename,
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
            "model_version": a.model_version,
            "inference_time_ms": a.inference_time_ms,
        })

    return {"count": len(rows), "analyses": rows}


@router.get("/reports/export")
def export_reports_csv(
    section_id: Optional[int] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = get_filtered_reports(section_id, start_date, end_date, limit=500, current_user=current_user, db=db)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Analysis ID", "Analyzed At (UTC)", "Section", "Filename", "Mode",
        "Total Cherries", "Evaluable Cherries", "Ripe %", "Semi-Ripe %",
        "Unripe %", "Overripe %", "Low Visibility %", "Ripeness Score",
        "Maturity Stage", "Model Version", "Inference Time (ms)"
    ])
    for r in data["analyses"]:
        writer.writerow([
            r["id"], r["analyzed_at"], r["section_name"], r["original_filename"], r["analysis_mode"],
            r["total_cherries"], r["evaluable_cherries"], r["red_pct"], r["yellow_pct"],
            r["green_pct"], r["dark_brown_pct"], r["low_visibility_pct"], r["plant_ripeness_score"],
            r["maturity_stage"], r["model_version"], r["inference_time_ms"]
        ])

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=coffee_estate_ripeness_report.csv"},
    )
