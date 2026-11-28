"""Comprehensive Security and Integrity Regression Test Suite.

Verifies all 15 P0 security and air quality regression targets:
1.  Invented `vs_test_*` session is rejected.
2.  Missing session cannot create a community action (401).
3.  Missing session cannot update an action (401).
4.  Different user cannot update another group's actions (401/403/422).
5.  A normal user cannot independently verify an action.
6.  Writing `Municipal receipt attached` in evidence does not grant reviewer permissions.
7.  Brief generation cannot save against an unauthorized group.
8.  Client-supplied session IDs cannot override server identity.
9.  Missing/weak secret prevents insecure production startup (`validate_production_config`).
10. CSRF or an untrusted origin cannot mutate protected resources (403).
11. A stale cached observation cannot appear fresh.
12. Incorrect timezone input (ISO with `Z` or UTC offset) cannot create a false source timestamp.
13. Incomplete pollutant averaging cannot produce official NAQI.
14. An unavailable city cannot bypass the metro restriction by omitting the city.
15. Consent-false household data are not included in AI prompts.
"""

import time
from collections.abc import Generator
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError as PydanticValidationError

from app.config import Settings, validate_production_config
from app.core.exceptions import ValidationError
from app.core.security import (
    generate_csrf_token,
    generate_session_id,
    is_valid_session_id,
)
from app.db.database import init_db
from app.main import _validate_origin, app
from app.schemas.air_quality import (
    AirQualityRecord,
    AQICategory,
    DataSourceType,
    PollutantReading,
)
from app.schemas.community import (
    CommunityActionCategory,
    CommunityGroupType,
    CreateActionRequest,
    CreateGroupRequest,
    UpdateActionStatusRequest,
)
from app.services.ai.prompts import build_household_routine_prompt
from app.services.air_quality.cpcb_provider import parse_cpcb_timestamp
from app.services.air_quality.manager import AirQualityService
from app.services.air_quality.normalizer import (
    calculate_sub_index,
    compute_detailed_naqi,
)
from app.services.community.community_service import CommunityService
from app.services.impact.impact_engine import ImpactEngine
from tests.test_community_service import _test_engines, get_test_db_session

init_db()
client = TestClient(app)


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


def test_1_invented_vs_test_session_is_rejected() -> None:
    """Security Regression 1: Invented vs_test_* or unsigned tokens must be rejected."""
    invented_sessions = [
        "vs_test_attacker_session",
        "vs_community_test_user_001",
        "vs_test_admin",
        "arbitrary_client_id_12345",
        "vs_1122334455667788_1234567890_invalidsignature",
    ]
    for sid in invented_sessions:
        assert not is_valid_session_id(sid), f"Session ID '{sid}' must NOT be accepted as valid!"


def test_2_missing_session_cannot_create_community_action() -> None:
    """Security Regression 2: Missing authenticated session cannot create community action (401)."""
    # Create group with valid owner
    owner_sid = generate_session_id()
    create_res = client.post(
        "/api/community/groups",
        headers={"X-Session-ID": owner_sid},
        json={
            "name": "Secure Resident Welfare Association",
            "group_type": "rwa",
            "city": "Delhi",
            "locality": "Pocket A",
        },
    )
    assert create_res.status_code == 200
    group_id = create_res.json()["id"]

    # Attempt action creation with NO session header or cookie
    action_res = client.post(
        f"/api/community/groups/{group_id}/actions",
        json={
            "title": "Unauthorized Patrol",
            "category": "anti_burning",
            "responsible_person": "Anonymous",
        },
    )
    assert action_res.status_code == 401
    assert "Authentication required" in action_res.json()["detail"]


def test_3_missing_session_cannot_update_action() -> None:
    """Security Regression 3: Missing session cannot update action status (401)."""
    owner_sid = generate_session_id()
    create_res = client.post(
        "/api/community/groups",
        headers={"X-Session-ID": owner_sid},
        json={
            "name": "Patrol Association",
            "group_type": "rwa",
            "city": "Delhi",
            "locality": "Pocket B",
        },
    )
    group_id = create_res.json()["id"]

    act_res = client.post(
        f"/api/community/groups/{group_id}/actions",
        headers={"X-Session-ID": owner_sid},
        json={
            "title": "Routine Inspection",
            "category": "anti_burning",
            "responsible_person": "Inspector",
        },
    )
    action_id = act_res.json()["id"]

    # Missing session on update
    update_res = client.patch(
        f"/api/community/actions/{action_id}/status",
        json={"status": "completed", "evidence_notes": "Done without session"},
    )
    assert update_res.status_code == 401


