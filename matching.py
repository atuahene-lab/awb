# ## What this code achieves ## : This code takes your list of auditors, keeps only the ones who are APSCA-verified and match
# the compliance standard (like SMETA or SA8000) and language (without blocking any language), calculates how far each auditor
# is from the factory using coordinates, and sorts the results by distance, rating, or compliance standard.

# code begins below:
import pandas as pd
from geopy.distance import geodesic
def filter_and_sort_auditors(
    auditors_df: pd.DataFrame,
    factory_coords: tuple[float, float],
    standard: str = "All",
    language: str = "",
    sort_by: str = "distance",
) -> pd.DataFrame:
    """Filter auditors by verification, standard, and language, then sort results."""
    # Start with a copy of the table so we do not accidentally change the original data
    df = auditors_df.copy()

  # Keep only auditors who are APSCA-verified (handle both True booleans and "True" text)
    verified_mask = df["apsca_verified"].astype(str).str.lower() == "true"
    df = df[verified_mask]

    # If the user picks a specific standard (not "All"), keep auditors who cover it
    if standard and standard.strip().lower() != "all":
        df = df[
            df["standards"].fillna("").str.contains(standard.strip(), case=False, regex=False)
        ]

    # Open language filter: works for ANY language or dialect without a fixed dropdown list
    if language and language.strip():
        df = df[
            df["languages"].fillna("").str.contains(language.strip(), case=False, regex=False)
        ]

    # If no auditors match, return an empty table right away
    if df.empty:
        df["distance_km"] = pd.Series(dtype="float64")
        return df

    # Measure straight-line surface distance in kilometers from the factory to each auditor
    df["distance_km"] = df.apply(
        lambda row: round(
            geodesic(factory_coords, (float(row["lat"]), float(row["lon"]))).km, 1
        ),
        axis=1,
    )

    # Sort the matching auditors based on the sort choice
    if sort_by == "standard":
        # Alphabetical sort by standards text, then closest auditor, then highest rating
        df = df.sort_values(
            by=["standards", "distance_km", "rating"],
            ascending=[True, True, False],
        )
    elif sort_by == "rating":
        # Highest rating first, then closest auditor
        df = df.sort_values(
            by=["rating", "distance_km"],
            ascending=[False, True],
        )
    else:
        # Default: closest auditor first, then highest rating
        df = df.sort_values(
            by=["distance_km", "rating"],
            ascending=[True, False],
        )

    return df.reset_index(drop=True)




  # ---------------------------------------SECOND PART-----------------------
# 2. Split-Commission & Per-Audit Insurance Math (matching.py — Part 2)
# What this code achieves: This code calculates the money numbers for an audit booking—adding the 8% factory service fee,
# taking out the 12% auditor commission, and optionally adding per-audit liability insurance if the auditor 
# or factory selects it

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

    # Base cost of the audit before fees or insurance
    base_subtotal = round(daily_rate * days, 2)

    # Marketplace takes an 8% fee from the factory side and 12% commission from the auditor side
    factory_fee = round(base_subtotal * 0.08, 2)
    auditor_commission = round(base_subtotal * 0.12, 2)

    # Add per-audit liability insurance only when opted in
    insurance_total = round(insurance_rate_per_day * days, 2) if include_insurance else 0.0
    factory_insurance = insurance_total if (include_insurance and insurance_paid_by == "factory") else 0.0
    auditor_insurance = insurance_total if (include_insurance and insurance_paid_by == "auditor") else 0.0

    # Final total the factory pays and final payout the auditor receives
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


# -----------------------SECTION 3 ------------------------------------------
# 3. Unit Tests for matching.py (test_matching.py)
# Why unit tests matter:
# A unit test is an automatic check that tests one small piece of code on its own using fake sample data.
# If you change your code later—for example, changing how distances sort or how fees are rounded
# the unit tests quickly warn you if something broke, saving you from clicking through the whole app by hand every time.

# What this code achieves:
# It runs automatic checks on filtering, standard sorting, distance ordering,
# 8%/12% commission math, and per-audit insurance fees to prove every formula works before connecting to Streamlit.

import pandas as pd
import pytest
from matching import calculate_booking_pricing, filter_and_sort_auditors


@pytest.fixture
def sample_auditors() -> pd.DataFrame:
    """Create tiny test rows representing auditors in different places and languages."""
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
    # Factory near Tema industrial area
    factory_coords = (5.6800, -0.0100)
    # "Yoruba" works even though it is not in a restricted dropdown list
    result = filter_and_sort_auditors(
        sample_auditors,
        factory_coords=factory_coords,
        standard="SMETA",
        language="Yoruba",
        sort_by="distance",
    )
    assert len(result) == 1
    assert result.loc[0, "auditor_id"] == "AUD-2"
    assert result.loc[0, "distance_km"] > 0


def test_standard_sort_order(sample_auditors: pd.DataFrame) -> None:
    factory_coords = (5.6800, -0.0100)
    # "SMETA|SA8000" comes before "WRAP|SMETA" alphabetically when sorting by standard
    result = filter_and_sort_auditors(
        sample_auditors,
        factory_coords=factory_coords,
        standard="All",
        language="",
        sort_by="standard",
    )
    assert list(result["auditor_id"]) == ["AUD-1", "AUD-2"]


def test_split_commission_without_insurance() -> None:
    # $500/day * 2 days = $1,000 subtotal -> $80 factory fee (8%), $120 auditor fee (12%)
    pricing = calculate_booking_pricing(daily_rate=500.0, days=2, include_insurance=False)
    assert pricing["base_subtotal"] == 1000.0
    assert pricing["factory_fee"] == 80.0
    assert pricing["auditor_commission"] == 120.0
    assert pricing["factory_total"] == 1080.0
    assert pricing["auditor_payout"] == 880.0
    assert pricing["awb_marketplace_revenue"] == 200.0


def test_per_audit_insurance_opt_in_factory_paid() -> None:
    # Add $25/day insurance for 2 days ($50 total) paid by the factory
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
