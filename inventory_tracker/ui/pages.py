"""Role-aware Streamlit page renderers."""

from datetime import date, timedelta
import sqlite3

import pandas as pd
import plotly.express as px
import streamlit as st

from inventory_tracker.database.sqlite_repository import SQLiteRepository
from inventory_tracker.models import User
from inventory_tracker.services.auth_service import AuthenticationService
from inventory_tracker.services.dashboard_service import DashboardService
from inventory_tracker.services.master_service import MasterDataService
from inventory_tracker.services.movement_service import MovementService
from inventory_tracker.services.permissions import can
from inventory_tracker.services.report_service import ReportService
from inventory_tracker.validation import ValidationError


def apply_theme(mode: str) -> None:
    """Apply compact corporate styling for the selected mode."""
    if mode == "Dark":
        background, panel, text, muted = "#0B1220", "#111C2E", "#E5EDF8", "#9FB0C6"
    else:
        background, panel, text, muted = "#F5F7FB", "#FFFFFF", "#12233F", "#64748B"
    st.markdown(
        f"""
        <style>
        .stApp {{ background: {background}; color: {text}; }}
        [data-testid="stMain"] {{
            color: {text};
        }}
        [data-testid="stMain"] h1,
        [data-testid="stMain"] h2,
        [data-testid="stMain"] h3,
        [data-testid="stMain"] label,
        [data-testid="stMain"] label p,
        [data-testid="stMain"] [data-testid="stWidgetLabel"] p,
        [data-testid="stMain"] [data-testid="stMetricLabel"] *,
        [data-testid="stMain"] [data-testid="stMetricValue"] *,
        [data-testid="stMain"] [data-testid="stMetricDelta"] * {{
            color: {text} !important;
        }}
        [data-testid="stMain"] [data-testid="stCaptionContainer"] p,
        [data-testid="stMain"] .stCaption {{
            color: {muted} !important;
        }}
        [data-testid="stMain"] input,
        [data-testid="stMain"] textarea {{
            color: #0F172A !important;
        }}
        [data-testid="stMetric"] {{
            background: {panel}; border: 1px solid rgba(120,140,170,.2);
            border-radius: 12px; padding: 14px;
        }}
        [data-testid="stSidebar"] {{ border-right: 1px solid rgba(120,140,170,.2); }}
        .block-container {{ padding-top: 1.5rem; max-width: 1500px; }}
        .page-caption {{ color: {muted}; margin-top: -12px; margin-bottom: 20px; }}
        @media (max-width: 768px) {{
            .block-container {{
                padding: 0.75rem 0.85rem 2rem;
            }}
            h1 {{
                font-size: 2rem !important;
                line-height: 1.15 !important;
            }}
            h2 {{ font-size: 1.45rem !important; }}
            [data-testid="stForm"] {{
                width: 100%;
                padding: 1rem;
                border-radius: 14px;
            }}
            [data-testid="stTextInput"] input,
            [data-testid="stNumberInput"] input {{
                min-height: 48px;
                font-size: 16px;
            }}
            [data-testid="stFormSubmitButton"] button,
            [data-testid="stBaseButton-primary"],
            [data-testid="stBaseButton-secondary"] {{
                min-height: 50px;
                font-size: 16px;
                border-radius: 10px;
            }}
            [data-testid="stMetric"] {{
                padding: 0.8rem;
            }}
            [data-testid="stMetricValue"] {{
                font-size: 1.55rem;
            }}
            [data-testid="stPlotlyChart"] {{
                overflow-x: auto;
            }}
            [data-testid="stDataFrame"] {{
                max-width: calc(100vw - 1.7rem);
                overflow-x: auto;
            }}
            header [data-testid="stToolbar"] {{
                display: none;
            }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def page_heading(title: str, caption: str) -> None:
    st.title(title)
    st.markdown(f'<div class="page-caption">{caption}</div>', unsafe_allow_html=True)


def dataframe_with_search(
    frame: pd.DataFrame, *, key: str, placeholder: str = "Search", page_size: int = 25
) -> None:
    if frame.empty:
        st.info("No records found.")
        return
    search = st.text_input(placeholder, key=f"{key}_search")
    filtered = frame
    if search:
        mask = frame.astype(str).apply(
            lambda column: column.str.contains(search, case=False, na=False)
        ).any(axis=1)
        filtered = frame[mask]
    pages = max(1, (len(filtered) + page_size - 1) // page_size)
    page = st.number_input(
        "Page", min_value=1, max_value=pages, value=1, key=f"{key}_page"
    )
    start = (int(page) - 1) * page_size
    st.caption(f"{len(filtered):,} matching records · page {page} of {pages}")
    st.dataframe(
        filtered.iloc[start : start + page_size],
        width="stretch",
        hide_index=True,
    )


def _filter_controls(repository: SQLiteRepository, key: str) -> dict[str, object]:
    items = repository.list_items(active_only=True)
    locations = repository.list_locations(active_only=True)
    users = repository.list_users()
    departments = sorted({str(row["department"]) for row in users})
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        start = st.date_input(
            "From", date.today() - timedelta(days=30), key=f"{key}_start"
        )
        end = st.date_input("To", date.today(), key=f"{key}_end")
    with col2:
        employee = st.selectbox(
            "Employee",
            ["All"] + [str(row["employee_id"]) for row in users],
            key=f"{key}_employee",
        )
        department = st.selectbox(
            "Department", ["All"] + departments, key=f"{key}_department"
        )
    with col3:
        sku = st.selectbox(
            "SKU",
            ["All"] + [str(row["sku"]) for row in items],
            key=f"{key}_sku",
        )
    with col4:
        location = st.selectbox(
            "Location",
            ["All"] + [str(row["location_code"]) for row in locations],
            key=f"{key}_location",
        )
    return {
        "start": start,
        "end": end,
        "employee_id": None if employee == "All" else employee,
        "sku": None if sku == "All" else sku,
        "location": None if location == "All" else location,
        "department": None if department == "All" else department,
    }


def render_dashboard(
    repository: SQLiteRepository, dashboards: DashboardService, user: User
) -> None:
    page_heading(
        "Inventory Dashboard",
        "Inventory health, activity, trends, and operational rankings",
    )
    filters = _filter_controls(repository, "dashboard")
    try:
        result = dashboards.executive(
            filters.pop("start"), filters.pop("end"), **filters
        )
    except ValueError as exc:
        st.error(str(exc))
        return

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Current Inventory Value", f"RM {result['inventory_value']:,.2f}")
    col2.metric("Total Items", f"{result['total_items']:,}")
    col3.metric("Low Stock Items", f"{result['low_stock_items']:,}")
    col4.metric("Transactions", f"{result['transactions']:,}")
    if result["transactions"] == 0:
        st.info("No movements match the selected filters.")
        return

    chart1, chart2 = st.columns(2)
    with chart1:
        st.plotly_chart(
            px.line(
                result["daily_trend"],
                x="day",
                y="quantity",
                markers=True,
                title="Daily Movement Trend",
            ),
            width="stretch",
        )
    with chart2:
        st.plotly_chart(
            px.bar(
                result["monthly_trend"],
                x="month",
                y="quantity",
                title="Monthly Movement Trend",
            ),
            width="stretch",
        )
    chart3, chart4 = st.columns(2)
    with chart3:
        st.plotly_chart(
            px.bar(
                result["by_location"],
                x="location",
                y="quantity",
                title="Movement by Location",
            ),
            width="stretch",
        )
    with chart4:
        st.plotly_chart(
            px.bar(
                result["by_department"],
                x="department",
                y="quantity",
                title="Movement by Department",
            ),
            width="stretch",
        )

    left, right = st.columns(2)
    with left:
        st.subheader("Most Active Users")
        st.dataframe(result["most_active_users"], width="stretch", hide_index=True)
        st.subheader("Top 10 Most Issued Items")
        st.dataframe(result["top_issued"], width="stretch", hide_index=True)
    with right:
        st.subheader("Most Frequently Moved SKUs")
        st.dataframe(result["frequent_skus"], width="stretch", hide_index=True)
        st.subheader("Top 10 Least Used Items")
        st.dataframe(result["least_used"], width="stretch", hide_index=True)
    st.subheader("Recent Transactions")
    dataframe_with_search(result["recent"], key="recent_movements")


def render_inventory(repository: SQLiteRepository) -> None:
    page_heading("Current Inventory", "Stock by SKU and warehouse location")
    frame = pd.DataFrame(repository.list_inventory())
    if not frame.empty:
        frame["unit_cost"] = frame["unit_cost_cents"] / 100
        frame = frame.drop(columns=["unit_cost_cents"])
    dataframe_with_search(frame, key="inventory", placeholder="Search inventory")


def render_movement(
    repository: SQLiteRepository, service: MovementService, user: User
) -> None:
    page_heading("Record Movement", "All stock and history changes commit atomically")
    items = repository.list_items(active_only=True)
    locations = repository.list_locations(active_only=True)
    item_map = {
        f"{row['sku']} — {row['item_name']}": str(row["sku"]) for row in items
    }
    location_map = {
        f"{row['location_code']} — {row['location_name']}": str(row["location_code"])
        for row in locations
    }
    allowed_types = ["TAKE", "ADD"]
    if user.role in ("supervisor", "admin"):
        allowed_types.extend(["RETURN", "TRANSFER"])

    movement_type = st.selectbox("Movement type", allowed_types)
    item_label = st.selectbox("SKU", list(item_map))
    quantity = st.number_input("Quantity", min_value=1, step=1)
    from_location = None
    to_location = None
    if movement_type == "TAKE":
        from_location = location_map[st.selectbox("From location", list(location_map))]
    elif movement_type in ("ADD", "RETURN"):
        to_location = location_map[st.selectbox("To location", list(location_map))]
    elif movement_type == "TRANSFER":
        left, right = st.columns(2)
        with left:
            from_location = location_map[
                st.selectbox("From location", list(location_map), key="transfer_from")
            ]
        with right:
            to_location = location_map[
                st.selectbox("To location", list(location_map), key="transfer_to")
            ]
    remarks = st.text_area("Remarks", max_chars=500)
    if st.button("Record movement", type="primary", width="stretch"):
        try:
            result = service.record(
                movement_type=movement_type,
                sku=item_map[item_label],
                quantity=int(quantity),
                from_location=from_location,
                to_location=to_location,
                remarks=remarks,
                actor=user,
            )
            st.success(
                f"Recorded {result.transaction_no}. "
                f"Balance: {result.balance_before:,} → {result.balance_after:,}."
            )
        except (ValidationError, ValueError, PermissionError) as exc:
            st.error(str(exc))

    if can(user, "movement.reverse"):
        st.divider()
        st.subheader("Reverse a transaction")
        with st.form("reversal_form"):
            transaction_no = st.text_input("Original transaction number")
            reason = st.text_area("Reversal reason")
            reverse = st.form_submit_button("Create reversal")
        if reverse:
            try:
                result = service.reverse(transaction_no, reason, user)
                st.success(f"Reversal recorded: {result.transaction_no}")
            except (ValidationError, ValueError, PermissionError) as exc:
                st.error(str(exc))

    st.divider()
    st.subheader("Request stock adjustment")
    st.caption("An administrator must approve before stock is changed.")
    with st.form("adjustment_request"):
        request_item = st.selectbox(
            "Adjustment SKU", list(item_map), key="adjustment_sku"
        )
        request_location = st.selectbox(
            "Adjustment location", list(location_map), key="adjustment_location"
        )
        direction = st.radio(
            "Direction", ["Increase", "Decrease"], horizontal=True
        )
        request_quantity = st.number_input(
            "Adjustment quantity", min_value=1, step=1
        )
        reason = st.text_area("Adjustment reason", max_chars=500)
        submit_request = st.form_submit_button("Submit for approval")
    if submit_request:
        try:
            request_no = service.request_adjustment(
                sku=item_map[request_item],
                location=location_map[request_location],
                direction=direction,
                quantity=int(request_quantity),
                reason=reason,
                actor=user,
            )
            st.success(f"Adjustment request submitted: {request_no}")
        except (ValidationError, ValueError, PermissionError) as exc:
            st.error(str(exc))

    if can(user, "adjustment.approve"):
        st.divider()
        st.subheader("Pending adjustment approvals")
        pending = pd.DataFrame(
            repository.list_adjustment_requests(status="PENDING")
        )
        if pending.empty:
            st.info("No pending adjustment requests.")
        else:
            st.dataframe(pending, width="stretch", hide_index=True)
            selected_request = st.selectbox(
                "Request to review", pending["request_no"].tolist()
            )
            review_remarks = st.text_area("Review remarks")
            approve_col, reject_col = st.columns(2)
            with approve_col:
                approve = st.button(
                    "Approve adjustment", type="primary", width="stretch"
                )
            with reject_col:
                reject = st.button("Reject adjustment", width="stretch")
            if approve or reject:
                try:
                    result = service.review_adjustment(
                        selected_request,
                        approve=approve,
                        remarks=review_remarks,
                        actor=user,
                    )
                    if result:
                        st.success(
                            f"Approved and recorded {result.transaction_no}."
                        )
                    else:
                        st.success("Adjustment request rejected.")
                    st.rerun()
                except (ValidationError, ValueError, PermissionError) as exc:
                    st.error(str(exc))


def render_master(
    repository: SQLiteRepository, service: MasterDataService, user: User
) -> None:
    page_heading("Administration", "Manage users, SKUs, and locations without hard deletion")
    users_tab, items_tab, locations_tab = st.tabs(["Users", "SKUs", "Locations"])
    with users_tab:
        with st.form("create_user"):
            employee_id = st.text_input("Employee ID")
            full_name = st.text_input("Full name")
            department = st.text_input("Department")
            role = st.selectbox("Role", ["user", "supervisor", "admin"])
            password = st.text_input("Temporary password", type="password")
            submitted = st.form_submit_button("Create user")
        if submitted:
            try:
                service.create_user(
                    employee_id=employee_id,
                    full_name=full_name,
                    department=department,
                    role=role,
                    password=password,
                    actor=user,
                )
                st.success("User created.")
            except (ValidationError, ValueError, sqlite3.IntegrityError) as exc:
                st.error("Employee ID already exists." if isinstance(exc, sqlite3.IntegrityError) else str(exc))
        users = pd.DataFrame(repository.list_users())
        dataframe_with_search(users, key="admin_users")
        if not users.empty:
            selected_user = st.selectbox("Account action", users["employee_id"])
            action_col, reset_col = st.columns(2)
            with action_col:
                active = bool(
                    users.loc[users["employee_id"] == selected_user, "is_active"].iloc[0]
                )
                if st.button("Deactivate" if active else "Activate", width="stretch"):
                    try:
                        service.set_user_active(selected_user, not active, user)
                        st.success("Account status updated.")
                        st.rerun()
                    except ValueError as exc:
                        st.error(str(exc))
            with reset_col:
                reset_password = st.text_input(
                    "New temporary password", type="password", key="reset_password"
                )
                if st.button("Reset password", width="stretch"):
                    try:
                        service.reset_password(selected_user, reset_password, user)
                        st.success("Password reset and change-on-login flag applied.")
                    except (ValidationError, ValueError) as exc:
                        st.error(str(exc))

    with items_tab:
        with st.form("save_item"):
            sku = st.text_input("SKU")
            item_name = st.text_input("Item name")
            category = st.text_input("Category")
            uom = st.text_input("Unit of measure", value="EA")
            unit_cost = st.number_input("Unit cost (RM)", min_value=0.0, step=0.01)
            minimum = st.number_input("Minimum stock", min_value=0, step=1)
            save_item = st.form_submit_button("Create or update SKU")
        if save_item:
            try:
                service.save_item(
                    sku=sku,
                    item_name=item_name,
                    category=category,
                    unit_of_measure=uom,
                    unit_cost=unit_cost,
                    minimum_stock=int(minimum),
                    actor=user,
                )
                st.success("SKU saved.")
            except (ValidationError, ValueError) as exc:
                st.error(str(exc))
        items = pd.DataFrame(repository.list_items())
        dataframe_with_search(items, key="admin_items")
        if not items.empty:
            selected_item = st.selectbox("SKU status action", items["sku"])
            current = bool(
                items.loc[items["sku"] == selected_item, "is_active"].iloc[0]
            )
            if st.button("Deactivate SKU" if current else "Activate SKU"):
                service.set_item_active(selected_item, not current, user)
                st.rerun()

    with locations_tab:
        with st.form("save_location"):
            code = st.text_input("Location code")
            name = st.text_input("Location name")
            save_location = st.form_submit_button("Create or update location")
        if save_location:
            try:
                service.save_location(code=code, name=name, actor=user)
                st.success("Location saved.")
            except (ValidationError, ValueError, sqlite3.IntegrityError) as exc:
                st.error(str(exc))
        locations = pd.DataFrame(repository.list_locations())
        dataframe_with_search(locations, key="admin_locations")
        if not locations.empty:
            selected_location = st.selectbox(
                "Location status action", locations["location_code"]
            )
            current = bool(
                locations.loc[
                    locations["location_code"] == selected_location, "is_active"
                ].iloc[0]
            )
            if st.button("Deactivate location" if current else "Activate location"):
                service.set_location_active(selected_location, not current, user)
                st.rerun()


def render_reports(
    repository: SQLiteRepository, report_service: ReportService
) -> None:
    page_heading("Monthly Report", "Filter, inspect, and download movement history")
    selected_month = st.date_input("Select month", date.today().replace(day=1))
    employee = st.selectbox(
        "Employee filter",
        ["All"] + [str(row["employee_id"]) for row in repository.list_users()],
    )
    report = report_service.monthly_report(
        selected_month.year,
        selected_month.month,
        employee_id=None if employee == "All" else employee,
    )
    dataframe_with_search(report, key="monthly_report")
    st.download_button(
        "Download Excel",
        data=report_service.to_excel(report),
        file_name=f"inventory_movement_{selected_month:%Y_%m}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
        width="stretch",
    )


def render_audit(repository: SQLiteRepository) -> None:
    page_heading("Audit Trail", "Login, master-data, movement, and password events")
    dataframe_with_search(
        pd.DataFrame(repository.list_audit_events()), key="audit_events"
    )


def render_profile(auth: AuthenticationService, user: User) -> None:
    page_heading("My Profile", "Review your assigned identity and secure your password")
    col1, col2, col3 = st.columns(3)
    col1.metric("Employee ID", user.employee_id)
    col2.metric("Department", user.department)
    col3.metric("Role", user.role.title())
    with st.form("change_password"):
        current = st.text_input("Current password", type="password")
        new = st.text_input("New password", type="password")
        confirm = st.text_input("Confirm new password", type="password")
        change = st.form_submit_button("Change password")
    if change:
        if new != confirm:
            st.error("New passwords do not match.")
        else:
            try:
                auth.change_password(user, current, new)
                st.success("Password changed successfully.")
            except (ValidationError, ValueError) as exc:
                st.error(str(exc))