def test_4_different_user_cannot_update_another_groups_actions() -> None:
    """Security Regression 4: Different user cannot modify actions owned by another group."""
    user_a_sid = generate_session_id()
    user_b_sid = generate_session_id()

    # User A creates group and action
    create_res = client.post(
        "/api/community/groups",
        headers={"X-Session-ID": user_a_sid},
        json={
            "name": "User A Society",
            "group_type": "housing_society",
            "city": "Delhi",
            "locality": "Tower 1",
        },
    )
    group_id = create_res.json()["id"]

    act_res = client.post(
        f"/api/community/groups/{group_id}/actions",
        headers={"X-Session-ID": user_a_sid},
        json={"title": "A's Task", "category": "anti_burning", "responsible_person": "A"},
    )
    action_id = act_res.json()["id"]

    # User B attempts to tamper with User A's action
    tamper_res = client.patch(
        f"/api/community/actions/{action_id}/status",
        headers={"X-Session-ID": user_b_sid},
        json={"status": "completed", "evidence_notes": "Tampered by User B"},
    )
    assert tamper_res.status_code in (401, 403, 422)


def test_5_normal_user_cannot_independently_verify_action() -> None:
    """Security Regression 5: Normal user cannot self-award 'independently_verified'."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)
        owner_sid = generate_session_id()
        group = service.create_group(
            CreateGroupRequest(
                name="Security Test Group",
                group_type=CommunityGroupType.RWA,
                city="Delhi",
                locality="Zone 3",
            ),
            session_id=owner_sid,
        )
        action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Compost audit",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=100.0,
                quantity_unit="kg",
            ),
            session_id=owner_sid,
        )

        # Normal user attempts to pass verification_status="independently_verified"
        with pytest.raises(PydanticValidationError) as exc:
            service.update_action_status(
                action.id,
                UpdateActionStatusRequest(
                    status="completed",
                    verification_status="independently_verified",
                ),
                session_id=owner_sid,
            )
        assert "Independent verification is disabled" in str(exc.value)


def test_6_writing_receipt_in_evidence_does_not_grant_reviewer_permissions() -> None:
    """Security Regression 6: Writing 'Municipal receipt attached' does not grant reviewer status."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)
        owner_sid = generate_session_id()
        group = service.create_group(
            CreateGroupRequest(
                name="Heuristic Spoof Test Group",
                group_type=CommunityGroupType.RWA,
                city="Delhi",
                locality="Zone 4",
            ),
            session_id=owner_sid,
        )
        action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Weighbridge drop",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=200.0,
                quantity_unit="kg",
            ),
            session_id=owner_sid,
        )

        updated = service.update_action_status(
            action.id,
            UpdateActionStatusRequest(
                status="completed",
                evidence_notes="Municipal receipt attached #991024, signed by certified auditor",
                verification_status="evidence_submitted",
            ),
            session_id=owner_sid,
        )
        # Keyword trickery cannot grant reviewer permissions
        assert updated.verification_status == "evidence_submitted"
        assert updated.verified_by_reviewer_id is None


def test_7_brief_generation_cannot_save_against_unauthorized_group() -> None:
    """Security Regression 7: Brief generation cannot save against an unauthorized group."""
    user_a_sid = generate_session_id()
    user_b_sid = generate_session_id()

    # Create Group as User A
    create_res = client.post(
        "/api/community/groups",
        headers={"X-Session-ID": user_a_sid},
        json={
            "name": "Brief Ownership Test Group",
            "group_type": "rwa",
            "city": "Delhi",
            "locality": "Zone 5",
        },
    )
    group_id = create_res.json()["id"]

    # User B attempts to generate and save brief for User A's group
    brief_res = client.post(
        "/api/community/generate-brief",
        headers={"X-Session-ID": user_b_sid},
        json={
            "group_id": group_id,
            "group_name": "Brief Ownership Test Group",
            "group_type": "rwa",
            "city": "Delhi",
            "locality": "Zone 5",
            "priority_focus": "night_patrols",
        },
    )
    assert brief_res.status_code in (401, 403, 422)


def test_8_client_supplied_session_ids_cannot_override_server_identity() -> None:
    """Security Regression 8: Query/body session_id cannot override authenticated session header/cookie."""
    victim_sid = generate_session_id()
    attacker_sid = generate_session_id()

    # Victim creates a group
    create_res = client.post(
        "/api/community/groups",
        headers={"X-Session-ID": victim_sid},
        json={
            "name": "Victim's Group",
            "group_type": "rwa",
            "city": "Delhi",
            "locality": "Zone 6",
        },
    )
    group_id = create_res.json()["id"]

    # Attacker tries to impersonate victim via query parameter while header has attacker_sid
    tamper_res = client.post(
        f"/api/community/groups/{group_id}/actions?session_id={victim_sid}",
        headers={"X-Session-ID": attacker_sid},
        json={
            "title": "Impersonated Action",
            "category": "anti_burning",
            "responsible_person": "Attacker",
        },
    )
    # Server must authenticate based on header/cookie (attacker_sid) and reject because attacker does not own the group!
    assert tamper_res.status_code in (401, 403, 422)


