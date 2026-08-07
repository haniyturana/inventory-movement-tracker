"""Streamlit entry point for the Inventory Movement Tracker."""

from datetime import datetime, timezone

import streamlit as st

from inventory_tracker.config import settings
from inventory_tracker.database.sqlite_repository import SQLiteRepository
from inventory_tracker.services.auth_service import AuthenticationService
from inventory_tracker.services.dashboard_service import DashboardService
from inventory_tracker.services.master_service import MasterDataService
from inventory_tracker.services.movement_service import MovementService
from inventory_tracker.services.permissions import can
from inventory_tracker.services.report_service import ReportService
from inventory_tracker.ui.pages import (
    apply_theme,
    render_audit,
    render_dashboard,
    render_inventory,
    render_master,
    render_movement,
    render_profile,
    render_reports,
)


st.set_page_config(
    page_title=settings.app_name,
    page_icon="📦",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource
def get_repository() -> SQLiteRepository:
    repository = SQLiteRepository(
        settings.database_path, seed_password=settings.seed_password
    )
    repository.initialize()
    return repository


repository = get_repository()
auth_service = AuthenticationService(repository)
dashboard_service = DashboardService(repository)
master_service = MasterDataService(repository)
movement_service = MovementService(repository)
report_service = ReportService(dashboard_service)


def logout(message: str | None = None) -> None:
    st.session_state.clear()
    if message:
        st.session_state["logout_message"] = message
    st.rerun()


def require_login() -> None:
    user = st.session_state.get("user")
    last_activity = st.session_state.get("last_activity")
    if user and last_activity and auth_service.session_expired(last_activity):
        logout("Your session expired after 30 minutes of inactivity.")

    if not user:
        apply_theme(st.session_state.get("theme", "Light"))
        left, center, right = st.columns([1, 1.25, 1])
        with center:
            st.title("📦 Inventory Tracker")
            st.caption("Warehouse inventory, anywhere.")
            if message := st.session_state.pop("logout_message", None):
                st.warning(message)
            with st.form("login_form"):
                employee_id = st.text_input("Employee ID", max_chars=20)
                password = st.text_input("Password", type="password", max_chars=128)
                submitted = st.form_submit_button(
                    "Sign in", type="primary", width="stretch"
                )
            if submitted:
                result = auth_service.authenticate(employee_id, password)
                if result.user:
                    st.session_state["user"] = result.user
                    st.session_state["last_activity"] = result.authenticated_at
                    st.rerun()
                st.error(result.message)
        st.stop()
    st.session_state["last_activity"] = datetime.now(timezone.utc)


require_login()
user = st.session_state["user"]

with st.sidebar:
    st.markdown("## 📦 InvTracker")
    st.caption("Inventory Movement & Approval System")
    st.divider()
    st.markdown(f"**{user.full_name}**")
    st.caption(f"{user.employee_id} · {user.role.title()} · {user.department}")
    if user.must_change_password:
        st.warning("Temporary password: change it in My Profile.")

    pages = ["Dashboard", "Record Movement", "Current Inventory"]
    if can(user, "reports.read"):
        pages.append("Monthly Report")
    if can(user, "inventory.manage"):
        pages.extend(["Administration", "Audit Trail"])
    pages.append("My Profile")
    page = st.radio("Navigation", pages, label_visibility="collapsed")
    st.divider()
    theme = st.radio(
        "Theme",
        ["Light", "Dark"],
        horizontal=True,
        key="theme",
    )
    if st.button("Sign out", width="stretch"):
        logout()

apply_theme(theme)

if page == "Dashboard":
    render_dashboard(repository, dashboard_service, user)
elif page == "Record Movement":
    render_movement(repository, movement_service, user)
elif page == "Current Inventory":
    render_inventory(repository)
elif page == "Monthly Report":
    render_reports(repository, report_service)
elif page == "Administration":
    render_master(repository, master_service, user)
elif page == "Audit Trail":
    render_audit(repository)
elif page == "My Profile":
    render_profile(auth_service, user)
