"""Integration Tests for FastAPI Endpoints."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient

from app.core.security import generate_session_id
from app.db.database import init_db
from app.main import app

# Ensure database tables exist for test client
init_db()
client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_test_client_cookies() -> Generator[None, None, None]:
    """Ensure test client cookies do not leak ambient credentials across integration tests."""
    client.cookies.clear()
    yield
    client.cookies.clear()


def test_health_endpoint() -> None:
    """Verify /health returns operational status and configured AI models."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["app"] == "VayuShield AI"
    assert "primary_model" in data["ai_service"]


def test_session_endpoint() -> None:
    """Verify /api/session generates a cryptographically secure session cookie and CSRF token."""
    response = client.get("/api/session")
    assert response.status_code == 200
    data = response.json()
    assert "csrf_token" in data
    assert data.get("session_active") == "true"
    # HttpOnly session bearer token is protected in cookie, not exposed in JSON
    assert "session_id" not in data
    assert "vayushield_session" in response.cookies
    assert response.cookies["vayushield_session"].startswith("vs_")
    assert len(response.cookies["vayushield_session"]) >= 20


def test_cities_endpoint() -> None:
    """Verify city search endpoint returns registered Indian cities."""
    response = client.get("/api/air-quality/cities?q=delhi")
    assert response.status_code == 200
    cities = response.json()
    assert len(cities) >= 1
    assert any("Delhi" in c["city"] for c in cities)


def test_unsupported_city_returns_honest_404() -> None:
    """Regression Test: Requesting an unregistered city without GPS must NOT silently substitute Delhi."""
    response = client.get("/api/air-quality/current?city=UnregisteredCityXYZ")
    assert response.status_code == 404
    err = response.json()
    assert "not in the registered monitoring database" in err["detail"].lower()


def test_impact_swaps_and_calculate_endpoints() -> None:
    """Verify Impact Lab calculation API."""
    # List swaps
    swaps_res = client.get("/api/impact/swaps")
    assert swaps_res.status_code == 200
    swaps = swaps_res.json()
    assert len(swaps) >= 8

    # Calculate
    calc_res = client.post(
        "/api/impact/calculate",
        json={"swap_id": "car_to_metro", "monthly_units": 400.0, "city": "Delhi"},
    )
    assert calc_res.status_code == 200
    calc_data = calc_res.json()
    assert calc_data["co2e_avoided_kg_month"] == 54.8
    assert calc_data["pm25_avoided_g_month"] == 11.6
    assert calc_data["inr_saved_month"] == 1484.0


def test_backend_impact_recalculation_tamper_proofing() -> None:
    """Regression Test: Backend must recompute impact metrics and not trust client values."""
    session_id = generate_session_id()
    headers = {"X-Session-ID": session_id}

    # Client tries to send bogus savings numbers: 99999 kg CO2e, 99999 g PM2.5, 99999 INR
    save_res = client.post(
        f"/api/impact/save?session_id={session_id}",
        headers=headers,
        json={
            "swap_id": "car_to_metro",
            "activity_quantity": 400.0,
            "city": "Delhi",
            "co2e_avoided_kg_month": 99999.0,
            "pm25_avoided_g_month": 99999.0,
            "inr_saved_month": 99999.0,
            "notes": "Tampered client input",
        },
    )
    assert save_res.status_code == 200

    # Retrieve saved record and verify it contains authoritative backend calculations
    saved_res = client.get(f"/api/impact/saved?session_id={session_id}", headers=headers)
    assert saved_res.status_code == 200
    records = saved_res.json()
    assert len(records) >= 1
    rec = records[0]
    # Verified calculation for 400 km car_to_metro is 54.8 kg CO2e, NOT 99999.0
    assert rec["co2e_avoided_kg_month"] == 54.8
    assert rec["pm25_avoided_g_month"] == 11.6
    assert rec["inr_saved_month"] == 1484.0