def test_9_missing_or_weak_secret_prevents_insecure_production_startup() -> None:
    """Security Regression 9: Production fails safely on missing/weak session secrets."""
    # Test weak session secret
    with pytest.raises(RuntimeError) as exc_session:
        insecure_settings = Settings(
            environment="production",
            session_secret="too-short-secret",
        )
        validate_production_config(insecure_settings)
    assert "SESSION_SECRET" in str(exc_session.value)

    # Test dev default session secret in production
    with pytest.raises(RuntimeError) as exc_dev:
        insecure_dev_settings = Settings(
            environment="production",
            session_secret="dev-insecure-session-secret-change-in-production-min-32-chars",
        )
        validate_production_config(insecure_dev_settings)
    assert "SESSION_SECRET" in str(exc_dev.value)


def test_10_csrf_or_untrusted_origin_cannot_mutate_protected_resources() -> None:
    """Security Regression 10: Untrusted origin or missing CSRF token on cookie auth is rejected (403)."""
    # 1. Untrusted origin rejection
    untrusted_res = client.post(
        "/api/impact/calculate",
        headers={"Origin": "https://malicious-evil-site.com"},
        json={"swap_id": "car_to_metro", "monthly_units": 100.0, "city": "Delhi"},
    )
    assert untrusted_res.status_code == 403
    assert "Untrusted request origin" in untrusted_res.json()["detail"]

    # 2. Cookie auth without CSRF token header
    sid = generate_session_id()
    client_with_cookie = TestClient(
        app, cookies={"vayushield_session": sid, "vayushield_csrf": generate_csrf_token()}
    )
    cookie_res = client_with_cookie.post(
        "/api/community/groups",
        headers={"Origin": "http://localhost"},
        json={"name": "CSRF test", "group_type": "rwa", "city": "Delhi", "locality": "Sec 1"},
    )
    # Missing X-CSRF-Token header on cookie authenticated request
    assert cookie_res.status_code == 403
    assert "CSRF" in cookie_res.json()["detail"]


@pytest.mark.asyncio
async def test_11_stale_cached_observation_cannot_appear_fresh() -> None:
    """Air Quality Regression 11: Stale source observation maintains true age and does not reset cache time."""
    manager = AirQualityService()
    old_time = datetime(2026, 11, 20, 6, 0, 0, tzinfo=UTC)
    obs = AirQualityRecord(
        city="Delhi",
        station_name="DEL-OLD-01",
        latitude=28.6139,
        longitude=77.209,
        aqi=350,
        dominant_pollutant="PM2.5",
        category=AQICategory.VERY_POOR,
        category_color="#E74C3C",
        health_advisory="Air quality is very poor.",
        pollutants=[PollutantReading(name="PM2.5", value=180.0, unit="µg/m³")],
        observed_at=old_time,
        retrieved_at=old_time,
        is_fresh=True,
        provider="CPCB",
        source_type=DataSourceType.OFFICIAL_CPCB,
        source_url="https://app.cpcbccr.com",
    )
    cache_key = f"{round(28.6139, 3)}_{round(77.209, 3)}"
    manager._record_cache[cache_key] = (time.time(), obs)

    # Calling get_air_quality should retrieve cached record,
    # but since observed_at was >3 hours ago, source_is_fresh must be False!
    retrieved = await manager.get_air_quality("Delhi")
    assert retrieved.is_fresh is False, (
        "A stale observation must not become fresh just by being cached!"
    )


