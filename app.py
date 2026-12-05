# Setup, Data Loader & Sidebar Filters (app.py — Part 1)
# What this code achieves: This code sets up the Streamlit page, loads your auditor list from data/auditors.csv, and creates
# the sidebar controls where a factory user chooses their location coordinates, compliance standard, language, audit length in # days, sorting order, and whether to add per-audit liability insurance.
import pandas as pd
import streamlit as st

from matching import calculate_booking_pricing, filter_and_sort_auditors

# Configure basic page layout and title
st.set_page_config(
    page_title="Audits-Without-Borders (awb) — Factory Booking",
    page_icon="🛡️",
    layout="wide",
)


@st.cache_data
def load_auditors(csv_path: str = "data/auditors.csv") -> pd.DataFrame:
    """Load the auditor CSV once and cache it for fast filtering."""
    df = pd.read_csv(csv_path)
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    df["daily_rate_usd"] = pd.to_numeric(df["daily_rate_usd"], errors="coerce")
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
    return df.dropna(subset=["lat", "lon", "daily_rate_usd"])


def render_sidebar_filters(auditors_df: pd.DataFrame) -> dict:
    """Render sidebar inputs for factory search, sorting, and insurance options."""
    st.sidebar.header("Factory Search Filters")

    # Collect unique compliance standards from the CSV so the dropdown stays in sync with data
    raw_standards = set()
    for entry in auditors_df["standards"].fillna(""):
        for item in str(entry).split("|"):
            cleaned = item.strip()
            if cleaned:
                raw_standards.add(cleaned)
    standard_options = ["All"] + sorted(raw_standards)

    selected_standard = st.sidebar.selectbox("Compliance Standard", options=standard_options)

    # Open text input so factories can search any language without a restricted list
    selected_language = st.sidebar.text_input(
        "Auditor Language (optional)",
        placeholder="e.g., English, Twi, Mandarin, Spanish",
    )

    st.sidebar.subheader("Factory Location Coordinates")
    factory_lat = st.sidebar.number_input(
        "Factory Latitude",
        min_value=-90.0,
        max_value=90.0,
        value=5.6698,
        format="%.4f",
    )
    factory_lon = st.sidebar.number_input(
        "Factory Longitude",
        min_value=-180.0,
        max_value=180.0,
        value=-0.0166,
        format="%.4f",
    )

    st.sidebar.subheader("Audit & Pricing Options")
    audit_days = st.sidebar.slider("Audit Duration (Days)", min_value=1, max_value=10, value=2)
    sort_by = st.sidebar.selectbox(
        "Sort Auditors By",
        options=["distance", "rating", "standard"],
        format_func=lambda x: {
            "distance": "Nearest Distance (km)",
            "rating": "Highest Rating",
            "standard": "Standard (A–Z)",
        }[x],
    )

    include_insurance = st.sidebar.checkbox(
        "Add Per-Audit Liability Insurance ($25/day)",
        value=False,
    )
    insurance_payer_label = st.sidebar.selectbox(
        "Who Pays Insurance?",
        options=["Factory", "Auditor"],
        disabled=not include_insurance,
    )
    insurance_paid_by = "factory" if insurance_payer_label == "Factory" else "auditor"

    return {
        "standard": selected_standard,
        "language": selected_language,
        "factory_coords": (float(factory_lat), float(factory_lon)),
        "audit_days": int(audit_days),
        "sort_by": sort_by,
        "include_insurance": include_insurance,
        "insurance_paid_by": insurance_paid_by,
    }

# ---------------------------------SECTION 2 ---------------------------------------
# Results Cards, Pricing Breakdown & Booking Request Form (app.py — Part 2)
# What this code achieves: This code runs filter_and_sort_auditors and calculate_booking_pricing using the sidebar
# choices, shows each matching auditor in a clean card with full fee transparency,
# and lets a factory submit a booking request that is saved in the current session.

