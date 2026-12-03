from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.auth import get_current_user
from app.models.user import User
from app.services.estate_service import get_or_create_settings

router = APIRouter(prefix="/api/settings", tags=["Application Settings"])


class SettingsUpdateRequest(BaseModel):
    freshness_days_limit: int = Field(ge=1, le=30)
    due_soon_days: int = Field(ge=0, le=29)
    default_confidence_threshold: float = Field(ge=0.10, le=0.90)
    harvest_ready_threshold_pct: float = Field(default=65.0, ge=20.0, le=95.0)


@router.get("")
def get_settings(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cfg = get_or_create_settings(db, current_user.id)
    return {
        "freshness_days_limit": cfg.freshness_days_limit,
        "due_soon_days": cfg.due_soon_days,
        "default_confidence_threshold": cfg.default_confidence_threshold,
        "harvest_ready_threshold_pct": getattr(cfg, "harvest_ready_threshold_pct", 65.0) or 65.0,
        "updated_at": cfg.updated_at.isoformat() if cfg.updated_at else None,
    }


@router.put("")
def update_settings(
    req: SettingsUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if req.due_soon_days >= req.freshness_days_limit:
        raise HTTPException(
            status_code=400,
            detail="Due-soon threshold must be strictly less than freshness limit.",
        )
    cfg = get_or_create_settings(db, current_user.id)
    cfg.freshness_days_limit = req.freshness_days_limit
    cfg.due_soon_days = req.due_soon_days
    cfg.default_confidence_threshold = req.default_confidence_threshold
    cfg.harvest_ready_threshold_pct = req.harvest_ready_threshold_pct
    db.commit()
    db.refresh(cfg)
    return {
        "message": "Settings updated successfully",
        "freshness_days_limit": cfg.freshness_days_limit,
        "due_soon_days": cfg.due_soon_days,
        "default_confidence_threshold": cfg.default_confidence_threshold,
        "harvest_ready_threshold_pct": cfg.harvest_ready_threshold_pct,
    }
