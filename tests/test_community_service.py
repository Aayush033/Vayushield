"""Tests for Community Action Service, Ownership Security, and Evidence Ledger."""

from collections.abc import Generator
from typing import Any

import pytest
from pydantic import ValidationError as PydanticValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import ValidationError
from app.db.database import Base
from app.db.models import CommunityActionModel
from app.schemas.community import (
    CommunityActionCategory,
    CommunityGroupType,
    CreateActionRequest,
    CreateGroupRequest,
    UpdateActionStatusRequest,
)
from app.services.community.community_service import CommunityService

_test_engines: list[Any] = []


def get_test_db_session() -> sessionmaker:
    """Create in-memory SQLite database for isolated testing."""
    from sqlalchemy.pool import StaticPool

    test_engine = create_engine(
        "sqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    _test_engines.append(test_engine)
    return sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(autouse=True)
def cleanup_test_database_engines() -> Generator[None, None, None]:
    """Clean up and dispose all in-memory database engines after each test."""
    yield
    while _test_engines:
        eng = _test_engines.pop()
        try:
            eng.dispose()
        except Exception:
            pass


def test_fresh_database_has_no_fictional_groups() -> None:
    """Regression Test: Verify fresh installation contains NO fictional real-world RWA groups."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)
        groups = service.list_groups()
        assert len(groups) == 0, (
            "Fresh database must start empty without auto-seeded fictional groups"
        )


def test_completed_task_does_not_fabricate_unsupported_metrics() -> None:
    """Regression Test: Completed task alone must not fabricate 150 kg leaf waste or 25 carpool trips."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)

        group = service.create_group(
            CreateGroupRequest(
                name="Greenwood Society",
                group_type=CommunityGroupType.HOUSING_SOCIETY,
                city="Delhi",
                locality="Sector 13",
            ),
            session_id="owner_session_12345",
        )

        # Add task with NO quantitative measurements specified
        action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Night leaf burning patrol",
                category=CommunityActionCategory.ANTI_BURNING,
                responsible_person="Security Team",
            ),
            session_id="owner_session_12345",
        )

        # Mark completed without quantitative measurement
        service.update_action_status(
            action.id,
            UpdateActionStatusRequest(
                status="completed",
                evidence_notes="Patrol completed, no active open fires spotted.",
            ),
            session_id="owner_session_12345",
        )

        ledger = service.get_community_ledger(group.id)
        assert ledger.total_actions == 1
        assert ledger.completed_actions == 1
        # MUST NOT fabricate 150 kg for a completed task without documented measurement!
        assert ledger.estimated_leaf_waste_saved_kg == 0.0
        assert ledger.user_reported_leaf_waste_kg == 0.0
        assert ledger.independently_verified_leaf_waste_kg == 0.0
        # Completed task must NOT fabricate or increase projected estimates
        assert ledger.projected_estimate_leaf_waste_kg == 0.0
        # MUST NOT label as verified!
        assert (
            "verified" not in ledger.ledger_audit_status.lower()
            or ledger.ledger_audit_status == "tasks_completed_no_quantitative_metrics"
        )


def test_evidence_ledger_quantitative_recording_and_audit_separation() -> None:
    """Verify recording of actual quantities and strict separation of user-reported vs verified."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)

        group = service.create_group(
            CreateGroupRequest(
                name="Eco-Enclave Residents",
                group_type=CommunityGroupType.RESIDENT_NETWORK,
                city="Gurugram",
                locality="DLF Phase 4",
            ),
            session_id="admin_session_token_1",
        )

        # 1. Action with user-reported quantity
        a1 = service.add_action(
            group.id,
            CreateActionRequest(
                title="Compost pit collection",
                category=CommunityActionCategory.ANTI_BURNING,
                responsible_person="Gardener",
                quantity=45.0,
                quantity_unit="kg",
            ),
            session_id="admin_session_token_1",
        )
        service.update_action_status(
            a1.id,
            UpdateActionStatusRequest(
                status="completed",
                evidence_notes="User self-reported 45 kg leaves weighed on scale",
                quantity=45.0,
                verification_status="user_reported",
            ),
            session_id="admin_session_token_1",
        )

        # 2. Action with evidence notes submitted by group administrator
        a2 = service.add_action(
            group.id,
            CreateActionRequest(
                title="Municipal composting transfer",
                category=CommunityActionCategory.ANTI_BURNING,
                responsible_person="RWA Supervisor",
                quantity=80.0,
                quantity_unit="kg",
            ),
            session_id="admin_session_token_1",
        )
        service.update_action_status(
            a2.id,
            UpdateActionStatusRequest(
                status="completed",
                evidence_notes="Municipal weighbridge receipt #MB-9921 attached",
                quantity=80.0,
                verification_status="evidence_submitted",
            ),
            session_id="admin_session_token_1",
        )

        ledger = service.get_community_ledger(group.id)
        assert ledger.user_reported_leaf_waste_kg == 45.0
        assert ledger.evidence_submitted_leaf_waste_kg == 80.0
        assert ledger.estimated_leaf_waste_saved_kg == 125.0
        assert ledger.ledger_audit_status == "evidence_submitted"


def test_community_unauthorized_mutation_protection() -> None:
    """Verify that unauthorized sessions cannot modify group tasks."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)

        group = service.create_group(
            CreateGroupRequest(
                name="Authorized Society",
                group_type=CommunityGroupType.HOUSING_SOCIETY,
                city="Delhi",
                locality="Mayur Vihar",
            ),
            session_id="valid_creator_session_token",
        )

        # Unauthorized session attempts to add an action
        with pytest.raises(ValidationError):
            service.add_action(
                group.id,
                CreateActionRequest(
                    title="Malicious or unauthorized task",
                    category=CommunityActionCategory.ANTI_BURNING,
                ),
                session_id="unauthorized_rogue_session_token",
            )


