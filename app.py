# ============================================================================================
# PART 1: Setup, Data Loader & Sidebar Filters (app.py — Part 1)
# What this code achieves: This code imports required packages, sets up the
# Streamlit page layout, loads and cleans the auditor CSV from data/auditors.csv,
# and builds the sidebar filters where a factory chooses location coordinates,
# compliance standard, language, audit duration, sort order, and insurance.
# ============================================================================================

import pandas as pd
import streamlit as st

from matching import calculate_booking_pricing, filter_and_sort_auditors

# Configure page metadata and wide layout once at module startup
st.set_page_config(
    page_title="Auditors-Without-Borders (awb) — Marketplace & Readiness",
    page_icon="🛡️",
    layout="wide",
)


@st.cache_data
def load_auditors(csv_path: str = "data/auditors.csv") -> pd.DataFrame:
    """Load the auditor CSV once, coerce numeric columns, and drop invalid rows."""
    df = pd.read_csv(csv_path)
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    df["daily_rate_usd"] = pd.to_numeric(df["daily_rate_usd"], errors="coerce")
    df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
    return df.dropna(subset=["lat", "lon", "daily_rate_usd"])


def render_sidebar_filters(auditors_df: pd.DataFrame) -> dict:
    """Render sidebar inputs for factory search, sorting, and insurance options."""
    st.sidebar.header("Factory Search Filters")

    # Gather unique pipe-delimited compliance standards dynamically from the CSV
    raw_standards = set()
    for entry in auditors_df["standards"].fillna(""):
        for item in str(entry).split("|"):
            cleaned = item.strip()
            if cleaned:
                raw_standards.add(cleaned)
    standard_options = ["All"] + sorted(raw_standards)

    selected_standard = st.sidebar.selectbox("Compliance Standard", options=standard_options)

    # Free-text input so factories can filter by any spoken or audit language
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


# ===========================================================================================
# PART 2: Factory Booking & Discovery View (app.py — Part 2)
# What this code achieves: This code filters and sorts verified auditors using
# matching.py, applies any live rate/Pro/availability updates saved in the
# session, displays transparent pricing cards, and records booking requests.
# ==========================================================================================

def _apply_session_auditor_updates(auditors_df: pd.DataFrame) -> pd.DataFrame:
    """Merge any session edits from the Auditor Portal into the auditor table."""
    profiles = st.session_state.get("auditor_profiles")
    if not profiles:
        return auditors_df

    updated_df = auditors_df.copy()
    for i, row in updated_df.iterrows():
        aud_id = str(row["auditor_id"])
        if aud_id in profiles:
            prof = profiles[aud_id]
            updated_df.at[i, "daily_rate_usd"] = float(prof["daily_rate_usd"])
            updated_df.at[i, "pro_tier"] = bool(prof["pro_tier"])
    return updated_df


