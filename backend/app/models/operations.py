from datetime import datetime, date
from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, Date, ForeignKey, Text, UniqueConstraint
)
from sqlalchemy.orm import relationship
from app.database import Base


class Worker(Base):
    __tablename__ = "workers"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    estate_id = Column(Integer, ForeignKey("estates.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_code = Column(String(30), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    phone = Column(String(30), default="")
    employment_status = Column(String(30), default="active")  # 'active' | 'inactive'
    current_section_id = Column(Integer, ForeignKey("sections.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    estate = relationship("Estate", back_populates="workers")
    current_section = relationship("Section", back_populates="assigned_workers")
    attendance_records = relationship("WorkerAttendance", back_populates="worker", cascade="all, delete-orphan")
    assignment_history = relationship("WorkerAssignmentHistory", back_populates="worker", cascade="all, delete-orphan")
    operation_assignments = relationship("OperationWorkerAssignment", back_populates="worker", cascade="all, delete-orphan")


class WorkerAttendance(Base):
    __tablename__ = "worker_attendance"
    __table_args__ = (UniqueConstraint("worker_id", "attendance_date", name="uq_worker_date"),)

    id = Column(Integer, primary_key=True, index=True)
    worker_id = Column(Integer, ForeignKey("workers.id", ondelete="CASCADE"), nullable=False, index=True)
    estate_id = Column(Integer, ForeignKey("estates.id", ondelete="CASCADE"), nullable=False, index=True)
    attendance_date = Column(Date, nullable=False, index=True, default=date.today)
    status = Column(String(20), nullable=False, default="present")  # 'present' | 'absent' | 'half_day' | 'leave'
    notes = Column(String(255), nullable=True)
    recorded_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    worker = relationship("Worker", back_populates="attendance_records")


class LabourAllocation(Base):
    __tablename__ = "labour_allocations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    estate_id = Column(Integer, ForeignKey("estates.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    confirmed_at = Column(DateTime, nullable=True)
    status = Column(String(30), default="recommended")  # 'recommended' | 'confirmed' | 'overridden'
    total_available_workers = Column(Integer, default=0)
    total_allocated_workers = Column(Integer, default=0)
    freshness_days_limit = Column(Integer, default=3)
    override_used = Column(Boolean, default=False)
    override_reason = Column(Text, nullable=True)
    allocations_json = Column(Text, nullable=False)

    estate = relationship("Estate", back_populates="labour_allocations")


class WorkerAssignmentHistory(Base):
    __tablename__ = "worker_assignment_history"

    id = Column(Integer, primary_key=True, index=True)
    worker_id = Column(Integer, ForeignKey("workers.id", ondelete="CASCADE"), nullable=False, index=True)
    estate_id = Column(Integer, ForeignKey("estates.id", ondelete="CASCADE"), nullable=False, index=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="SET NULL"), nullable=True)
    section_name = Column(String(100), nullable=True)
    allocation_id = Column(Integer, ForeignKey("labour_allocations.id", ondelete="SET NULL"), nullable=True)
    assigned_at = Column(DateTime, default=datetime.utcnow, index=True)
    notes = Column(String(255), nullable=True)

    worker = relationship("Worker", back_populates="assignment_history")


class HarvestOperation(Base):
    __tablename__ = "harvest_operations"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    estate_id = Column(Integer, ForeignKey("estates.id", ondelete="CASCADE"), nullable=False, index=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False, index=True)
    cycle_number = Column(Integer, nullable=False, default=1)
    status = Column(String(30), nullable=False, default="ready_to_start", index=True)
    # 'not_started' | 'ready_to_start' | 'in_progress' | 'paused' | 'completed'
    expected_target_kg = Column(Float, nullable=True)  # Optional; never fabricated
    actual_harvested_kg = Column(Float, nullable=False, default=0.0)
    assigned_workers_snapshot = Column(Integer, nullable=False, default=0)
    manual_override_used = Column(Boolean, default=False)
    needs_reanalysis = Column(Boolean, default=False)
    start_date = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    daily_logs = relationship("HarvestDailyLog", back_populates="operation", cascade="all, delete-orphan")
    worker_assignments = relationship("OperationWorkerAssignment", back_populates="operation", cascade="all, delete-orphan")


class HarvestDailyLog(Base):
    __tablename__ = "harvest_daily_logs"

    id = Column(Integer, primary_key=True, index=True)
    operation_id = Column(Integer, ForeignKey("harvest_operations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    estate_id = Column(Integer, ForeignKey("estates.id", ondelete="CASCADE"), nullable=False, index=True)
    section_id = Column(Integer, ForeignKey("sections.id", ondelete="CASCADE"), nullable=False, index=True)
    log_date = Column(Date, nullable=False, index=True, default=date.today)
    workers_present = Column(Integer, nullable=False, default=0)
    workers_absent = Column(Integer, nullable=False, default=0)
    quantity_kg = Column(Float, nullable=False, default=0.0)
    working_hours = Column(Float, nullable=False, default=8.0)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    operation = relationship("HarvestOperation", back_populates="daily_logs")


class OperationWorkerAssignment(Base):
    __tablename__ = "operation_worker_assignments"

    id = Column(Integer, primary_key=True, index=True)
    operation_id = Column(Integer, ForeignKey("harvest_operations.id", ondelete="CASCADE"), nullable=False, index=True)
    worker_id = Column(Integer, ForeignKey("workers.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_at = Column(DateTime, default=datetime.utcnow)
    released_at = Column(DateTime, nullable=True)
    is_active = Column(Boolean, default=True, index=True)

    operation = relationship("HarvestOperation", back_populates="worker_assignments")
    worker = relationship("Worker", back_populates="operation_assignments")


class AppSettings(Base):
    __tablename__ = "app_settings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    freshness_days_limit = Column(Integer, default=3)
    due_soon_days = Column(Integer, default=2)
    default_confidence_threshold = Column(Float, default=0.25)
    harvest_ready_threshold_pct = Column(Float, default=65.0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    user = relationship("User", back_populates="settings")