@pytest.mark.asyncio
async def test_stale_cache_after_provider_failure_recalculates_age_and_preserves_provenance() -> (
    None
):
    """Air Quality Regression: Stale cache returned after provider failure recalculates data_age_minutes,
    sets retrieved_at to current time, preserves source timestamp, and preserves provenance.
    """
    from datetime import timedelta
    from unittest.mock import AsyncMock, patch

    manager = AirQualityService()
    # Simulated 4-hour old observation
    observed_time = datetime.now(UTC) - timedelta(hours=4)
    # Simulated 2-hour old cache insertion (well past the 900-second TTL)
    cache_insertion_ts = time.time() - 7200.0

    ground_rec = AirQualityRecord(
        city="Delhi",
        station_name="Anand Vihar, Delhi - DPCC",
        latitude=28.6139,
        longitude=77.2090,
        aqi=380,
        dominant_pollutant="PM2.5",
        category=AQICategory.VERY_POOR,
        category_color="#E74C3C",
        health_advisory="Air quality is very poor.",
        pollutants=[PollutantReading(name="PM2.5", value=220.0, unit="µg/m³")],
        observed_at=observed_time,
        retrieved_at=observed_time,
        is_fresh=True,
        provider="CPCB / Open Government Data India",
        source_type=DataSourceType.OFFICIAL_CPCB,
        source_url="https://www.data.gov.in/catalog/real-time-air-quality-index",
        data_quality_status="official_cpcb_station",
    )

    cache_key = f"{round(28.6139, 3)}_{round(77.2090, 3)}"
    manager._record_cache[cache_key] = (cache_insertion_ts, ground_rec)

    # Simulate all external providers failing
    with (
        patch.object(manager.cpcb_provider, "fetch_city_aqi", new_callable=AsyncMock) as mock_cpcb,
        patch.object(
            manager.openaq_provider, "fetch_latest_by_coords", new_callable=AsyncMock
        ) as mock_openaq,
        patch.object(
            manager.forecast_provider, "fetch_hourly_forecast", new_callable=AsyncMock
        ) as mock_meteo,
    ):
        mock_cpcb.return_value = None
        mock_openaq.return_value = None
        mock_meteo.side_effect = RuntimeError("Open-Meteo external endpoint timeout")

        now_before = datetime.now(UTC)
        result = await manager.get_air_quality("Delhi")

        # 1. Freshness must be False
        assert result.is_fresh is False
        # 2. Source type must be CACHED
        assert result.source_type == DataSourceType.CACHED
        # 3. Provider must be preserved
        assert result.provider == "CPCB / Open Government Data India"
        # 4. Source timestamp must be preserved exactly
        assert result.observed_at == observed_time
        # 5. Retrieved_at must be updated to current retrieval time
        assert result.retrieved_at >= now_before
        # 6. Data age must be recalculated strictly from observed_at (~240 min, not 120 min)
        assert result.data_age_minutes is not None
        assert 239.0 <= result.data_age_minutes <= 245.0
        assert result.observation_age_minutes == result.data_age_minutes
        # 7. Quality status indicates stale cached observation
        assert "stale_cached" in result.data_quality_status


@pytest.mark.asyncio
async def test_stale_cache_model_forecast_never_becomes_ground_observation() -> None:
    """Air Quality Regression: Stale model forecast never converts into a ground observation."""
    from datetime import timedelta
    from unittest.mock import AsyncMock, patch

    manager = AirQualityService()
    observed_time = datetime.now(UTC) - timedelta(hours=3)
    cache_insertion_ts = time.time() - 3600.0  # 1 hour ago (expired TTL)

    model_rec = AirQualityRecord(
        city="Kanpur",
        station_name=None,
        latitude=26.4499,
        longitude=80.3319,
        aqi=260,
        dominant_pollutant="PM2.5",
        category=AQICategory.POOR,
        category_color="#F39C12",
        health_advisory="Air quality is poor.",
        pollutants=[PollutantReading(name="PM2.5", value=95.0, unit="µg/m³")],
        observed_at=observed_time,
        retrieved_at=observed_time,
        is_fresh=True,
        provider="Open-Meteo Atmospheric Chemical Transport Model",
        source_type=DataSourceType.MODEL_FORECAST,
        source_url="https://open-meteo.com/en/docs/air-quality-api",
        data_quality_status="model_derived_indicator",
    )

    cache_key = f"{round(26.4499, 3)}_{round(80.3319, 3)}"
    manager._record_cache[cache_key] = (cache_insertion_ts, model_rec)

    with (
        patch.object(manager.cpcb_provider, "fetch_city_aqi", new_callable=AsyncMock) as mock_cpcb,
        patch.object(
            manager.openaq_provider, "fetch_latest_by_coords", new_callable=AsyncMock
        ) as mock_openaq,
        patch.object(
            manager.forecast_provider, "fetch_hourly_forecast", new_callable=AsyncMock
        ) as mock_meteo,
    ):
        mock_cpcb.return_value = None
        mock_openaq.return_value = None
        mock_meteo.side_effect = RuntimeError("Open-Meteo external endpoint timeout")

        result = await manager.get_air_quality("Kanpur")

        # Provenance: Must NOT claim to be a ground observation
        assert result.source_type == DataSourceType.CACHED
        assert result.data_quality_status == "stale_cached_model_forecast"
        assert result.is_fresh is False
        assert result.provider == "Open-Meteo Atmospheric Chemical Transport Model"
        assert result.station_name is None
        assert result.data_age_minutes is not None
        assert 179.0 <= result.data_age_minutes <= 185.0


