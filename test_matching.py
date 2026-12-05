# ==============================================================================
# Standalone Pytest Unit Tests for matching.py (test_matching.py)
# What this code achieves: This file runs automated pytest checks against the
# functions in matching.py using sample auditor data—verifying APSCA filtering,
# open-text language matching, distance sorting, standard sorting, Pro Tier
# priority placement, 8%/12% split-commission math, per-audit liability
# insurance calculations, and input validation errors.
# ==============================================================================

import pandas as pd
import pytest

from matching import calculate_booking_pricing, filter_and_sort_auditors


# ==============================================================================
# PART 1: Reusable Sample Auditor Fixture
# What this code achieves: Creates a small, predictable 3-row auditor table so
# every test runs fast without depending on external CSV files.
# ==============================================================================

@pytest.fixture
def sample_auditors() -> pd.DataFrame:
    """Create sample auditor rows across hubs, standards, and spoken languages."""
    return pd.DataFrame(
        [
            {
                "auditor_id": "AUD-1",
                "auditor_name": "Demo - Kwame",
                "hub": "Tema GH",
                "lat": 5.6698,
                "lon": -0.0166,
                "apsca_verified": True,
                "daily_rate_usd": 500.0,
                "standards": "SMETA|SA8000",
                "languages": "English|Twi",
                "pro_tier": True,
                "rating": 4.9,
            },
            {
                "auditor_id": "AUD-2",
                "auditor_name": "Demo - Amara",
                "hub": "Accra GH",
                "lat": 5.6037,
                "lon": -0.1870,
                "apsca_verified": True,
                "daily_rate_usd": 450.0,
                "standards": "WRAP|SMETA",
                "languages": "English|Ga|Yoruba",
                "pro_tier": False,
                "rating": 4.7,
            },
            {
                "auditor_id": "AUD-3",
                "auditor_name": "Demo - Unverified",
                "hub": "Tema GH",
                "lat": 5.6700,
                "lon": -0.0170,
                "apsca_verified": False,
                "daily_rate_usd": 300.0,
                "standards": "SMETA",
                "languages": "English",
                "pro_tier": False,
                "rating": 5.0,
            },
        ]
    )


# ==============================================================================
# PART 2: Filtering, Distance & Sorting Tests
# What this code achieves: Verifies that unverified auditors are excluded,
# open-text language search works for any language, distances are calculated in
# kilometers, and sorting by standard, rating, or Pro priority behaves properly.
# ==============================================================================

def test_filter_open_language_and_excludes_unverified(sample_auditors: pd.DataFrame) -> None:
    """Verify open-text language filtering works and excludes unverified auditors."""
    factory_coords = (5.6800, -0.0100)
    result = filter_and_sort_auditors(
        sample_auditors,
        factory_coords=factory_coords,
        standard="SMETA",
        language="Yoruba",
        sort_by="distance",
        pro_priority=False,
    )
    assert len(result) == 1
    assert result.loc[0, "auditor_id"] == "AUD-2"
    assert result.loc[0, "distance_km"] > 0


def test_standard_sort_order(sample_auditors: pd.DataFrame) -> None:
    """Verify sorting by standard orders verified rows alphabetically by standards text."""
    factory_coords = (5.6800, -0.0100)
    result = filter_and_sort_auditors(
        sample_auditors,
        factory_coords=factory_coords,
        standard="All",
        language="",
        sort_by="standard",
    )
    assert list(result["auditor_id"]) == ["AUD-1", "AUD-2"]


def test_pro_priority_boost_in_distance_sort(sample_auditors: pd.DataFrame) -> None:
    """Verify Pro Tier auditors rank first when pro_priority=True is enabled."""
    # Place factory right next to AUD-2 in Accra so AUD-2 is physically closer
    accra_factory_coords = (5.6040, -0.1865)
    result = filter_and_sort_auditors(
        sample_auditors,
        factory_coords=accra_factory_coords,
        standard="SMETA",
        language="English",
        sort_by="distance",
        pro_priority=True,
    )
    assert list(result["auditor_id"]) == ["AUD-1", "AUD-2"]


def test_empty_match_returns_typed_distance_column(sample_auditors: pd.DataFrame) -> None:
    """Verify non-matching filters return an empty DataFrame with distance_km column."""
    result = filter_and_sort_auditors(
        sample_auditors,
        factory_coords=(5.6800, -0.0100),
        standard="SA8000",
        language="Mandarin",
    )
    assert result.empty
    assert "distance_km" in result.columns


# ==============================================================================
# PART 3: Split-Commission & Per-Audit Insurance Tests
# What this code achieves: Verifies the 8% factory fee, 12% auditor commission,
# total marketplace take rate, and optional $25/day insurance split options.
# ==============================================================================

def test_split_commission_without_insurance() -> None:
    """Verify 8% factory fee and 12% auditor commission math without insurance."""
    pricing = calculate_booking_pricing(daily_rate=500.0, days=2, include_insurance=False)
    assert pricing["base_subtotal"] == 1000.0
    assert pricing["factory_fee"] == 80.0
    assert pricing["auditor_commission"] == 120.0
    assert pricing["factory_total"] == 1080.0
    assert pricing["auditor_payout"] == 880.0
    assert pricing["awb_marketplace_revenue"] == 200.0


def test_per_audit_insurance_opt_in_factory_paid() -> None:
    """Verify optional per-audit insurance adds to factory total without cutting auditor payout."""
    pricing = calculate_booking_pricing(
        daily_rate=500.0,
        days=2,
        include_insurance=True,
        insurance_rate_per_day=25.0,
        insurance_paid_by="factory",
    )
    assert pricing["insurance_total"] == 50.0
    assert pricing["factory_total"] == 1130.0
    assert pricing["auditor_payout"] == 880.0


def test_per_audit_insurance_opt_in_auditor_paid() -> None:
    """Verify auditor-paid per-audit insurance deducts from auditor payout, not factory total."""
    pricing = calculate_booking_pricing(
        daily_rate=500.0,
        days=2,
        include_insurance=True,
        insurance_rate_per_day=25.0,
        insurance_paid_by="auditor",
    )
    assert pricing["insurance_total"] == 50.0
    assert pricing["factory_total"] == 1080.0
    assert pricing["auditor_payout"] == 830.0


def test_invalid_pricing_inputs_raise_value_error() -> None:
    """Verify invalid rates, days, or payer strings raise clear ValueErrors."""
    with pytest.raises(ValueError):
        calculate_booking_pricing(daily_rate=-100.0, days=2)
    with pytest.raises(ValueError):
        calculate_booking_pricing(daily_rate=500.0, days=0)
    with pytest.raises(ValueError):
        calculate_booking_pricing(daily_rate=500.0, days=2, insurance_paid_by="broker")