def render_factory_booking_view(auditors_df: pd.DataFrame | None = None) -> None:
    """Render View 1: Factory Booking & Discovery UI."""
    # Initialize session log for submitted booking requests during the active session
    if "booking_requests" not in st.session_state:
        st.session_state["booking_requests"] = []

    if auditors_df is None:
        auditors_df = load_auditors()

    effective_df = _apply_session_auditor_updates(auditors_df)
    filters = render_sidebar_filters(effective_df)

    matches = filter_and_sort_auditors(
        auditors_df=effective_df,
        factory_coords=filters["factory_coords"],
        standard=filters["standard"],
        language=filters["language"],
        sort_by=filters["sort_by"],
    )

    st.subheader(f"Matching Verified Auditors ({len(matches)} found)")

    if matches.empty:
        st.info(
            "No verified auditors matched your current filters. Try clearing the "
            "language filter or selecting 'All' standards."
        )
    else:
        for idx, auditor in matches.iterrows():
            pricing = calculate_booking_pricing(
                daily_rate=float(auditor["daily_rate_usd"]),
                days=filters["audit_days"],
                include_insurance=filters["include_insurance"],
                insurance_rate_per_day=25.0,
                insurance_paid_by=filters["insurance_paid_by"],
            )

            is_pro = str(auditor["pro_tier"]).strip().lower() == "true" or auditor["pro_tier"] is True
            pro_badge = " • ⭐ Pro Tier" if is_pro else ""

            # Check session availability if the auditor updated status in Tab 2
            aud_id = str(auditor["auditor_id"])
            is_available = (
                st.session_state.get("auditor_profiles", {})
                .get(aud_id, {})
                .get("available_for_bookings", True)
            )
            avail_text = "Available" if is_available else "Currently Busy"

            with st.container(border=True):
                left_col, right_col = st.columns([2, 1])

                with left_col:
                    st.markdown(f"### {auditor['auditor_name']}{pro_badge}")
                    st.write(
                        f"**Hub:** {auditor['hub']} • **Distance:** {auditor['distance_km']} km • "
                        f"**Rating:** {auditor['rating']} / 5.0 • **Status:** {avail_text}"
                    )
                    st.write(f"**Standards:** {auditor['standards']}")
                    st.write(f"**Languages:** {auditor['languages']}")

                with right_col:
                    st.markdown("**Transparent Pricing Breakdown**")
                    st.write(
                        f"Daily Rate: ${float(auditor['daily_rate_usd']):,.2f} × {filters['audit_days']}d"
                    )
                    st.write(f"Subtotal: ${pricing['base_subtotal']:,.2f}")
                    st.write(f"8% Factory Fee: ${pricing['factory_fee']:,.2f}")
                    if filters["include_insurance"]:
                        st.write(
                            f"Insurance ({filters['insurance_paid_by'].title()}): "
                            f"${pricing['insurance_total']:,.2f}"
                        )
                    st.markdown(f"**Factory Total: ${pricing['factory_total']:,.2f}**")
                    st.caption(
                        f"Auditor Net Payout (after 12% fee): ${pricing['auditor_payout']:,.2f}"
                    )

                # Expandable booking request form unique to each auditor row
                with st.expander(f"Request Booking with {auditor['auditor_name']}"):
                    with st.form(key=f"book_form_{auditor['auditor_id']}_{idx}"):
                        factory_name = st.text_input(
                            "Factory / Facility Name",
                            placeholder="e.g., Tema Apparel Works",
                        )
                        preferred_date = st.date_input("Preferred Start Date")
                        notes = st.text_area(
                            "Audit Scope / Notes",
                            placeholder="e.g., Pre-audit readiness check for SMETA 4-Pillar",
                        )
                        submitted = st.form_submit_button("Submit Booking Request")

                        if submitted:
                            if not factory_name.strip():
                                st.warning(
                                    "Please enter your factory or facility name before submitting."
                                )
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

    # Display all booking requests submitted during the current user session
    if st.session_state["booking_requests"]:
        st.divider()
        st.subheader("Submitted Booking Requests (Session Log)")
        st.dataframe(pd.DataFrame(st.session_state["booking_requests"]), use_container_width=True)


# ==========================================================================================
# PART 3A: Auditor Portal & Pro Tier Controls (app.py — Part 3A)
# What this code achieves: This code initializes session profile state for
# auditors and provides controls to toggle booking availability, adjust daily
# rates, enable Pro Tier placement, and opt into $25/day liability insurance.
# =========================================================================================

def _init_auditor_portal_state(auditors_df: pd.DataFrame) -> None:
    """Initialize editable auditor settings in Streamlit session state once."""
    if "auditor_profiles" in st.session_state:
        return

    profiles = {}
    for _, row in auditors_df.iterrows():
        aud_id = str(row["auditor_id"])
        is_pro = str(row["pro_tier"]).strip().lower() == "true"
        profiles[aud_id] = {
            "auditor_id": aud_id,
            "auditor_name": str(row["auditor_name"]),
            "hub": str(row["hub"]),
            "standards": str(row["standards"]),
            "languages": str(row["languages"]),
            "rating": float(row["rating"]),
            "available_for_bookings": True,
            "daily_rate_usd": float(row["daily_rate_usd"]),
            "pro_tier": is_pro,
            "per_audit_insurance_opt_in": is_pro,
        }
    st.session_state["auditor_profiles"] = profiles