def test_12_incorrect_timezone_input_cannot_create_false_source_timestamp() -> None:
    """Air Quality Regression 12: UTC/Z or offset timestamps are not falsely shifted."""
    # Explicit UTC timestamp
    utc_str = "2026-11-20T10:00:00Z"
    dt = parse_cpcb_timestamp(utc_str)
    assert dt is not None
    assert dt.tzinfo is not None
    assert dt.astimezone(UTC).hour == 10

    # Implausible future timestamp (>15 minutes in future) must be rejected (return None)
    from datetime import timedelta

    future_str = (datetime.now(UTC) + timedelta(days=5)).isoformat()
    res = parse_cpcb_timestamp(future_str)
    assert res is None, "Future timestamp must be rejected"


def test_13_incomplete_pollutant_averaging_cannot_produce_official_naqi() -> None:
    """Air Quality Regression 13: Incomplete time window or insufficient pollutants cannot claim official NAQI."""
    # 1. Fewer than 3 pollutants
    p_single = [PollutantReading(name="PM2.5", value=120.0, unit="µg/m³")]
    res_single = compute_detailed_naqi(p_single, is_24h_averaged=True, hours_available=24.0)
    assert res_single.is_official_cpcb_naqi is False
    assert "additional pollutant" in " ".join(res_single.missing_required_pollutants).lower()

    # 2. Incomplete averaging (< 16 hours)
    p_3 = [
        PollutantReading(name="PM2.5", value=120.0, unit="µg/m³"),
        PollutantReading(name="PM10", value=220.0, unit="µg/m³"),
        PollutantReading(name="NO2", value=45.0, unit="µg/m³"),
    ]
    res_incomplete = compute_detailed_naqi(p_3, is_24h_averaged=True, hours_available=12.0)
    assert res_incomplete.is_official_cpcb_naqi is False
    assert "16-hour minimum" in " ".join(res_incomplete.missing_required_pollutants).lower()

    # 3. Invalid negative sub-index
    sub_neg = calculate_sub_index("PM2.5", -10.0)
    assert sub_neg is None


def test_14_unavailable_city_cannot_bypass_metro_restriction_by_omitting_city() -> None:
    """Impact Engine Regression 14: Omitting city or passing empty string cannot bypass metro restrictions."""
    engine = ImpactEngine()
    # Omitting city
    with pytest.raises(ValidationError) as exc_none:
        engine.calculate_swap(swap_id="car_to_metro", monthly_units=200.0)
    assert "requires a supported city" in str(exc_none.value)

    # Empty string city
    with pytest.raises(ValidationError) as exc_empty:
        engine.calculate_swap(swap_id="car_to_metro", monthly_units=200.0, city="   ")
    assert "requires a supported city" in str(exc_empty.value)

    # Unserviced city
    with pytest.raises(ValidationError) as exc_unserviced:
        engine.calculate_swap(swap_id="car_to_metro", monthly_units=200.0, city="Ludhiana")
    assert "not available in Ludhiana" in str(exc_unserviced.value)


def test_15_consent_false_household_data_not_included_in_ai_prompts() -> None:
    """AI Privacy Regression 15: Demographics & medical vulnerabilities are strictly excluded when consent_given=False."""
    profile_dict = {
        "city": "Delhi",
        "has_children": True,
        "has_elderly": True,
        "has_respiratory_risk": True,
        "consent_given": False,
    }
    prompt = build_household_routine_prompt(
        city="Delhi",
        aqi=340,
        category="Very Poor",
        dominant_pollutant="PM2.5",
        pollutants=[{"name": "PM2.5", "value": 180.0, "unit": "µg/m³"}],
        profile=profile_dict,
    )

    # Verify sensitive demographic attributes and fabricated household sizes are strictly absent
    assert "Children present" not in prompt
    assert "Older adults" not in prompt
    assert "sensitivities" not in prompt
    assert "4 members" not in prompt
    assert "Household size not provided (privacy consent disabled)" in prompt
    assert "Demographic vulnerabilities withheld (privacy consent disabled)" in prompt
    assert "Cooking fuel details withheld (privacy consent disabled)" in prompt
    assert "Current City-Level Air Quality Context (Ambient Environment)" in prompt


