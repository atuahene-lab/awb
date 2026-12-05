# ======================================================================================
# PART 1: Auditor Verification, Filtering & Distance/Standard Sorting
# (matching.py — Part 1)
# What this code achieves: This code takes your list of auditors, keeps only
# APSCA-verified auditors who match the chosen compliance standard (such as
# SMETA or SA8000) and spoken language (without restricting languages to a
# fixed list), calculates straight-line surface distance in kilometers from the
# factory's coordinates, and sorts the results by distance, rating, or standard.
# =====================================================================================

import pandas as pd
import pytest
from geopy.distance import geodesic


def filter_and_sort_auditors(
    auditors_df: pd.DataFrame,
    factory_coords: tuple[float, float],
    standard: str = "All",
    language: str = "",
    sort_by: str = "distance",
    pro_priority: bool = True,
) -> pd.DataFrame:
    """Filter auditors by verification, standard, and language, then sort results."""
    # Work on a copy so we do not accidentally mutate the original DataFrame
    df = auditors_df.copy()

    # Keep only APSCA-verified auditors (handles boolean True as well as "True" text)
    verified_mask = df["apsca_verified"].astype(str).str.strip().str.lower() == "true"
    df = df[verified_mask]

    # Filter by compliance standard unless "All" (or blank) is selected
    if standard and standard.strip().lower() != "all":
        df = df[
            df["standards"].fillna("").str.contains(standard.strip(), case=False, regex=False)
        ]

    # Open language filter: matches any language or dialect entered by the user
    if language and language.strip():
        df = df[
            df["languages"].fillna("").str.contains(language.strip(), case=False, regex=False)
        ]

    # Return an empty table with a typed distance_km column if no auditors match
    if df.empty:
        df["distance_km"] = pd.Series(dtype="float64")
        return df.reset_index(drop=True)

    # Calculate geodesic (surface) distance in kilometers from factory to auditor
    df["distance_km"] = df.apply(
        lambda row: round(
            geodesic(factory_coords, (float(row["lat"]), float(row["lon"]))).km, 1
        ),
        axis=1,
    )

    # Normalize pro_tier and rating so sorting works reliably with mixed types or NaNs
    pro_bool = df["pro_tier"].astype(str).str.strip().str.lower() == "true"
    df["_pro_rank"] = (~pro_bool).astype(int) if pro_priority else 0
    df["_rating_num"] = pd.to_numeric(df["rating"], errors="coerce").fillna(0.0)

    # Sort according to the requested mode while keeping tie-breakers deterministic
    if sort_by == "standard":
        # Alphabetical by compliance standard string, then distance, then rating
        df = df.sort_values(
            by=["standards", "distance_km", "_rating_num"],
            ascending=[True, True, False],
        )
    elif sort_by == "rating":
        # Optional Pro Tier boost, then highest rating first, then closest distance
        df = df.sort_values(
            by=["_pro_rank", "_rating_num", "distance_km"],
            ascending=[True, False, True],
        )
    else:
        # Default: optional Pro Tier boost, then nearest distance first, then highest rating
        df = df.sort_values(
            by=["_pro_rank", "distance_km", "_rating_num"],
            ascending=[True, True, False],
        )

    # Drop temporary helper columns used only for sorting
    df = df.drop(columns=["_pro_rank", "_rating_num"])
    return df.reset_index(drop=True)


# ========================================================================================
# PART 2: Split-Commission & Per-Audit Insurance Pricing Engine
# (matching.py — Part 2)
# What this code achieves: This code calculates the exact dollar figures for an
# audit booking—computing the base subtotal, adding the 8% factory fee, deducting
# the 12% auditor commission, and applying optional $25/day liability insurance
# to either the factory or the auditor side when opted in.
# =========================================================================================

def calculate_booking_pricing(
    daily_rate: float,
    days: int,
    include_insurance: bool = False,
    insurance_rate_per_day: float = 25.0,
    insurance_paid_by: str = "factory",
) -> dict[str, float]:
    """Calculate subtotal, 8% factory fee, 12% auditor commission, and optional insurance."""
    if daily_rate < 0 or days < 1:
        raise ValueError("Daily rate must be non-negative and days must be at least 1.")
    if insurance_rate_per_day < 0:
        raise ValueError("Insurance rate per day cannot be negative.")
    if insurance_paid_by not in ("factory", "auditor"):
        raise ValueError("insurance_paid_by must be either 'factory' or 'auditor'.")

    # Base audit fee before marketplace service fees or insurance
    base_subtotal = round(daily_rate * days, 2)

    # Split-commission structure: 8% factory fee + 12% auditor commission
    factory_fee = round(base_subtotal * 0.08, 2)
    auditor_commission = round(base_subtotal * 0.12, 2)

    # Per-audit liability insurance is added only when opted in
    insurance_total = round(insurance_rate_per_day * days, 2) if include_insurance else 0.0
    factory_insurance = (
        insurance_total if (include_insurance and insurance_paid_by == "factory") else 0.0
    )
    auditor_insurance = (
        insurance_total if (include_insurance and insurance_paid_by == "auditor") else 0.0
    )

    # Final totals used across Tab 1 (Factory Booking) and Tab 2 (Auditor Payout Preview)
    factory_total = round(base_subtotal + factory_fee + factory_insurance, 2)
    auditor_payout = round(base_subtotal - auditor_commission - auditor_insurance, 2)
    awb_marketplace_revenue = round(factory_fee + auditor_commission, 2)

    return {
        "base_subtotal": base_subtotal,
        "factory_fee": factory_fee,
        "auditor_commission": auditor_commission,
        "insurance_total": insurance_total,
        "factory_total": factory_total,
        "auditor_payout": auditor_payout,
        "awb_marketplace_revenue": awb_marketplace_revenue,
    }


# ====================================================================================
# PART 3: Pytest Unit Tests for matching.py
# What this code achieves: This code runs automated pytest checks on sample
# auditor data to verify filtering, standard sorting, distance calculation,
# 8%/12% commission math, and per-audit insurance totals whenever you run
# `pytest` in your terminal.
# ===================================================================================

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


def test_filter_open_language_and_distance_sort(sample_auditors: pd.DataFrame) -> None:
    """Verify open-text language filtering and distance calculation exclude unverified rows."""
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
    """Verify sorting by standard orders rows alphabetically by standards text."""
    factory_coords = (5.6800, -0.0100)
    result = filter_and_sort_auditors(
        sample_auditors,
        factory_coords=factory_coords,
        standard="All",
        language="",
        sort_by="standard",
    )
    assert list(result["auditor_id"]) == ["AUD-1", "AUD-2"]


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