def render_auditor_portal_view(auditors_df: pd.DataFrame) -> str:
    """Render View 2: Auditor Portal controls and return the selected auditor ID."""
    _init_auditor_portal_state(auditors_df)
    profiles = st.session_state["auditor_profiles"]

    st.subheader("Auditor Portal & Pro Tier Controls")
    st.caption(
        "Manage booking availability, set your daily rate, toggle Pro search placement, "
        "and opt into per-audit liability insurance ($25/day)."
    )

    auditor_ids = list(profiles.keys())
    selected_id = st.selectbox(
        "Select Auditor Profile (Demo)",
        options=auditor_ids,
        format_func=lambda aid: f"{profiles[aid]['auditor_name']} ({aid}) — {profiles[aid]['hub']}",
    )
    current = profiles[selected_id]

    with st.form(key=f"auditor_portal_form_{selected_id}"):
        col_left, col_right = st.columns(2)

        with col_left:
            st.markdown("**Availability & Daily Rate**")
            available = st.toggle(
                "Available for New Factory Bookings",
                value=bool(current["available_for_bookings"]),
            )
            daily_rate = st.number_input(
                "Daily Audit Rate (USD)",
                min_value=100.0,
                max_value=5000.0,
                value=float(current["daily_rate_usd"]),
                step=10.0,
                format="%.2f",
            )

        with col_right:
            st.markdown("**Pro Tier ($39–$79/mo) & Liability Insurance**")
            pro_enabled = st.checkbox(
                "Enable Pro Tier Priority Placement & Verified Pro Badge",
                value=bool(current["pro_tier"]),
            )
            insurance_opt_in = st.checkbox(
                "Opt In to Per-Audit Liability Insurance Referral ($25/day)",
                value=bool(current["per_audit_insurance_opt_in"]),
            )

        save_clicked = st.form_submit_button("Save Auditor Settings")
        if save_clicked:
            profiles[selected_id] = {
                **current,
                "available_for_bookings": bool(available),
                "daily_rate_usd": float(daily_rate),
                "pro_tier": bool(pro_enabled),
                "per_audit_insurance_opt_in": bool(insurance_opt_in),
            }
            st.session_state["auditor_profiles"] = profiles
            st.success(f"Updated settings for {profiles[selected_id]['auditor_name']} in this session.")

    return selected_id


# ==============================================================================================
# PART 3B: Auditor Payout Preview & Roster Summary (app.py — Part 3B)
# What this code achieves: This code previews the selected auditor's net payout
# for a sample 2-day audit after the 12% commission and optional $25/day
# insurance, and displays a roster status table for the active session.
# =============================================================================================

def _render_auditor_payout_preview(current: dict) -> None:
    """Display sample 2-day payout math and current profile summary."""
    preview = calculate_booking_pricing(
        daily_rate=float(current["daily_rate_usd"]),
        days=2,
        include_insurance=bool(current["per_audit_insurance_opt_in"]),
        insurance_rate_per_day=25.0,
        insurance_paid_by="auditor",
    )

    st.markdown(f"**Sample 2-Day Engagement Payout Preview — {current['auditor_name']}**")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("2-Day Subtotal", f"${preview['base_subtotal']:,.2f}")
    m2.metric("12% Commission", f"-${preview['auditor_commission']:,.2f}")
    m3.metric("Insurance (2d)", f"-${preview['insurance_total']:,.2f}")
    m4.metric("Est. Net Payout", f"${preview['auditor_payout']:,.2f}")

    status_label = "Available" if current["available_for_bookings"] else "Unavailable / Busy"
    pro_label = "Active (Priority Rank)" if current["pro_tier"] else "Standard Free Tier"
    ins_label = "Opted In ($25/day)" if current["per_audit_insurance_opt_in"] else "Not Opted In"
    st.info(
        f"**Profile Status:** {status_label} • **Tier:** {pro_label} • **Liability Insurance:** {ins_label}"
    )

    st.markdown("**Auditor Roster Status Overview (Session)**")
    summary_rows = [
        {
            "ID": p["auditor_id"],
            "Auditor": p["auditor_name"],
            "Hub": p["hub"],
            "Available": p["available_for_bookings"],
            "Daily Rate ($)": round(p["daily_rate_usd"], 2),
            "Pro Tier": p["pro_tier"],
            "Per-Audit Insurance": p["per_audit_insurance_opt_in"],
        }
        for p in st.session_state["auditor_profiles"].values()
    ]
    st.dataframe(pd.DataFrame(summary_rows), use_container_width=True)


# ==================================================================================================
# PART 4A: Factory Readiness Passport & CAP Setup (app.py — Part 4A)
# What this code achieves: This code initializes sample Corrective Action Plans
# (CAPs) in session state and renders the Readiness Passport score, status,
# and progress bar for the selected factory and $99-$299/month SaaS tier.
# ==================================================================================================