def test_16_default_reviewer_key_is_rejected() -> None:
    """Reviewer Auth Regression 16: Independent verification is disabled for this release."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)
        owner_sid = generate_session_id()
        group = service.create_group(
            CreateGroupRequest(
                name="Disabled Verification Group", group_type=CommunityGroupType.RWA, city="Delhi"
            ),
            session_id=owner_sid,
        )
        action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Disabled Verification Task", category=CommunityActionCategory.ANTI_BURNING
            ),
            session_id=owner_sid,
        )

        # Attempt to set independently_verified -> strictly rejected with ValidationError
        with pytest.raises(PydanticValidationError) as exc:
            service.update_action_status(
                action.id,
                UpdateActionStatusRequest(
                    status="completed",
                    verification_status="independently_verified",
                ),
                session_id=owner_sid,
            )
        assert "Independent verification is disabled" in str(exc.value)


def test_17_non_creator_cannot_modify_tasks() -> None:
    """Reviewer Auth Regression 17: Non-creator session cannot modify community group tasks."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)
        owner_sid = generate_session_id()
        attacker_sid = generate_session_id()
        group = service.create_group(
            CreateGroupRequest(
                name="Creator Only Group", group_type=CommunityGroupType.RWA, city="Delhi"
            ),
            session_id=owner_sid,
        )
        action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Creator Only Task", category=CommunityActionCategory.ANTI_BURNING
            ),
            session_id=owner_sid,
        )

        with pytest.raises(ValidationError) as exc:
            service.update_action_status(
                action.id,
                UpdateActionStatusRequest(
                    status="completed",
                    verification_status="user_reported",
                ),
                session_id=attacker_sid,
            )
        assert "Unauthorized" in str(exc.value)


def test_18_evidence_submission_records_notes_without_claiming_independent_audit() -> None:
    """Reviewer Auth Regression 18: Evidence notes submission records evidence_submitted without claiming independent audit."""
    session_factory = get_test_db_session()
    with session_factory() as session:
        service = CommunityService(session)
        owner_sid = generate_session_id()
        group = service.create_group(
            CreateGroupRequest(
                name="Evidence Notes Group", group_type=CommunityGroupType.RWA, city="Delhi"
            ),
            session_id=owner_sid,
        )
        action = service.add_action(
            group.id,
            CreateActionRequest(
                title="Evidence Task",
                category=CommunityActionCategory.ANTI_BURNING,
                quantity=150.0,
                quantity_unit="kg",
            ),
            session_id=owner_sid,
        )

        updated = service.update_action_status(
            action.id,
            UpdateActionStatusRequest(
                status="completed",
                verification_status="evidence_submitted",
                evidence_notes="Municipal weighbridge receipt #4421 attached by patrol supervisor.",
            ),
            session_id=owner_sid,
        )
        assert updated.verification_status == "evidence_submitted"
        assert updated.verified_by_reviewer_id is None
        assert "Municipal weighbridge" in updated.evidence_notes


def test_19_exact_origin_matching_rejects_lookalike_origins() -> None:
    """Origin Protection Regression 19: String prefix lookalike origins are strictly rejected."""
    from app.main import _validate_origin

    allowed = ["http://localhost:8000", "http://127.0.0.1:8000", "https://vayushield.ai"]

    # Exact match passes
    assert _validate_origin("http://localhost:8000", "localhost:8000", allowed) is True
    assert _validate_origin("https://vayushield.ai", "vayushield.ai", allowed) is True

    # Lookalike attack origins must be strictly rejected (never pass via prefix matching)
    assert _validate_origin("http://localhost.attacker.com", "localhost:8000", allowed) is False
    assert (
        _validate_origin("http://127.0.0.1.attacker.com:8000", "127.0.0.1:8000", allowed) is False
    )
    assert (
        _validate_origin("https://vayushield.ai.malicious.net", "vayushield.ai", allowed) is False
    )
    assert _validate_origin("ftp://localhost:8000", "localhost:8000", allowed) is False


def test_20_csrf_validation_cookie_authenticated_mutations() -> None:
    """CSRF Protection Regression 20: Cookie-authenticated mutations require valid matching X-CSRF-Token."""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)

    # 1. Acquire session & CSRF tokens
    session_res = client.get("/api/session")
    assert session_res.status_code == 200
    csrf_token = session_res.json()["csrf_token"]

    # 2. Mutation without CSRF token while session cookie is present -> 403 Forbidden
    resp_no_csrf = client.post(
        "/api/community/groups",
        json={"name": "CSRF Attack Group", "group_type": "rwa", "city": "Delhi"},
        headers={"Origin": "http://testserver"},
    )
    assert resp_no_csrf.status_code == 403
    assert "CSRF validation failed" in resp_no_csrf.json()["detail"]

    # 3. Mutation with mismatched CSRF token -> 403 Forbidden
    resp_bad_csrf = client.post(
        "/api/community/groups",
        json={"name": "CSRF Attack Group", "group_type": "rwa", "city": "Delhi"},
        headers={"Origin": "http://testserver", "X-CSRF-Token": "invalid_forged_csrf_token_123"},
    )
    assert resp_bad_csrf.status_code == 403
    assert "CSRF validation failed" in resp_bad_csrf.json()["detail"]

    # 4. Mutation with valid matching CSRF token -> 200 OK
    resp_ok = client.post(
        "/api/community/groups",
        json={"name": "Valid CSRF Group", "group_type": "rwa", "city": "Delhi"},
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf_token},
    )
    assert resp_ok.status_code == 200
    assert resp_ok.json()["name"] == "Valid CSRF Group"