def test_self_award_independent_verification_without_reviewer_downgraded() -> None:
    """Verify that user cannot award independent verification since it is disabled for this release."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)

        group = service.create_group(
            CreateGroupRequest(
                name="Verification Test RWA",
                group_type=CommunityGroupType.RWA,
                city="Delhi",
                locality="Sector 5",
            ),
            session_id="creator_session_token_1",
        )

        action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Leaf composting pit",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=100.0,
                quantity_unit="kg",
            ),
            session_id="creator_session_token_1",
        )

        # User attempts to award 'independently_verified' -> strictly rejected with ValidationError
        with pytest.raises(PydanticValidationError) as exc:
            service.update_action_status(
                action.id,
                UpdateActionStatusRequest(
                    status="completed",
                    evidence_notes="I completed this myself yesterday and diverted 100kg",
                    verification_status="independently_verified",
                ),
                session_id="creator_session_token_1",
            )
        assert "Independent verification is disabled" in str(exc.value)


def test_community_quantity_and_unit_validation() -> None:
    """Verify strict quantity, sign, and unit consistency rules across categories."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)

        group = service.create_group(
            CreateGroupRequest(
                name="Validation RWA", group_type=CommunityGroupType.RWA, city="Delhi"
            ),
            session_id="creator_session_token_1",
        )

        action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Anti-burning Patrol",
                category=CommunityActionCategory.ANTI_BURNING,
            ),
            session_id="creator_session_token_1",
        )

        # 1. Negative quantity rejected
        with pytest.raises(ValidationError) as exc_neg:
            service.update_action_status(
                action.id,
                UpdateActionStatusRequest(status="completed", quantity=-50.0, quantity_unit="kg"),
                session_id="creator_session_token_1",
            )
        assert "Quantity must be positive" in str(exc_neg.value)

        # 2. Incompatible unit for anti-burning (trips instead of mass)
        with pytest.raises(ValidationError) as exc_unit:
            service.update_action_status(
                action.id,
                UpdateActionStatusRequest(status="completed", quantity=10.0, quantity_unit="trips"),
                session_id="creator_session_token_1",
            )
        assert "mass units" in str(exc_unit.value)

        # 3. Valid tonnes converted to kg
        updated_ton = service.update_action_status(
            action.id,
            UpdateActionStatusRequest(status="completed", quantity=1.5, quantity_unit="tonnes"),
            session_id="creator_session_token_1",
        )
        assert updated_ton.quantity == 1500.0
        assert updated_ton.quantity_unit == "kg"

        # 4. Carpooling with non-trip unit (kg) rejected
        carpool_action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Carpool Cluster", category=CommunityActionCategory.CARPOOLING
            ),
            session_id="creator_session_token_1",
        )
        with pytest.raises(ValidationError) as exc_carpool:
            service.update_action_status(
                carpool_action.id,
                UpdateActionStatusRequest(status="completed", quantity=5.0, quantity_unit="kg"),
                session_id="creator_session_token_1",
            )
        assert "trip-compatible units" in str(exc_carpool.value)

        # 5. Carpooling with fractional trip count rejected
        with pytest.raises(ValidationError) as exc_frac:
            service.update_action_status(
                carpool_action.id,
                UpdateActionStatusRequest(status="completed", quantity=4.5, quantity_unit="trips"),
                session_id="creator_session_token_1",
            )
        assert "cannot be fractional" in str(exc_frac.value)

        # 6. Unspecified unit when quantity is given rejected on update for action without unit
        no_unit_action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Action Without Quantity Or Unit",
                category=CommunityActionCategory.ANTI_BURNING,
            ),
            session_id="creator_session_token_1",
        )
        with pytest.raises(ValidationError) as exc_no_unit:
            service.update_action_status(
                no_unit_action.id,
                UpdateActionStatusRequest(status="completed", quantity=50.0, quantity_unit=None),
                session_id="creator_session_token_1",
            )
        assert "explicit compatible unit is required" in str(exc_no_unit.value)

        # 7. Unspecified unit when quantity is given rejected on creation
        with pytest.raises(ValidationError) as exc_create_no_unit:
            service.add_action(
                group.id,
                CreateActionRequest(
                    title="No Unit Action",
                    category=CommunityActionCategory.ANTI_BURNING,
                    quantity=100.0,
                    quantity_unit=None,
                ),
                session_id="creator_session_token_1",
            )
        assert "explicit compatible unit is required" in str(exc_create_no_unit.value)


