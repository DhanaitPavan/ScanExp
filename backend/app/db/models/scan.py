from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.db.models.report import FollowUpQuestion, Report
    from app.db.models.user import User


class Scan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "scans"

    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), default="Untitled scan", nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="other", index=True, nullable=False)
    category_source: Mapped[str] = mapped_column(String(16), default="auto", nullable=False)
    locale: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="created", index=True, nullable=False)
    pipeline_state: Mapped[str] = mapped_column(String(32), default="created", nullable=False)
    overall_concern: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    latest_run_id: Mapped[str | None] = mapped_column(String(36), nullable=True)

    owner: Mapped["User"] = relationship(back_populates="scans")
    images: Mapped[list["ScanImage"]] = relationship(
        back_populates="scan",
        cascade="all, delete-orphan",
        order_by="ScanImage.page_no",
    )
    regions: Mapped[list["TextRegion"]] = relationship(
        back_populates="scan",
        cascade="all, delete-orphan",
        order_by="TextRegion.created_at",
    )
    ingredients: Mapped[list["ParsedIngredient"]] = relationship(
        back_populates="scan",
        cascade="all, delete-orphan",
        order_by="ParsedIngredient.position",
    )
    report: Mapped["Report | None"] = relationship(
        back_populates="scan",
        cascade="all, delete-orphan",
        uselist=False,
    )
    questions: Mapped[list["FollowUpQuestion"]] = relationship(
        back_populates="scan",
        cascade="all, delete-orphan",
        order_by="FollowUpQuestion.created_at",
    )


class ScanImage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "scan_images"

    scan_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("scans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    page_no: Mapped[int] = mapped_column(Integer, nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    uploaded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    width: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    height: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quality_flags: Mapped[list[str]] = mapped_column(JSONType, default=list, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)

    scan: Mapped[Scan] = relationship(back_populates="images")


class TextRegion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "text_regions"

    scan_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("scans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    image_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("scan_images.id", ondelete="SET NULL"),
        nullable=True,
    )
    region_type: Mapped[str] = mapped_column(String(32), nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    mean_confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    words: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)

    scan: Mapped[Scan] = relationship(back_populates="regions")


class ParsedIngredient(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "parsed_ingredients"

    scan_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("scans.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_region_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("text_regions.id", ondelete="SET NULL"),
        nullable=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str] = mapped_column(String(500), nullable=False)
    canonical_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    canonical_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="unresolved", nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="other", index=True, nullable=False)
    match_type: Mapped[str] = mapped_column(String(32), default="none", nullable=False)
    matched_term: Mapped[str | None] = mapped_column(String(255), nullable=True)
    stated_amount: Mapped[str | None] = mapped_column(String(64), nullable=True)
    identifiers: Mapped[dict[str, str]] = mapped_column(JSONType, default=dict, nullable=False)
    ambiguity_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    candidates: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, default=list, nullable=False)

    scan: Mapped[Scan] = relationship(back_populates="ingredients")


class IdempotencyRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint("owner_id", "method", "path", "idempotency_key", name="idempotency_scope"),
    )

    owner_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(255), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_body: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
