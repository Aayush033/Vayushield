"""VayuShield AI Community Action Schemas."""

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field, field_validator


class CommunityGroupType(str, Enum):
    """Classification of community organization."""

    RWA = "rwa"
    HOUSING_SOCIETY = "housing_society"
    SCHOOL = "school"
    RESIDENT_NETWORK = "resident_network"


class CommunityActionCategory(str, Enum):
    """Action categories for community clean-air interventions."""

    ANTI_BURNING = "anti_burning"
    CARPOOLING = "carpooling"
    IDLING_REDUCTION = "idling_reduction"
    DUST_CONTROL = "dust_control"
    INDOOR_SAFETY = "indoor_safety"
    AWARENESS = "awareness"


class CreateGroupRequest(BaseModel):
    """Payload to create a new community group."""

    name: str = Field(min_length=3, max_length=150)
    group_type: CommunityGroupType = CommunityGroupType.RWA
    city: str = Field(default="Delhi", min_length=2, max_length=100)
    locality: str = Field(default="", max_length=150)
    description: str = Field(default="", max_length=500)
    session_id: str | None = None


class CommunityGroupResponse(BaseModel):
    """Community group representation."""

    id: int
    name: str
    group_type: str
    city: str
    locality: str
    description: str
    created_at: datetime
    action_count: int = 0
    completed_action_count: int = 0
    is_demo: bool = False
    is_owner: bool = False


class CreateActionRequest(BaseModel):
    """Payload to add an action to a community group."""

    title: str = Field(min_length=3, max_length=200)
    category: CommunityActionCategory = CommunityActionCategory.ANTI_BURNING
    responsible_person: str = Field(default="Committee", max_length=100)
    due_date: str = Field(default="", max_length=50)
    quantity: float | None = None
    quantity_unit: str | None = None
    impact_type: str | None = None
    evidence_notes: str | None = None
    session_id: str | None = None


class UpdateActionStatusRequest(BaseModel):
    """Payload to update an action's completion status."""

    status: str = Field(pattern="^(pending|in_progress|completed)$")
    evidence_notes: str | None = None
    quantity: float | None = None
    quantity_unit: str | None = None
    verification_status: str | None = None
    session_id: str | None = None

    @field_validator("verification_status")
    @classmethod
    def validate_verification_status(cls, v: str | None) -> str | None:
        if v is None:
            return None
        if v == "independently_verified":
            raise ValueError("Independent verification is disabled for this release.")
        if v not in ("projected_estimate", "user_reported", "evidence_submitted", "unverified"):
            raise ValueError(f"Invalid verification status '{v}'.")
        return v


class CommunityActionResponse(BaseModel):
    """Single actionable community item."""

    id: int
    group_id: int
    title: str
    category: str
    responsible_person: str
    due_date: str
    status: str
    evidence_notes: str = ""
    quantity: float | None = None
    quantity_unit: str | None = None
    impact_type: str | None = None
    verification_status: str = "projected_estimate"
    verified_by_reviewer_id: str | None = None
    verified_at: datetime | None = None
    reviewer_notes: str | None = None
    completed_at: datetime | None = None
    created_at: datetime
    is_legacy_historical: bool = False
    legacy_display_notice: str | None = None


class CommunityLedgerSummary(BaseModel):
    """Aggregated community impact ledger metrics with strict audit separation."""

    group_id: int
    group_name: str
    total_actions: int
    completed_actions: int
    pending_actions: int
    in_progress_actions: int
    anti_burning_actions: int
    carpooling_actions: int
    dust_control_actions: int
    # Actual quantities from records:
    estimated_leaf_waste_saved_kg: float = 0.0
    estimated_vehicle_trips_saved: int = 0
    # Audit separation:
    projected_estimate_leaf_waste_kg: float = 0.0
    user_reported_leaf_waste_kg: float = 0.0
    evidence_submitted_leaf_waste_kg: float = 0.0
    independently_verified_leaf_waste_kg: float = 0.0
    legacy_historical_leaf_waste_kg: float = 0.0
    user_reported_trips_saved: int = 0
    independently_verified_trips_saved: int = 0
    legacy_historical_trips_saved: int = 0
    unclassified_quantity_actions: int = 0
    ledger_audit_status: str = "planning_stage"