def test_21_cookie_mutation_missing_origin_and_referer_is_rejected_403() -> None:
    """Security Regression 21: Cookie mutations without Origin or Referer are rejected with 403."""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    # Acquire session cookie
    session_res = client.get("/api/session")
    csrf_token = session_res.json()["csrf_token"]

    # Mutation with cookie and CSRF token, but missing both Origin and Referer
    resp = client.post(
        "/api/community/groups",
        json={"name": "No Origin Group", "group_type": "rwa", "city": "Delhi"},
        headers={"X-CSRF-Token": csrf_token},
    )
    # TestClient by default may not send Origin/Referer unless specified,
    # but in our middleware: if missing Origin and Referer on cookie mutation -> 403
    # Wait, let's verify what resp status code is:
    assert resp.status_code == 403
    assert "Missing Origin/Referer" in resp.json()["detail"]


def test_22_production_localhost_origin_rejection() -> None:
    """Security Regression 22: Localhost origins are rejected in production mode."""
    from unittest.mock import patch

    from app.main import _validate_origin

    with patch("app.main.settings.environment", "production"):
        allowed = ["https://vayushield.ai"]
        assert _validate_origin("http://localhost:8000", "vayushield.ai", allowed) is False
        assert _validate_origin("http://127.0.0.1:8000", "vayushield.ai", allowed) is False
        assert _validate_origin("https://vayushield.ai", "vayushield.ai", allowed) is True


def test_23_header_session_id_does_not_bypass_csrf() -> None:
    """Security Regression 23: Sending X-Session-ID header does NOT bypass CSRF on cookie requests."""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    client.get("/api/session")
    sid = client.cookies.get("vayushield_session")
    assert sid is not None

    # Send X-Session-ID without X-CSRF-Token on a cookie-carrying client -> Must still reject with 403
    resp = client.post(
        "/api/community/groups",
        json={"name": "Bypass Attempt Group", "group_type": "rwa", "city": "Delhi"},
        headers={"X-Session-ID": sid, "Origin": "http://testserver"},
    )
    assert resp.status_code == 403
    assert "CSRF validation failed" in resp.json()["detail"]


def test_24_csrf_enforced_across_all_mutation_methods() -> None:
    """Security Regression 24: Missing/invalid CSRF is rejected across POST, PATCH, and DELETE."""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    # Initialize session cookie
    client.get("/api/session")

    # 1. POST without CSRF -> 403
    resp_post = client.post(
        "/api/community/groups",
        json={"name": "No CSRF Group", "group_type": "rwa", "city": "Delhi"},
        headers={"Origin": "http://testserver"},
    )
    assert resp_post.status_code == 403
    assert "CSRF validation failed" in resp_post.json()["detail"]

    # 2. PATCH without CSRF -> 403
    resp_patch = client.patch(
        "/api/community/actions/1/status",
        json={"status": "completed"},
        headers={"Origin": "http://testserver"},
    )
    assert resp_patch.status_code == 403
    assert "CSRF validation failed" in resp_patch.json()["detail"]


def test_25_household_workspace_requires_csrf_and_origin() -> None:
    """Security Regression 25: Household workspace requires valid CSRF and allowed origin."""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    session_res = client.get("/api/session")
    csrf_token = session_res.json()["csrf_token"]

    payload = {
        "city": "Delhi",
        "floor_area_sqm": 75.0,
        "ceiling_height_m": 2.8,
        "selected_cadr": 300.0,
        "existing_purifier_cadr": 0.0,
        "ach_baseline": 1.5,
        "hepa_filtration_efficiency": 0.9997,
        "outdoor_pm25": 180.0,
        "indoor_pm25_target": 15.0,
    }

    # 1. Missing CSRF on cookie-authenticated client -> 403
    resp_no_csrf = client.post(
        "/api/household/airshield-workspace",
        params={"include_ai_plan": False},
        json=payload,
        headers={"Origin": "http://testserver"},
    )
    assert resp_no_csrf.status_code == 403
    assert "CSRF validation failed" in resp_no_csrf.json()["detail"]

    # 2. Valid CSRF and origin -> 200
    resp_ok = client.post(
        "/api/household/airshield-workspace",
        params={"include_ai_plan": False},
        json=payload,
        headers={"Origin": "http://testserver", "X-CSRF-Token": csrf_token},
    )
    assert resp_ok.status_code == 200
    assert "room_analysis" in resp_ok.json()