def render_factory_booking_view() -> None:
    """Render View 1: Factory Booking & Discovery UI."""
    st.title("Audits-Without-Borders (awb)")
    st.caption("Direct matching between factories and APSCA-verified independent compliance auditors")

    # Initialize session storage for submitted booking requests during this demo session
    if "booking_requests" not in st.session_state:
        st.session_state["booking_requests"] = []

    auditors_df = load_auditors()
    filters = render_sidebar_filters(auditors_df)

    matches = filter_and_sort_auditors(
        auditors_df=auditors_df,
        factory_coords=filters["factory_coords"],
        standard=filters["standard"],
        language=filters["language"],
        sort_by=filters["sort_by"],
    )

    st.subheader(f"Matching Verified Auditors ({len(matches)} found)")

    if matches.empty:
        st.info("No verified auditors matched your current filters. Try clearing the language filter or selecting 'All' standards.")
    else:
        for idx, auditor in matches.iterrows():
            pricing = calculate_booking_pricing(
                daily_rate=float(auditor["daily_rate_usd"]),
                days=filters["audit_days"],
                include_insurance=filters["include_insurance"],
                insurance_rate_per_day=25.0,
                insurance_paid_by=filters["insurance_paid_by"],
            )

            pro_badge = " • ⭐ Pro Tier" if str(auditor["pro_tier"]).lower() == "true" else ""
            with st.container(border=True):
                left_col, right_col = st.columns([2, 1])

                with left_col:
                    st.markdown(f"### {auditor['auditor_name']}{pro_badge}")
                    st.write(
                        f"**Hub:** {auditor['hub']} • **Distance:** {auditor['distance_km']} km • "
                        f"**Rating:** {auditor['rating']} / 5.0"
                    )
                    st.write(f"**Standards:** {auditor['standards']}")
                    st.write(f"**Languages:** {auditor['languages']}")

                with right_col:
                    st.markdown("**Transparent Pricing Breakdown**")
                    st.write(f"Daily Rate: ${float(auditor['daily_rate_usd']):,.2f} × {filters['audit_days']}d")
                    st.write(f"Subtotal: ${pricing['base_subtotal']:,.2f}")
                    st.write(f"8% Factory Fee: ${pricing['factory_fee']:,.2f}")
                    if filters["include_insurance"]:
                        st.write(
                            f"Insurance ({filters['insurance_paid_by'].title()}): "
                            f"${pricing['insurance_total']:,.2f}"
                        )
                    st.markdown(f"**Factory Total: ${pricing['factory_total']:,.2f}**")
                    st.caption(f"Auditor Net Payout (after 12% fee): ${pricing['auditor_payout']:,.2f}")

                # Expandable booking request form per auditor card
                with st.expander(f"Request Booking with {auditor['auditor_name']}"):
                    with st.form(key=f"book_form_{auditor['auditor_id']}_{idx}"):
                        factory_name = st.text_input("Factory / Facility Name", placeholder="e.g., Tema Apparel Works")
                        preferred_date = st.date_input("Preferred Start Date")
                        notes = st.text_area(
                            "Audit Scope / Notes",
                            placeholder="e.g., Pre-audit readiness check for SMETA 4-Pillar",
                        )
                        submitted = st.form_submit_button("Submit Booking Request")

                        if submitted:
                            if not factory_name.strip():
                                st.warning("Please enter your factory or facility name before submitting.")
                            else:
                                st.session_state["booking_requests"].append(
                                    {
                                        "auditor_id": auditor["auditor_id"],
                                        "auditor_name": auditor["auditor_name"],
                                        "factory_name": factory_name.strip(),
                                        "start_date": str(preferred_date),
                                        "days": filters["audit_days"],
                                        "factory_total_usd": pricing["factory_total"],
                                        "insurance_included": filters["include_insurance"],
                                        "notes": notes.strip(),
                                    }
                                )
                                st.success(
                                    f"Booking request submitted for {factory_name.strip()} "
                                    f"with {auditor['auditor_name']} (${pricing['factory_total']:,.2f} total)."
                                )

    # Show submitted requests in this session below the cards
    if st.session_state["booking_requests"]:
        st.divider()
        st.subheader("Submitted Booking Requests (Session Log)")
        st.dataframe(pd.DataFrame(st.session_state["booking_requests"]), use_container_width=True)


if __name__ == "__main__":
    render_factory_booking_view()
  

