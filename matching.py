# ==============================================================================
# PART 1: Auditor Verification, Filtering & Distance/Standard Sorting
# (matching.py — Part 1)
# What this code achieves: This code takes your list of auditors, keeps only
# APSCA-verified auditors who match the chosen compliance standard (such as
# SMETA or SA8000) and spoken language (without restricting languages to a
# fixed list), calculates straight-line surface distance in kilometers from the
# factory's coordinates, and sorts the results by distance, rating, or standard.
# ==============================================================================

import pandas as pd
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
    # Work on a copy so we do not mutate the caller's DataFrame in place
    df = auditors_df.copy()

    # Keep only APSCA-verified auditors (handles boolean True as well as "True" strings)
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

    # Normalize pro_tier and rating so sorting works reliably even with mixed types or NaNs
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


# ==============================================================================
# PART 2: Split-Commission & Per-Audit Insurance Pricing Engine
# (matching.py — Part 2)
# What this code achieves: This code calculates the exact dollar figures for an
# audit booking—computing the base subtotal, adding the 8% factory fee, deducting
# the 12% auditor commission, and applying optional $25/day liability insurance
# to either the factory or the auditor side when opted in.
# ==============================================================================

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