def _init_readiness_state() -> None:
    """Initialize mock Factory Readiness Passports and CAP items once per session."""
    if "factory_cap_items" in st.session_state:
        return

    st.session_state["factory_cap_items"] = [
        {
            "cap_id": "CAP-101",
            "factory": "Demo - Tema Apparel Works (GH)",
            "standard": "SMETA 4-Pillar",
            "finding": "Fire exit signage & emergency lighting inspection log gap",
            "owner": "EHS Lead",
            "due_date": "2026-12-20",
            "status": "In Progress",
        },
        {
            "cap_id": "CAP-102",
            "factory": "Demo - Tema Apparel Works (GH)",
            "standard": "SA8000",
            "finding": "Overtime consent records missing for 3 production lines",
            "owner": "HR Compliance",
            "due_date": "2026-12-15",
            "status": "Open",
        },
        {
            "cap_id": "CAP-103",
            "factory": "Demo - Tema Apparel Works (GH)",
            "standard": "WRAP",
            "finding": "Chemical storage secondary containment bund verified",
            "owner": "Facilities Mgr",
            "due_date": "2026-11-30",
            "status": "Closed",
        },
        {
            "cap_id": "CAP-201",
            "factory": "Demo - Gazipur Knit Hub (BD)",
            "standard": "SMETA 4-Pillar",
            "finding": "Monthly needle-control log signature missing on shift B",
            "owner": "QA Supervisor",
            "due_date": "2026-12-28",
            "status": "Open",
        },
    ]


def _render_readiness_passport(factory_name: str, saas_tier: str, factory_caps: list[dict]) -> int:
    """Render Readiness Passport summary metrics and return computed readiness score."""
    total_caps = len(factory_caps)
    closed_caps = sum(1 for item in factory_caps if item["status"] == "Closed")
    open_caps = total_caps - closed_caps

    # Readiness score scales by percentage of CAPs marked Closed (100% if none open)
    readiness_score = 100 if total_caps == 0 else round((closed_caps / total_caps) * 100)
    passport_status = (
        "Passport Ready"
        if readiness_score >= 80
        else ("Action Required" if readiness_score >= 50 else "High Gap Risk")
    )

    st.markdown(f"### Readiness Passport — {factory_name}")
    st.caption(f"Active SaaS Plan: **{saas_tier}**")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Readiness Score", f"{readiness_score}%")
    m2.metric("Passport Status", passport_status)
    m3.metric("Open / Active CAPs", str(open_caps))
    m4.metric("Closed CAPs", f"{closed_caps} / {total_caps}")

    st.progress(readiness_score / 100.0)
    return readiness_score


# ===============================================================================================
# PART 4B: Interactive CAP Tracker & Add CAP Form (app.py — Part 4B)
# What this code achieves: This code lets users filter CAPs by facility, preview
# $99-$299/month SaaS plans, update existing CAP statuses, and log new CAPs.
# ==============================================================================================

