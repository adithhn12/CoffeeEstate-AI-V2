from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class UserRegisterRequest(BaseModel):
    username: str
    email: str
    password: str
    estate_name: Optional[str] = None
    estate_location: Optional[str] = "Madikeri, Kodagu, Karnataka"
    total_acres: Optional[float] = Field(default=12.0, gt=0)
    num_sections: Optional[int] = Field(default=4, ge=1, le=26)
    total_workers: Optional[int] = Field(default=0, ge=0)
    coffee_variety: Optional[str] = "Arabica (Selection 795)"


class UserLoginRequest(BaseModel):
    username_or_email: str
    password: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    created_at: datetime

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
