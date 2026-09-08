"""SQLAlchemy models for report tracking."""
from datetime import datetime, timezone
from sqlalchemy import String, Text, Enum, DateTime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """SQLAlchemy declarative base."""

    pass


class Report(Base):
    """Report model for tracking processing jobs."""

    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)  # UUID as string
    job_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False, index=True)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_type: Mapped[str] = mapped_column(String(10), nullable=False)
    callback_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[str] = mapped_column(Enum("pending", "processing", "completed", "failed"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )
    started_processing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    def to_dict(self) -> dict:
        """Convert model to dictionary representation."""
        return {
            "job_id": self.job_id,
            "file_name": self.file_name,
            "file_type": self.file_type,
            "callback_url": self.callback_url,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
            "started_processing_at": self.started_processing_at.isoformat() if self.started_processing_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }
