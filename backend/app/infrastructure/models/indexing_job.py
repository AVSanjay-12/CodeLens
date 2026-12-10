import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import IndexingJobStatus, IndexingJobType
from app.infrastructure.database import Base


class IndexingJob(Base):
    __tablename__ = "indexing_jobs"

    __table_args__ = (
        CheckConstraint(
            "progress >= 0 AND progress <= 100",
            name="ck_indexing_jobs_progress_range",
        ),
        CheckConstraint(
            "files_processed >= 0",
            name="ck_indexing_jobs_files_processed_nonnegative",
        ),
        CheckConstraint(
            "files_total >= 0",
            name="ck_indexing_jobs_files_total_nonnegative",
        ),
        CheckConstraint(
            "files_processed <= files_total",
            name="ck_indexing_jobs_files_processed_lte_total",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    repository_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    type: Mapped[IndexingJobType] = mapped_column(
        Enum(
            IndexingJobType,
            name="indexing_job_type",
            values_callable=lambda enum_cls: [
                member.value for member in enum_cls
            ],
        ),
        nullable=False,
    )

    status: Mapped[IndexingJobStatus] = mapped_column(
        Enum(
            IndexingJobStatus,
            name="indexing_job_status",
            values_callable=lambda enum_cls: [
                member.value for member in enum_cls
            ],
        ),
        nullable=False,
        default=IndexingJobStatus.PENDING,
    )

    progress: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    files_processed: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    files_total: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )

    error: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    repository = relationship(
        "Repository",
        back_populates="indexing_jobs",
    )