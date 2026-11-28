"""VayuShield AI Database ORM Models."""

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utc_now() -> datetime:
    """Return timezone-aware current UTC datetime."""
    return datetime.now(UTC)


class HouseholdProfileModel(Base):
    """Stores user household profile configuration."""

    __tablename__ = "household_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    city: Mapped[str] = mapped_column(String(100), default="Delhi")
    household_size: Mapped[int] = mapped_column(Integer, default=4)
    daily_commute_km: Mapped[float] = mapped_column(Float, default=15.0)
    primary_commute_mode: Mapped[str] = mapped_column(String(50), default="solo_petrol_car")
    cooking_fuel: Mapped[str] = mapped_column(String(50), default="lpg")
    heating_fuel: Mapped[str] = mapped_column(String(50), default="none")
    room_length_m: Mapped[float] = mapped_column(Float, default=4.0)
    room_width_m: Mapped[float] = mapped_column(Float, default=3.5)
    room_height_m: Mapped[float] = mapped_column(Float, default=3.0)
    existing_purifier_cadr: Mapped[float] = mapped_column(Float, default=0.0)
    has_children: Mapped[bool] = mapped_column(Boolean, default=False)
    has_elderly: Mapped[bool] = mapped_column(Boolean, default=False)
    has_respiratory_risk: Mapped[bool] = mapped_column(Boolean, default=False)
    consent_given: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now
    )


class SavedImpactScenarioModel(Base):
    """Stores user-saved habit swap simulation results."""

    __tablename__ = "saved_impact_scenarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    session_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    habit_id: Mapped[str] = mapped_column(String(64), nullable=False)
    alternative_id: Mapped[str] = mapped_column(String(64), nullable=False)
    activity_quantity: Mapped[float] = mapped_column(Float, nullable=False)
    co2e_avoided_kg_month: Mapped[float] = mapped_column(Float, nullable=False)
    pm25_avoided_g_month: Mapped[float] = mapped_column(Float, nullable=False)
    inr_saved_month: Mapped[float] = mapped_column(Float, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CommunityGroupModel(Base):
    """Stores community groups such as RWAs, housing societies, or schools."""

    __tablename__ = "community_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    group_type: Mapped[str] = mapped_column(String(50), default="rwa")
    city: Mapped[str] = mapped_column(String(100), default="Delhi")
    locality: Mapped[str] = mapped_column(String(150), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    creator_session_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    actions: Mapped[list["CommunityActionModel"]] = relationship(
        "CommunityActionModel", back_populates="group", cascade="all, delete-orphan"
    )
    briefs: Mapped[list["SavedActionBriefModel"]] = relationship(
        "SavedActionBriefModel", back_populates="group", cascade="all, delete-orphan"
    )


class CommunityActionModel(Base):
    """Stores individual actionable community tasks."""

    __tablename__ = "community_actions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("community_groups.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="anti_burning")
    responsible_person: Mapped[str] = mapped_column(String(100), default="Committee")
    due_date: Mapped[str] = mapped_column(String(50), default="")
    status: Mapped[str] = mapped_column(
        String(30), default="pending"
    )  # pending, in_progress, completed
    quantity: Mapped[float | None] = mapped_column(Float, nullable=True)
    quantity_unit: Mapped[str | None] = mapped_column(String(50), nullable=True)
    impact_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="projected_estimate")
    created_by_session_id: Mapped[str] = mapped_column(String(128), default="")
    evidence_notes: Mapped[str] = mapped_column(Text, default="")
    verified_by_reviewer_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    group: Mapped["CommunityGroupModel"] = relationship(
        "CommunityGroupModel", back_populates="actions"
    )


class SavedActionBriefModel(Base):
    """Stores AI-generated RWA Action Briefs."""

    __tablename__ = "saved_action_briefs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("community_groups.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    brief_markdown: Mapped[str] = mapped_column(Text, nullable=False)
    model_used: Mapped[str] = mapped_column(String(100), default="gemini-3.8-flash")
    aqi_context: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    group: Mapped["CommunityGroupModel"] = relationship(
        "CommunityGroupModel", back_populates="briefs"
    )