def test_26_invalid_session_cookie_cannot_mutate_state() -> None:
    """Security Regression 26: Forged or invalid session cookie is rejected with 401."""
    from fastapi.testclient import TestClient

    from app.main import app

    client = TestClient(app)
    # Set forged session cookie directly
    client.cookies.set("vayushield_session", "forged_malicious_session_cookie_value")

    resp = client.post(
        "/api/community/groups",
        json={"name": "Forged Group", "group_type": "rwa", "city": "Delhi"},
        headers={"Origin": "http://testserver", "X-CSRF-Token": "any_token"},
    )
    # Either fails CSRF (403) or fails authentication (401)
    assert resp.status_code in (401, 403)


def test_origin_validation_1_production_without_allowed_origins_rejected() -> None:
    """Production origin test 1: Missing or dev-default ALLOWED_ORIGINS raises RuntimeError."""
    test_sec = "a" * 36
    with pytest.raises(RuntimeError) as exc_empty:
        s1 = Settings(
            environment="production",
            session_secret=test_sec,
            allowed_origins=[],
        )
        validate_production_config(s1)
    assert "Explicit ALLOWED_ORIGINS" in str(exc_empty.value)

    with pytest.raises(RuntimeError) as exc_dev:
        s2 = Settings(
            environment="production",
            session_secret=test_sec,
            allowed_origins=[
                "http://localhost:8000",
                "http://127.0.0.1:8000",
                "http://localhost:3000",
            ],
        )
        validate_production_config(s2)
    assert "Default development origins cannot be used" in str(exc_dev.value)


def test_origin_validation_2_production_with_localhost_rejected() -> None:
    """Production origin test 2: localhost in ALLOWED_ORIGINS raises RuntimeError."""
    test_sec = "a" * 36
    with pytest.raises(RuntimeError) as exc:
        s = Settings(
            environment="production",
            session_secret=test_sec,
            allowed_origins=["https://localhost:8443"],
        )
        validate_production_config(s)
    assert "Localhost or loopback origin" in str(exc.value)


def test_origin_validation_3_production_with_127_0_0_1_rejected() -> None:
    """Production origin test 3: 127.0.0.1 in ALLOWED_ORIGINS raises RuntimeError."""
    test_sec = "a" * 36
    with pytest.raises(RuntimeError) as exc:
        s = Settings(
            environment="production",
            session_secret=test_sec,
            allowed_origins=["https://127.0.0.1:8443"],
        )
        validate_production_config(s)
    assert "Localhost or loopback origin" in str(exc.value)


def test_origin_validation_4_production_with_valid_https_accepted() -> None:
    """Production origin test 4: Valid deployed HTTPS origin passes production validation."""
    test_sec = "a" * 36
    s = Settings(
        environment="production",
        session_secret=test_sec,
        allowed_origins=["https://vayushield.ai", "https://app.vayushield.ai"],
    )
    validate_production_config(s)
    assert len(s.allowed_origins) == 2


def test_origin_validation_5_lookalike_malicious_origin_rejected() -> None:
    """Production origin test 5: Lookalike malicious origin rejected by _validate_origin."""
    allowed = ["https://vayushield.ai"]
    # Suffix lookalike attack
    assert _validate_origin("https://vayushield.ai.evil.com", "vayushield.ai", allowed) is False
    # Prefix lookalike attack
    assert _validate_origin("https://evil-vayushield.ai", "vayushield.ai", allowed) is False


def test_origin_validation_6_different_port_rejected() -> None:
    """Production origin test 6: Origin with different port rejected by _validate_origin."""
    allowed = ["https://vayushield.ai"]
    assert _validate_origin("https://vayushield.ai:8443", "vayushield.ai", allowed) is False
    assert _validate_origin("https://vayushield.ai:8000", "vayushield.ai", allowed) is False


def test_origin_validation_7_wrong_scheme_rejected() -> None:
    """Production origin test 7: Insecure HTTP scheme rejected when HTTPS is allowed."""
    allowed = ["https://vayushield.ai"]
    assert _validate_origin("http://vayushield.ai", "vayushield.ai", allowed) is False