def test_public_community_action_privacy_redaction() -> None:
    """Verify personal details (phone, email) are redacted when listing actions for public callers."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)
        owner_sid = "privacy_owner_session_token_123"

        group = service.create_group(
            CreateGroupRequest(
                name="Privacy Test RWA", group_type=CommunityGroupType.RWA, city="Delhi"
            ),
            session_id=owner_sid,
        )

        service.add_action(
            group.id,
            CreateActionRequest(
                title="Patrol by Resident",
                category=CommunityActionCategory.ANTI_BURNING,
                responsible_person="Rajesh Sharma (Call +91 9876543210 / contact@rwa.org)",
                evidence_notes="Resident reported incident to president@rwa.org, phone 9812345678",
            ),
            session_id=owner_sid,
        )

        # Owner listing actions: full details visible
        owner_actions = service.list_actions(group.id, session_id=owner_sid)
        assert len(owner_actions) == 1
        assert "9876543210" in owner_actions[0].responsible_person
        assert "contact@rwa.org" in owner_actions[0].responsible_person
        assert "president@rwa.org" in owner_actions[0].evidence_notes

        # Public listing actions (no session or different session): personal details redacted
        public_actions = service.list_actions(group.id, session_id=None)
        assert len(public_actions) == 1
        assert "9876543210" not in public_actions[0].responsible_person
        assert "contact@rwa.org" not in public_actions[0].responsible_person
        assert "[REDACTED CONTACT]" in public_actions[0].responsible_person
        assert "[REDACTED EMAIL]" in public_actions[0].responsible_person
        assert "president@rwa.org" not in public_actions[0].evidence_notes
        assert "9812345678" not in public_actions[0].evidence_notes
        assert "[REDACTED CONTACT]" in public_actions[0].evidence_notes
        assert "[REDACTED EMAIL]" in public_actions[0].evidence_notes


def test_legacy_independently_verified_presentation() -> None:
    """Legacy Verification Test: Historical records with independently_verified are presented safely.

    Verifies:
    - is_legacy_historical is True
    - legacy_display_notice is populated
    - verified_by_reviewer_id is withheld (None)
    - active verified totals remain 0 in ledger summary
    - historical_legacy_verified_actions is counted
    """
    from app.db.models import CommunityActionModel

    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)
        owner_sid = "legacy_test_owner_sid"
        group = service.create_group(
            CreateGroupRequest(
                name="Legacy Audit Group",
                group_type=CommunityGroupType.RWA,
                city="Delhi",
            ),
            session_id=owner_sid,
        )
        action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Historical Verified Action",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=100.0,
                quantity_unit="kg",
            ),
            session_id=owner_sid,
        )
        # Directly simulate a historical database record that was stored as independently_verified
        db_action = (
            session.query(CommunityActionModel).filter(CommunityActionModel.id == action.id).first()
        )
        assert db_action is not None
        db_action.verification_status = "independently_verified"
        db_action.status = "completed"
        db_action.verified_by_reviewer_id = "old_reviewer_identity_99"
        db_action.reviewer_notes = "Historical reviewer audit note"
        session.commit()

        # Retrieve action via service
        actions = service.list_actions(group.id, session_id=owner_sid)
        assert len(actions) == 1
        act = actions[0]
        assert act.is_legacy_historical is True
        assert (
            act.legacy_display_notice
            == "Legacy historical record — not independently verifiable in this release"
        )
        assert act.verified_by_reviewer_id is None
        assert act.reviewer_notes is None

        # Ledger summary: active verified total must remain 0, legacy total tracked separately
        ledger = service.get_community_ledger(group.id)
        assert ledger.independently_verified_leaf_waste_kg == 0.0
        assert ledger.legacy_historical_leaf_waste_kg == 100.0


def test_legacy_community_quantity_units_unclassified() -> None:
    """Legacy Quantity Units Test: Records with missing/unclassified units are excluded from physical totals.

    Verifies:
    - Missing units are excluded from total_leaf_waste_diverted_kg and total_carpool_trips
    - Unclassified records increment unclassified_quantity_actions
    - Valid units (kg, tonne, trips) are correctly accumulated
    """
    from app.db.models import CommunityActionModel

    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)
        owner_sid = "unclassified_units_owner_sid"
        group = service.create_group(
            CreateGroupRequest(
                name="Unit Diversity RWA",
                group_type=CommunityGroupType.RWA,
                city="Delhi",
            ),
            session_id=owner_sid,
        )
        # 1. Valid leaf waste action: 50 kg
        a1 = service.add_action(
            group.id,
            CreateActionRequest(
                title="Leaf Waste Batch 1",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=50.0,
                quantity_unit="kg",
            ),
            session_id=owner_sid,
        )
        service.update_action_status(
            a1.id,
            UpdateActionStatusRequest(status="completed"),
            session_id=owner_sid,
        )

        # 2. Historical leaf waste action with MISSING unit
        a2 = service.add_action(
            group.id,
            CreateActionRequest(
                title="Legacy Leaf Waste No Unit",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=500.0,
                quantity_unit="kg",
            ),
            session_id=owner_sid,
        )
        # Corrupt/strip the unit directly in DB to simulate legacy row
        db_a2 = session.query(CommunityActionModel).filter(CommunityActionModel.id == a2.id).first()
        assert db_a2 is not None
        db_a2.quantity_unit = None
        db_a2.status = "completed"
        session.commit()

        # 3. Valid carpool action: 10 trips
        a3 = service.add_action(
            group.id,
            CreateActionRequest(
                title="Carpool Shift 1",
                category=CommunityActionCategory.CARPOOLING,
                quantity=10.0,
                quantity_unit="trips",
            ),
            session_id=owner_sid,
        )
        service.update_action_status(
            a3.id,
            UpdateActionStatusRequest(status="completed"),
            session_id=owner_sid,
        )

        # 4. Historical carpool action with MISSING unit
        a4 = service.add_action(
            group.id,
            CreateActionRequest(
                title="Legacy Carpool No Unit",
                category=CommunityActionCategory.CARPOOLING,
                quantity=100.0,
                quantity_unit="trips",
            ),
            session_id=owner_sid,
        )
        db_a4 = session.query(CommunityActionModel).filter(CommunityActionModel.id == a4.id).first()
        assert db_a4 is not None
        db_a4.quantity_unit = None
        db_a4.status = "completed"
        session.commit()

        ledger = service.get_community_ledger(group.id)
        # Physical leaf total must only include the 50 kg action, NOT the 500 unclassified action
        assert ledger.estimated_leaf_waste_saved_kg == 50.0
        # Carpool trips must only include the 10 trips, NOT the 100 unclassified trips
        assert ledger.estimated_vehicle_trips_saved == 10
        # Unclassified counter must record both missing unit actions
        assert ledger.unclassified_quantity_actions == 2


def test_projected_leaf_quantity_aggregation_lifecycle() -> None:
    """Regression Test for Community Projected Quantity Aggregation Lifecycle.

    Verifies:
    1. Planned task with explicit quantity increases projected estimate.
    2. In-progress task with explicit quantity increases projected estimate.
    3. Completed user-reported task (40 kg) does NOT increase projected estimate (belongs in user_reported).
    4. Completed evidence-submitted task (60 kg) does NOT increase projected estimate (belongs in evidence_submitted).
    5. Planned unquantified task receives the illustrative 150 kg benchmark.
    6. Legacy missing-unit quantity is excluded from physical and projected totals (counted as unclassified).
    7. Mixed planned and completed tasks maintain strict segregation without double-counting.
    """
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)
        owner_sid = "lifecycle_test_owner_sid"
        group = service.create_group(
            CreateGroupRequest(
                name="Lifecycle Test RWA",
                group_type=CommunityGroupType.RWA,
                city="Delhi",
            ),
            session_id=owner_sid,
        )

        # 3. Completed user-reported task: 40 kg
        a_completed_user = service.add_action(
            group.id,
            CreateActionRequest(
                title="Completed Leaf Waste Drop",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=40.0,
                quantity_unit="kg",
            ),
            session_id=owner_sid,
        )
        service.update_action_status(
            a_completed_user.id,
            UpdateActionStatusRequest(
                status="completed",
                verification_status="user_reported",
            ),
            session_id=owner_sid,
        )

        # Baseline: Completed action with 40 kg user-reported MUST NOT increase projected estimate!
        ledger_step1 = service.get_community_ledger(group.id)
        assert ledger_step1.user_reported_leaf_waste_kg == 40.0
        assert ledger_step1.estimated_leaf_waste_saved_kg == 40.0
        assert ledger_step1.projected_estimate_leaf_waste_kg == 0.0, (
            "Completed 40 kg action must not contribute to projected estimates!"
        )

        # 4. Completed evidence-submitted task: 60 kg
        a_completed_evid = service.add_action(
            group.id,
            CreateActionRequest(
                title="Municipal Weighbridge Compost Batch",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=60.0,
                quantity_unit="kg",
            ),
            session_id=owner_sid,
        )
        service.update_action_status(
            a_completed_evid.id,
            UpdateActionStatusRequest(
                status="completed",
                evidence_notes="Municipal receipt #WB-8812 attached",
                verification_status="evidence_submitted",
            ),
            session_id=owner_sid,
        )

        ledger_step2 = service.get_community_ledger(group.id)
        assert ledger_step2.evidence_submitted_leaf_waste_kg == 60.0
        assert ledger_step2.user_reported_leaf_waste_kg == 40.0
        assert ledger_step2.estimated_leaf_waste_saved_kg == 100.0
        assert ledger_step2.projected_estimate_leaf_waste_kg == 0.0, (
            "Neither completed action should increase projected estimates!"
        )

        # 1. Planned task with explicit quantity: 50 kg
        service.add_action(
            group.id,
            CreateActionRequest(
                title="Upcoming Pit Digging",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=50.0,
                quantity_unit="kg",
            ),
            session_id=owner_sid,
        )

        ledger_step3 = service.get_community_ledger(group.id)
        assert ledger_step3.projected_estimate_leaf_waste_kg == 50.0

        # 2. In-progress task with explicit quantity: 0.03 tonnes = 30 kg
        a_in_progress = service.add_action(
            group.id,
            CreateActionRequest(
                title="Park Leaf Collection",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=0.03,
                quantity_unit="tonne",
            ),
            session_id=owner_sid,
        )
        service.update_action_status(
            a_in_progress.id,
            UpdateActionStatusRequest(status="in_progress"),
            session_id=owner_sid,
        )

        ledger_step4 = service.get_community_ledger(group.id)
        assert ledger_step4.projected_estimate_leaf_waste_kg == 80.0  # 50 + 30

        # 5. Planned unquantified task: gets 150 kg benchmark
        service.add_action(
            group.id,
            CreateActionRequest(
                title="Weekend Patrol",
                category=CommunityActionCategory.ANTI_BURNING,
            ),
            session_id=owner_sid,
        )

        ledger_step5 = service.get_community_ledger(group.id)
        assert ledger_step5.projected_estimate_leaf_waste_kg == 230.0  # 80 + 150

        # 6. Legacy missing-unit quantity on completed action
        a_legacy = service.add_action(
            group.id,
            CreateActionRequest(
                title="Legacy Unclassified Action",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=500.0,
                quantity_unit="kg",
            ),
            session_id=owner_sid,
        )
        db_legacy = (
            session.query(CommunityActionModel)
            .filter(CommunityActionModel.id == a_legacy.id)
            .first()
        )
        assert db_legacy is not None
        db_legacy.quantity_unit = None
        db_legacy.status = "completed"
        session.commit()

        # 7. Mixed planned and completed tasks: comprehensive validation
        ledger_final = service.get_community_ledger(group.id)
        assert ledger_final.total_actions == 6
        assert ledger_final.completed_actions == 3
        assert ledger_final.pending_actions == 2
        assert ledger_final.in_progress_actions == 1
        assert ledger_final.user_reported_leaf_waste_kg == 40.0
        assert ledger_final.evidence_submitted_leaf_waste_kg == 60.0
        assert ledger_final.estimated_leaf_waste_saved_kg == 100.0
        assert ledger_final.projected_estimate_leaf_waste_kg == 230.0
        assert ledger_final.unclassified_quantity_actions == 1