def render_readiness_cap_tracker_view() -> None:
    """Render View 3: $99-$299/mo SaaS Factory Readiness Passport & CAP Tracker."""
    _init_readiness_state()
    all_caps: list[dict] = st.session_state["factory_cap_items"]

    st.subheader("Factory Readiness Passport & CAP Tracker ($99–$299/mo SaaS)")
    st.caption(
        "Track Corrective Action Plans (CAPs), monitor audit readiness before buyer "
        "inspections, and preview monthly SaaS plan tiers."
    )

    col_f, col_t = st.columns(2)
    with col_f:
        factories = sorted({item["factory"] for item in all_caps})
        selected_factory = st.selectbox("Select Factory Facility", options=factories)

    with col_t:
        saas_tier = st.selectbox(
            "Select SaaS Subscription Tier",
            options=[
                "Starter ($99/mo — 1 Facility, Basic CAP Tracker)",
                "Growth ($199/mo — Multi-Standard Readiness Passport)",
                "Enterprise ($299/mo — Multi-Site CAPs & Buyer Share View)",
            ],
        )

    factory_caps = [item for item in all_caps if item["factory"] == selected_factory]
    _render_readiness_passport(selected_factory, saas_tier, factory_caps)

    st.markdown("**Corrective Action Plans (CAPs)**")
    if factory_caps:
        st.dataframe(pd.DataFrame(factory_caps), use_container_width=True)

        # Allow updating the status of any CAP item for the selected factory
        cap_lookup = {f"{c['cap_id']} — {c['finding']}": c for c in factory_caps}
        chosen_cap_label = st.selectbox("Update Status for CAP", options=list(cap_lookup.keys()))
        new_status = st.selectbox(
            "New CAP Status",
            options=["Open", "In Progress", "Closed"],
            index=["Open", "In Progress", "Closed"].index(cap_lookup[chosen_cap_label]["status"]),
        )
        if st.button("Update CAP Status"):
            target_id = cap_lookup[chosen_cap_label]["cap_id"]
            for item in st.session_state["factory_cap_items"]:
                if item["cap_id"] == target_id:
                    item["status"] = new_status
                    break
            st.success(f"Updated {target_id} to '{new_status}'.")
            st.rerun()
    else:
        st.info("No CAP items logged for this facility yet.")

    with st.expander("Add New Corrective Action Plan (CAP)"):
        with st.form(key="add_cap_form"):
            cap_standard = st.text_input("Compliance Standard", value="SMETA 4-Pillar")
            cap_finding = st.text_input(
                "Finding / Non-Conformity",
                placeholder="e.g., Fire extinguisher tag expired in warehouse",
            )
            cap_owner = st.text_input("Action Owner", placeholder="e.g., Safety Officer")
            cap_due_date = st.date_input("Target Closure Date")
            cap_submitted = st.form_submit_button("Add CAP Item")

            if cap_submitted:
                if not cap_finding.strip() or not cap_owner.strip():
                    st.warning("Please enter both a finding description and an action owner.")
                else:
                    next_num = len(st.session_state["factory_cap_items"]) + 300
                    st.session_state["factory_cap_items"].append(
                        {
                            "cap_id": f"CAP-{next_num}",
                            "factory": selected_factory,
                            "standard": cap_standard.strip() or "SMETA",
                            "finding": cap_finding.strip(),
                            "owner": cap_owner.strip(),
                            "due_date": str(cap_due_date),
                            "status": "Open",
                        }
                    )
                    st.success("Added new CAP item to your session tracker.")
                    st.rerun()


# ====================================================================================================
# MAIN ENTRY POINT: Single 3-Tab Application Wiring
# What this code achieves: This code sets the main app header, initializes shared
# session state once, and renders all three views inside Streamlit tabs.
# ===================================================================================================

def main() -> None:
    """Main entry point combining View 1, View 2, and View 3 into three tabs."""
    # Crisp UI spacing, card elevation, and clean tab styling
    st.markdown(
        """
        <style>
            .block-container {
                padding-top: 1.5rem;
                padding-bottom: 2.5rem;
                max-width: 1280px;
            }
            [data-testid="stMetric"] {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 10px;
                padding: 0.75rem 1rem;
            }
            div[data-testid="stVerticalBlockBorderWrapper"] {
                border-radius: 12px;
                border-color: #E2E8F0;
            }
            button[data-baseweb="tab"] {
                font-weight: 600;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


    
    # Centered top banner with brand name on top and slogan directly underneath
    with st.container(border=True):
        st.markdown(
            """
            <div style="text-align: center; padding: 0.25rem 0;">
                <h2 style="margin: 0 0 0.35rem 0;">🛡️ A u d i t o r s - W i t h o u t - B o r d e r s (a w b)</h2>
                <p style="margin: 0; font-size: 1.05rem;">
                    <strong>Marketplace  Readiness</strong>
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Load auditor dataset once and initialize shared session state for the portal
    auditors_df = load_auditors()
    _init_auditor_portal_state(auditors_df)

    # Create the three top-level navigation tabs
    tab_factory, tab_auditor, tab_readiness = st.tabs(
        [
            "Factory Booking & Discovery",
            "Auditor Portal & Pro Tier",
            "Factory Readiness & CAP Tracker",
        ]
    )

    with tab_factory:
        render_factory_booking_view(auditors_df=auditors_df)

    with tab_auditor:
        selected_id = render_auditor_portal_view(auditors_df=auditors_df)
        active_id = selected_id or list(st.session_state["auditor_profiles"].keys())[0]
        _render_auditor_payout_preview(st.session_state["auditor_profiles"][active_id])

    with tab_readiness:
        render_readiness_cap_tracker_view()


if __name__ == "__main__":
    main()
