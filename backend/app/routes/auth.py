import string
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.database import get_db
from app.models.user import User
from app.models.estate import Estate, Section
from app.models.operations import AppSettings, Worker
from app.services.estate_service import SECTION_PALETTE
from app.schemas.auth import (
    UserRegisterRequest,
    UserLoginRequest,
    UserResponse,
    TokenResponse,
)
from app.auth import (
    hash_password,
    verify_password,
    create_access_token,
    get_current_user,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def create_default_sections(
    db: Session,
    estate: Estate,
    num_sections: int,
    coffee_variety: str,
):
    letters = list(string.ascii_uppercase)
    for i in range(num_sections):
        code = letters[i] if i < len(letters) else f"S{i + 1}"
        sec = Section(
            estate_id=estate.id,
            name=f"Section {code}",
            section_code=code,
            area_acres=None,  # Optional; user can specify later
            color=SECTION_PALETTE[i % len(SECTION_PALETTE)],
            coffee_variety=coffee_variety or "Arabica (Selection 795)",
            available_workers=0,
            status="active",
        )
        db.add(sec)


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(req: UserRegisterRequest, db: Session = Depends(get_db)):
    """Registers a new user, creates their estate + auto-generated sections, and returns a JWT token."""
    username = req.username.strip()
    email = req.email.strip().lower()

    if len(username) < 3:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username must be at least 3 characters long.",
        )
    if len(req.password) < 6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 6 characters long.",
        )

    existing_user = db.query(User).filter(
        or_(User.username == username, User.email == email)
    ).first()
    if existing_user:
        if existing_user.email == email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="An account with this email already exists.",
            )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username is already taken.",
        )

    new_user = User(
        username=username,
        email=email,
        hashed_password=hash_password(req.password),
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    # Create default AppSettings
    db.add(AppSettings(user_id=new_user.id, freshness_days_limit=3, due_soon_days=2, default_confidence_threshold=0.25))

    # Auto-create Estate and Sections if estate_name provided (or sensible default)
    estate_name = (req.estate_name or f"{username}'s Coffee Estate").strip()
    estate = Estate(
        user_id=new_user.id,
        name=estate_name,
        location=(req.estate_location or "Madikeri, Kodagu, Karnataka").strip(),
        total_acres=req.total_acres or 12.0,
        coffee_variety=(req.coffee_variety or "Arabica (Selection 795)").strip(),
        total_workers=req.total_workers or 0,
        manager_name=username,
    )
    db.add(estate)
    db.commit()
    db.refresh(estate)

    num_sec = req.num_sections or 4
    create_default_sections(db, estate, num_sec, estate.coffee_variety)

    # Auto-provision individual Worker records matching estate.total_workers so real assignments work immediately
    for w_idx in range(estate.total_workers or 0):
        db.add(Worker(
            user_id=new_user.id,
            estate_id=estate.id,
            worker_code=f"W-{w_idx + 1:03d}",
            name=f"Worker {w_idx + 1}",
            phone="",
            employment_status="active",
        ))
    db.commit()

    access_token = create_access_token(data={"sub": str(new_user.id), "username": new_user.username})
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(new_user),
    )


@router.post("/login", response_model=TokenResponse)
def login(req: UserLoginRequest, db: Session = Depends(get_db)):
    """Authenticates a user and returns an authentication JWT token."""
    identifier = req.username_or_email.strip().lower()

    user = db.query(User).filter(
        or_(User.email == identifier, User.username == req.username_or_email.strip())
    ).first()

    if not user or not verify_password(req.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(data={"sub": str(user.id), "username": user.username})
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=UserResponse.model_validate(user),
    )


@router.get("/me", response_model=UserResponse)
def get_current_user_profile(current_user: User = Depends(get_current_user)):
    """Fetches currently logged-in user profile."""
    return UserResponse.model_validate(current_user)
