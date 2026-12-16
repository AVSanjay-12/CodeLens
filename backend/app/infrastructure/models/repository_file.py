import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.infrastructure.database import Base


class RepositoryFile(Base):
    """A relevant file discovered within an acquired repository snapshot."""

    __tablename__ = "repository_files"

    __table_args__ = (
        CheckConstraint(
            "size >= 0",
            name="ck_repository_files_size_nonnegative",
        ),
        UniqueConstraint(
            "repository_id",
            "path",
            name="uq_repository_files_repository_id_path",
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
    )

    path: Mapped[str] = mapped_column(
        String(2048),
        nullable=False,
    )

    language: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    size: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    hash: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    last_indexed_commit: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
    )

    metadata_: Mapped[dict[str, object]] = mapped_column(
        "metadata",
        JSON,
        nullable=False,
        default=dict,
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
        back_populates="files",
    )