def test_household_cadr_endpoint() -> None:
    """Verify CADR calculation endpoint."""
    res = client.post(
        "/api/household/cadr-analysis",
        json={
            "room_length_m": 4.0,
            "room_width_m": 3.5,
            "room_height_m": 3.0,
            "existing_purifier_cadr": 250.0,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["room_volume_m3"] == 42.0
    assert data["adequacy_status"] == "Adequate"


def test_community_endpoints() -> None:
    """Verify community group creation, action addition, and ledger retrieval."""
    session_id = generate_session_id()
    headers = {"X-Session-ID": session_id}

    # Create Group
    create_res = client.post(
        "/api/community/groups",
        headers=headers,
        json={
            "name": "Integration Test RWA",
            "group_type": "rwa",
            "city": "Delhi",
            "locality": "Sector 9",
            "description": "Integration test community",
        },
    )
    assert create_res.status_code == 200
    group = create_res.json()
    group_id = group["id"]

    # Add Action
    act_res = client.post(
        f"/api/community/groups/{group_id}/actions",
        headers=headers,
        json={
            "title": "Evening Smog Check",
            "category": "anti_burning",
            "responsible_person": "Patrol Officer",
            "due_date": "Daily",
            "quantity": 50.0,
            "quantity_unit": "kg",
        },
    )
    assert act_res.status_code == 200

    # Ledger
    ledger_res = client.get(f"/api/community/groups/{group_id}/ledger")
    assert ledger_res.status_code == 200
    ledger = ledger_res.json()
    assert ledger["total_actions"] == 1
    assert "user_reported_leaf_waste_kg" in ledger


def test_household_profile_consent_enforcement() -> None:
    """Verify that when consent_given=False, sensitive demographics are not persisted in database."""
    session_id = generate_session_id()
    headers = {"X-Session-ID": session_id}

    # Submit profile with consent_given=False but sensitive demographics filled
    payload = {
        "city": "Delhi",
        "household_size": 6,
        "daily_commute_km": 35.0,
        "primary_commute_mode": "solo_petrol_car",
        "cooking_fuel": "lpg",
        "heating_fuel": "none",
        "room_length_m": 4.5,
        "room_width_m": 3.5,
        "room_height_m": 3.0,
        "existing_purifier_cadr": 200.0,
        "has_children": True,
        "has_elderly": True,
        "has_respiratory_risk": True,
        "consent_given": False,  # User declines consent!
    }

    res = client.post(
        f"/api/household/profile?session_id={session_id}", headers=headers, json=payload
    )
    assert res.status_code == 200

    # Retrieve profile: sensitive demographic fields must NOT have been persisted
    get_res = client.get(f"/api/household/profile?session_id={session_id}", headers=headers)
    assert get_res.status_code == 200
    saved = get_res.json()
    assert saved["consent_given"] is False
    assert saved["has_children"] is False
    assert saved["has_elderly"] is False
    assert saved["has_respiratory_risk"] is False
    assert saved["household_size"] == 1  # Stripped to default
    assert saved["daily_commute_km"] == 0.0  # Stripped


def test_household_workspace_consent_privacy_notice() -> None:
    """Verify airshield-workspace includes explicit privacy disclosure based on consent."""
    # With consent=False
    res_no_consent = client.post(
        "/api/household/airshield-workspace?include_ai_plan=false",
        json={"city": "Delhi", "consent_given": False},
    )
    assert res_no_consent.status_code == 200
    data_no_consent = res_no_consent.json()
    assert "Privacy Notice: Consent not granted" in data_no_consent["privacy_disclosure"]

    # With consent=True
    res_consent = client.post(
        "/api/household/airshield-workspace?include_ai_plan=false",
        json={"city": "Delhi", "consent_given": True},
    )
    assert res_consent.status_code == 200
    data_consent = res_consent.json()
    assert "Consent granted" in data_consent["privacy_disclosure"]
