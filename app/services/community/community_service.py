"""VayuShield AI Community Action & Ledger Service.

Evidence-based community integrity:
- Removes automatic creation of fictional RWAs/societies when database is empty.
- Provides an honest empty state for fresh installations.
- Supports an explicitly labelled read-only demonstration dataset if requested.
- Fixes the impact ledger: completed tasks alone do not fabricate 150 kg or 25 trips.
- Records actual quantities and evidence where provided.
- Strictly separates user-reported values, independently verified values, and planning projections.
- Never labels unaudited user entries as 'VERIFIED'.
- Protects community mutations against unauthorized editing.
"""

from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import ResourceNotFoundError, ValidationError
from app.db.repositories import CommunityRepository
from app.schemas.community import (
    CommunityActionCategory,
    CommunityActionResponse,
    CommunityGroupResponse,
    CommunityGroupType,
    CommunityLedgerSummary,
    CreateActionRequest,
    CreateGroupRequest,
    UpdateActionStatusRequest,
)


class CommunityService:
    """Manages community clean-air groups, actionable tasks, and audited impact ledger."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = CommunityRepository(db)

    def list_groups(
        self, city: str | None = None, session_id: str | None = None
    ) -> list[CommunityGroupResponse]:
        """List registered community groups with honest action counters."""
        groups = self.repo.list_groups(city)
        results: list[CommunityGroupResponse] = []
        for g in groups:
            actions = g.actions
            completed = sum(1 for a in actions if a.status == "completed")
            is_owner = bool(session_id and g.creator_session_id == session_id)
            results.append(
                CommunityGroupResponse(
                    id=g.id,
                    name=g.name,
                    group_type=g.group_type,
                    city=g.city,
                    locality=g.locality,
                    description=g.description,
                    created_at=g.created_at,
                    action_count=len(actions),
                    completed_action_count=completed,
                    is_demo=bool(getattr(g, "is_demo", False)),
                    is_owner=is_owner,
                )
            )
        return results

    def get_group_response(
        self, group_id: int, session_id: str | None = None
    ) -> CommunityGroupResponse:
        """Get single group by ID."""
        g = self.repo.get_group(group_id)
        if not g:
            raise ResourceNotFoundError("Community group", str(group_id))
        actions = g.actions
        completed = sum(1 for a in actions if a.status == "completed")
        is_owner = bool(session_id and g.creator_session_id == session_id)
        return CommunityGroupResponse(
            id=g.id,
            name=g.name,
            group_type=g.group_type,
            city=g.city,
            locality=g.locality,
            description=g.description,
            created_at=g.created_at,
            action_count=len(actions),
            completed_action_count=completed,
            is_demo=bool(getattr(g, "is_demo", False)),
            is_owner=is_owner,
        )

    def create_group(
        self, req: CreateGroupRequest, session_id: str | None = None
    ) -> CommunityGroupResponse:
        """Register a new community group with strict server-authenticated ownership attribution."""
        if not session_id:
            raise ValidationError(
                "Authentication required: A valid server-authenticated session is required to create a community group."
            )
        data: dict[str, Any] = {
            "name": req.name.strip(),
            "group_type": req.group_type.value,
            "city": req.city.strip(),
            "locality": req.locality.strip(),
            "description": req.description.strip(),
            "creator_session_id": session_id,
            "is_demo": False,
        }
        group = self.repo.create_group(data)
        return CommunityGroupResponse(
            id=group.id,
            name=group.name,
            group_type=group.group_type,
            city=group.city,
            locality=group.locality,
            description=group.description,
            created_at=group.created_at,
            action_count=0,
            completed_action_count=0,
            is_demo=False,
            is_owner=True,
        )

    @staticmethod
    def _redact_personal_details(text: str | None) -> str:
        """Redact personal details (phone numbers, emails) from public text."""
        if not text:
            return ""
        import re

        # Redact 10-digit phone numbers and phone patterns
        sanitized = re.sub(
            r"(\+?\d{1,3}[-.\s]?)?\(?\d{3,4}\)?[-.\s]?\d{3}[-.\s]?\d{4}",
            "[REDACTED CONTACT]",
            text,
        )
        # Redact email addresses
        sanitized = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "[REDACTED EMAIL]", sanitized)
        return sanitized

    @classmethod
    def _serialize_action_response(
        cls, action: Any, is_owner: bool = False
    ) -> CommunityActionResponse:
        """Serialize action model with privacy protection for public/non-owner callers."""
        responsible = action.responsible_person
        evidence = action.evidence_notes or ""

        if not is_owner:
            responsible = cls._redact_personal_details(responsible)
            evidence = cls._redact_personal_details(evidence)

        is_legacy = bool(action.verification_status == "independently_verified")
        legacy_notice = (
            "Legacy historical record — not independently verifiable in this release"
            if is_legacy
            else None
        )
        # In current release, never expose historical reviewer identity as active verification proof
        reviewer_id = None if is_legacy else action.verified_by_reviewer_id
        reviewer_notes = None if is_legacy else action.reviewer_notes

        return CommunityActionResponse(
            id=action.id,
            group_id=action.group_id,
            title=action.title,
            category=action.category,
            responsible_person=responsible,
            due_date=action.due_date,
            status=action.status,
            evidence_notes=evidence,
            quantity=action.quantity,
            quantity_unit=action.quantity_unit,
            impact_type=action.impact_type,
            verification_status=action.verification_status or "projected_estimate",
            verified_by_reviewer_id=reviewer_id,
            verified_at=action.verified_at,
            reviewer_notes=reviewer_notes,
            completed_at=action.completed_at,
            created_at=action.created_at,
            is_legacy_historical=is_legacy,
            legacy_display_notice=legacy_notice,
        )

    def list_actions(
        self, group_id: int, status: str | None = None, session_id: str | None = None
    ) -> list[CommunityActionResponse]:
        """List tasks belonging to a group with privacy protections for public callers."""
        group = self.repo.get_group(group_id)
        if not group:
            raise ResourceNotFoundError("Community group", str(group_id))

        is_owner = bool(session_id and group.creator_session_id == session_id)
        actions = self.repo.list_actions(group_id, status)
        return [self._serialize_action_response(a, is_owner=is_owner) for a in actions]

    def add_action(
        self, group_id: int, req: CreateActionRequest, session_id: str | None = None
    ) -> CommunityActionResponse:
        """Add an action item to a group with strict ownership validation and fail-closed authorization."""
        if not session_id:
            raise ValidationError(
                "Authentication required: A valid server-authenticated session is required to add tasks."
            )

        group = self.repo.get_group(group_id)
        if not group:
            raise ResourceNotFoundError("Community group", str(group_id))

        if getattr(group, "is_demo", False):
            raise ValidationError(
                "Demonstration dataset is read-only. Please create your own community group to log actions."
            )

        # Fail closed if group creator is missing or does not match caller session
        if not group.creator_session_id or group.creator_session_id != session_id:
            raise ValidationError(
                "Unauthorized: Only the authenticated creator of this group may add tasks."
            )

        # Require explicit unit if quantity is provided
        val_quantity, val_unit = self._validate_quantity_and_unit(
            category=req.category.value,
            quantity=req.quantity,
            unit=req.quantity_unit,
        )

        impact_type = req.impact_type
        if not impact_type:
            if req.category == CommunityActionCategory.ANTI_BURNING:
                impact_type = "leaf_waste_diverted_kg"
            elif req.category == CommunityActionCategory.CARPOOLING:
                impact_type = "carpool_shared_trips"

        initial_ver_status = (
            "evidence_submitted"
            if (req.evidence_notes and req.evidence_notes.strip())
            else "projected_estimate"
        )

        action = self.repo.add_action(
            group_id=group_id,
            action_data={
                "title": req.title.strip(),
                "category": req.category.value,
                "responsible_person": req.responsible_person.strip(),
                "due_date": req.due_date.strip(),
                "status": "pending",
                "quantity": val_quantity,
                "quantity_unit": val_unit,
                "impact_type": impact_type,
                "verification_status": initial_ver_status,
                "created_by_session_id": session_id,
                "evidence_notes": req.evidence_notes.strip() if req.evidence_notes else "",
            },
        )
        return self._serialize_action_response(action, is_owner=True)

    @staticmethod
    def _validate_quantity_and_unit(
        category: str, quantity: float | None, unit: str | None
    ) -> tuple[float | None, str | None]:
        """Validate quantity and unit consistency per action category."""
        if quantity is None:
            return None, unit

        if quantity <= 0:
            raise ValidationError("Quantity must be positive.", "quantity")

        if not unit or not unit.strip():
            raise ValidationError(
                f"An explicit compatible unit is required when quantity is specified for {category} actions.",
                "quantity_unit",
            )

        unit_clean = unit.strip().lower()

        if category == "anti_burning":
            allowed_mass = {"kg", "kgs", "kilogram", "kilograms", "ton", "tonne", "tonnes"}
            if unit_clean not in allowed_mass:
                raise ValidationError(
                    f"Anti-burning actions require mass units (kg or tonnes), received '{unit}'.",
                    "quantity_unit",
                )
            if unit_clean in ("ton", "tonne", "tonnes"):
                return round(quantity * 1000.0, 2), "kg"
            return round(quantity, 2), "kg"

        if category == "carpooling":
            allowed_trips = {"trip", "trips", "ride", "rides"}
            if unit_clean not in allowed_trips:
                raise ValidationError(
                    f"Carpooling actions require trip-compatible units (trips), received '{unit}'.",
                    "quantity_unit",
                )
            if quantity != int(quantity):
                raise ValidationError(
                    "Carpooling trip counts cannot be fractional.",
                    "quantity",
                )
            return float(int(quantity)), "trips"

        return round(quantity, 2), unit_clean

    def update_action_status(
        self,
        action_id: int,
        req: UpdateActionStatusRequest,
        session_id: str | None = None,
    ) -> CommunityActionResponse:
        """Update an action's completion state with strict authorization and validation."""
        if not session_id:
            raise ValidationError(
                "Authentication required: A valid server-authenticated session is required to modify tasks."
            )

        from app.db.models import CommunityActionModel

        action_model = self.repo.db.get(CommunityActionModel, action_id)
        if not action_model:
            raise ResourceNotFoundError("Community action", str(action_id))

        group = action_model.group
        if group and getattr(group, "is_demo", False):
            raise ValidationError("Demonstration groups are read-only.")

        # Release Guardrail: Independent verification is disabled for this release
        if req.verification_status == "independently_verified":
            raise ValidationError("Independent verification is disabled for this release.")

        is_creator = bool(
            group and group.creator_session_id and group.creator_session_id == session_id
        )

        if not is_creator:
            raise ValidationError(
                "Unauthorized: Only the community group administrator can modify tasks."
            )

        # Validate quantity and unit: require explicit unit (from request or existing action)
        unit_to_validate = req.quantity_unit or action_model.quantity_unit
        val_quantity, val_unit = self._validate_quantity_and_unit(
            category=action_model.category,
            quantity=req.quantity,
            unit=unit_to_validate,
        )

        has_evidence = bool(req.evidence_notes and req.evidence_notes.strip())

        if req.verification_status in (
            "user_reported",
            "projected_estimate",
            "evidence_submitted",
            "unverified",
        ):
            ver_status = req.verification_status
        elif has_evidence:
            ver_status = "evidence_submitted"
        elif req.status == "completed":
            ver_status = "user_reported"
        else:
            ver_status = action_model.verification_status or "projected_estimate"

        notes = (
            req.evidence_notes if req.evidence_notes is not None else action_model.evidence_notes
        )

        updated = self.repo.update_action_status(
            action_id=action_id,
            status=req.status,
            evidence_notes=notes,
            quantity=val_quantity,
            quantity_unit=val_unit,
            verification_status=ver_status,
            verified_by_reviewer_id=action_model.verified_by_reviewer_id,
            verified_at=action_model.verified_at,
            reviewer_notes=action_model.reviewer_notes,
        )
        if not updated:
            raise ResourceNotFoundError("Community action", str(action_id))

        return self._serialize_action_response(updated, is_owner=True)

    @staticmethod
    def _count_actions(actions: list) -> tuple[int, int, int, int]:
        total = len(actions)
        completed = sum(1 for a in actions if a.status == "completed")
        in_prog = sum(1 for a in actions if a.status == "in_progress")
        pending = sum(1 for a in actions if a.status == "pending")
        return total, completed, in_prog, pending

    @staticmethod
    def _count_categories(completed_actions: list) -> tuple[int, int, int]:
        anti_burning = sum(1 for a in completed_actions if a.category == "anti_burning")
        carpooling = sum(1 for a in completed_actions if a.category == "carpooling")
        dust_control = sum(1 for a in completed_actions if a.category == "dust_control")
        return anti_burning, carpooling, dust_control

    @staticmethod
    def _sum_completed_leaf(completed_actions: list, statuses: tuple[str, ...]) -> float:
        """Sum positive kg quantities for completed anti-burning actions matching verification statuses.

        Strictly excludes records with missing or unclassified units (never assumes 'kg').
        """
        valid_kg = 0.0
        for a in completed_actions:
            if a.category != "anti_burning" or a.quantity is None or a.quantity <= 0:
                continue
            if a.verification_status not in statuses:
                continue

            unit_raw = getattr(a, "quantity_unit", None)
            if not unit_raw:
                continue

            unit_clean = str(unit_raw).strip().lower()
            if unit_clean in ("kg", "kgs", "kilogram", "kilograms"):
                valid_kg += float(a.quantity)
            elif unit_clean in ("ton", "tonne", "tonnes"):
                valid_kg += float(a.quantity) * 1000.0

        return round(valid_kg, 2)

    @classmethod
    def _sum_leaf_metrics(
        cls, actions: list, completed_actions: list
    ) -> tuple[float, float, float, float, float, float, int]:
        explicit_planned_kg = 0.0
        unquantified_planned_count = 0

        # Projected estimates must ONLY use eligible planned or in-progress actions
        for a in actions:
            if a.category != "anti_burning" or a.status not in ("pending", "in_progress"):
                continue
            if a.quantity is None or a.quantity <= 0:
                unquantified_planned_count += 1
                continue

            u = getattr(a, "quantity_unit", None)
            if u:
                u_clean = str(u).strip().lower()
                if u_clean in ("kg", "kgs", "kilogram", "kilograms"):
                    explicit_planned_kg += float(a.quantity)
                elif u_clean in ("ton", "tonne", "tonnes"):
                    explicit_planned_kg += float(a.quantity) * 1000.0

        # Illustrative planning benchmark: 150 kg applies only to eligible unquantified planned actions
        projected_leaf_kg = round(
            explicit_planned_kg + (unquantified_planned_count * 150.0),
            2,
        )
        user_reported_leaf_kg = cls._sum_completed_leaf(
            completed_actions, ("user_reported", "unverified")
        )
        evidence_submitted_leaf_kg = cls._sum_completed_leaf(
            completed_actions, ("evidence_submitted",)
        )
        # Prevent historical independently_verified entries from inflating active verified totals
        legacy_historical_leaf_kg = cls._sum_completed_leaf(
            completed_actions, ("independently_verified",)
        )
        verified_leaf_kg = 0.0
        actual_leaf_total = round(user_reported_leaf_kg + evidence_submitted_leaf_kg, 2)
        total_unclassified_leaf = sum(
            1
            for a in completed_actions
            if a.category == "anti_burning"
            and a.quantity is not None
            and a.quantity > 0
            and (
                not getattr(a, "quantity_unit", None)
                or str(getattr(a, "quantity_unit", "")).strip().lower()
                not in ("kg", "kgs", "kilogram", "kilograms", "ton", "tonne", "tonnes")
            )
        )

        return (
            projected_leaf_kg,
            user_reported_leaf_kg,
            evidence_submitted_leaf_kg,
            verified_leaf_kg,
            legacy_historical_leaf_kg,
            actual_leaf_total,
            total_unclassified_leaf,
        )

    @staticmethod
    def _sum_carpool_metrics(completed_actions: list) -> tuple[int, int, int, int, int]:
        """Sum carpool trips strictly requiring trip-compatible units (never assumes 'trips').

        Returns (user_reported_trips, verified_trips, legacy_trips, actual_trips_total, unclassified_count).
        """
        user_reported_trips = 0
        legacy_trips = 0
        unclassified_count = 0

        for a in completed_actions:
            if a.category != "carpooling" or a.quantity is None or a.quantity <= 0:
                continue

            unit_raw = getattr(a, "quantity_unit", None)
            if not unit_raw:
                unclassified_count += 1
                continue

            unit_clean = str(unit_raw).strip().lower()
            if unit_clean in ("trip", "trips", "ride", "rides"):
                trips_val = int(float(a.quantity))
                if a.verification_status in ("user_reported", "evidence_submitted", "unverified"):
                    user_reported_trips += trips_val
                elif a.verification_status == "independently_verified":
                    legacy_trips += trips_val
            else:
                unclassified_count += 1

        verified_trips = 0
        actual_trips_total = user_reported_trips
        return (
            user_reported_trips,
            verified_trips,
            legacy_trips,
            actual_trips_total,
            unclassified_count,
        )

    @staticmethod
    def _determine_audit_status(
        completed: int,
        actual_leaf_total: float,
        actual_trips_total: int,
        verified_leaf_kg: float,
        user_reported_leaf_kg: float,
        evidence_submitted_leaf_kg: float,
    ) -> str:
        if completed > 0 and actual_leaf_total == 0.0 and actual_trips_total == 0:
            return "tasks_completed_no_quantitative_metrics"
        if evidence_submitted_leaf_kg > 0:
            return "evidence_submitted"
        if user_reported_leaf_kg > 0 or actual_trips_total > 0:
            return "user_reported_unverified"
        if completed > 0:
            return "user_reported_unverified"
        return "planning_stage"

    def get_community_ledger(self, group_id: int) -> CommunityLedgerSummary:
        """Calculate aggregated impact ledger strictly derived from documented records with audit separation."""
        group = self.repo.get_group(group_id)
        if not group:
            raise ResourceNotFoundError("Community group", str(group_id))

        actions = group.actions
        total, completed, in_prog, pending = self._count_actions(actions)
        completed_actions = [a for a in actions if a.status == "completed"]
        anti_burning, carpooling, dust_control = self._count_categories(completed_actions)

        (
            projected_leaf_kg,
            user_reported_leaf_kg,
            evidence_submitted_leaf_kg,
            verified_leaf_kg,
            legacy_leaf_kg,
            actual_leaf_total,
            unclass_leaf,
        ) = self._sum_leaf_metrics(actions, completed_actions)

        user_reported_trips, verified_trips, legacy_trips, actual_trips_total, unclass_carpool = (
            self._sum_carpool_metrics(completed_actions)
        )

        audit_status = self._determine_audit_status(
            completed,
            actual_leaf_total,
            actual_trips_total,
            verified_leaf_kg,
            user_reported_leaf_kg,
            evidence_submitted_leaf_kg,
        )

        return CommunityLedgerSummary(
            group_id=group.id,
            group_name=group.name,
            total_actions=total,
            completed_actions=completed,
            pending_actions=pending,
            in_progress_actions=in_prog,
            anti_burning_actions=anti_burning,
            carpooling_actions=carpooling,
            dust_control_actions=dust_control,
            estimated_leaf_waste_saved_kg=actual_leaf_total,
            estimated_vehicle_trips_saved=actual_trips_total,
            projected_estimate_leaf_waste_kg=projected_leaf_kg,
            user_reported_leaf_waste_kg=user_reported_leaf_kg,
            evidence_submitted_leaf_waste_kg=evidence_submitted_leaf_kg,
            independently_verified_leaf_waste_kg=verified_leaf_kg,
            legacy_historical_leaf_waste_kg=legacy_leaf_kg,
            user_reported_trips_saved=user_reported_trips,
            independently_verified_trips_saved=verified_trips,
            legacy_historical_trips_saved=legacy_trips,
            unclassified_quantity_actions=unclass_leaf + unclass_carpool,
            ledger_audit_status=audit_status,
        )

    def seed_demo_dataset(self) -> list[CommunityGroupResponse]:
        """Seed explicitly labelled read-only demonstration dataset if database is empty."""
        existing = self.repo.list_groups()
        if existing:
            return self.list_groups()

        # Seed Delhi RWA explicitly marked as DEMO
        g1 = self.repo.create_group(
            {
                "name": "[DEMO - Read Only] Mayur Vihar Phase 1 Pocket-1 RWA",
                "group_type": CommunityGroupType.RWA.value,
                "city": "Delhi",
                "locality": "Mayur Vihar Phase 1",
                "description": "Demonstration RWA showing sample clean-air patrols and leaf-composting workflows.",
                "creator_session_id": "demo_session",
                "is_demo": True,
            }
        )
        self.repo.add_action(
            group_id=g1.id,
            action_data={
                "title": "Night Patrol against Dry Leaf and Waste Burning",
                "category": CommunityActionCategory.ANTI_BURNING.value,
                "responsible_person": "Night Patrol Team Lead (Resident Committee)",
                "due_date": "Daily (10 PM - 5 AM)",
                "status": "pending",
                "quantity": None,
                "quantity_unit": "kg",
                "impact_type": "leaf_waste_diverted_kg",
                "verification_status": "unverified",
                "created_by_session_id": "demo_session",
                "evidence_notes": "",
            },
        )
        self.repo.add_action(
            group_id=g1.id,
            action_data={
                "title": "Establish Community Composting Pit for Park Fallen Leaves",
                "category": CommunityActionCategory.ANTI_BURNING.value,
                "responsible_person": "Horticulture Committee",
                "due_date": "Weekly Saturday",
                "status": "pending",
                "quantity": None,
                "quantity_unit": "kg",
                "impact_type": "leaf_waste_diverted_kg",
                "verification_status": "unverified",
                "created_by_session_id": "demo_session",
                "evidence_notes": "",
            },
        )

        return self.list_groups()
