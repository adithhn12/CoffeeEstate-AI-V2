from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.orm import relationship
from app.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    estates = relationship("Estate", back_populates="user", cascade="all, delete-orphan")
    image_analyses = relationship("ImageAnalysis", back_populates="user", cascade="all, delete-orphan")
    settings = relationship("AppSettings", back_populates="user", uselist=False, cascade="all, delete-orphan")
