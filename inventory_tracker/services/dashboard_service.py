"""Dashboard projections and analytics."""

from datetime import date, timedelta

import pandas as pd

from inventory_tracker.database.sqlite_repository import SQLiteRepository


class DashboardService:
    """Build role-oriented analytics from repository records."""

    def __init__(self, repository: SQLiteRepository) -> None:
        self.repository = repository

    def movements(
        self,
        start_date: date,
        end_date: date,
        *,
        employee_id: str | None = None,
        sku: str | None = None,
        location: str | None = None,
        department: str | None = None,
    ) -> pd.DataFrame:
        if start_date > end_date:
            raise ValueError("Start date cannot be after end date.")
        records = self.repository.query_movements(
            start_date=start_date.isoformat(),
            end_exclusive=(end_date + timedelta(days=1)).isoformat(),
            employee_id=employee_id,
            sku=sku,
            location=location,
            department=department,
        )
        frame = pd.DataFrame(records)
        if not frame.empty:
            frame["occurred_at_utc"] = pd.to_datetime(
                frame["occurred_at_utc"], utc=True
            )
        return frame

    def executive(
        self,
        start_date: date,
        end_date: date,
        **filters: str | None,
    ) -> dict[str, object]:
        frame = self.movements(start_date, end_date, **filters)
        inventory = pd.DataFrame(self.repository.inventory_summary())
        issued = frame[frame["movement_type"] == "TAKE"] if not frame.empty else frame

        if frame.empty:
            empty = pd.DataFrame()
            return {
                "inventory_value": float(inventory["inventory_value"].sum()),
                "total_items": int(len(inventory)),
                "low_stock_items": int(inventory["is_low_stock"].sum()),
                "transactions": 0,
                "most_active_users": empty,
                "frequent_skus": empty,
                "daily_trend": empty,
                "monthly_trend": empty,
                "by_location": empty,
                "by_department": empty,
                "top_issued": empty,
                "least_used": empty,
                "recent": empty,
            }

        frame = frame.copy()
        frame["day"] = frame["occurred_at_utc"].dt.date
        frame["month"] = frame["occurred_at_utc"].dt.strftime("%Y-%m")
        frame["location"] = frame["from_location"].fillna(frame["to_location"])
        by_sku = (
            frame.groupby(["sku", "item_name"], as_index=False)["quantity"]
            .sum()
            .sort_values("quantity", ascending=False)
        )
        return {
            "inventory_value": float(inventory["inventory_value"].sum()),
            "total_items": int(len(inventory)),
            "low_stock_items": int(inventory["is_low_stock"].sum()),
            "transactions": int(len(frame)),
            "most_active_users": (
                frame.groupby(["employee_id", "full_name"], as_index=False)
                .agg(transactions=("transaction_no", "count"), quantity=("quantity", "sum"))
                .sort_values("transactions", ascending=False)
                .head(10)
            ),
            "frequent_skus": by_sku.head(10),
            "daily_trend": frame.groupby("day", as_index=False)["quantity"].sum(),
            "monthly_trend": frame.groupby("month", as_index=False)["quantity"].sum(),
            "by_location": (
                frame.groupby("location", as_index=False)["quantity"]
                .sum()
                .sort_values("quantity", ascending=False)
            ),
            "by_department": (
                frame.groupby("department", as_index=False)["quantity"]
                .sum()
                .sort_values("quantity", ascending=False)
            ),
            "top_issued": (
                issued.groupby(["sku", "item_name"], as_index=False)["quantity"]
                .sum()
                .sort_values("quantity", ascending=False)
                .head(10)
            ),
            "least_used": by_sku.sort_values("quantity", ascending=True).head(10),
            "recent": frame.sort_values("occurred_at_utc", ascending=False).head(20),
        }

    def user_dashboard(
        self, employee_id: str, start_date: date, end_date: date
    ) -> dict[str, object]:
        frame = self.movements(
            start_date, end_date, employee_id=employee_id
        )
        taken = frame[frame["movement_type"] == "TAKE"] if not frame.empty else frame
        if frame.empty:
            return {
                "transactions": frame,
                "items_taken": frame,
                "monthly_summary": frame,
                "total_taken": 0,
            }
        monthly = frame.copy()
        monthly["month"] = monthly["occurred_at_utc"].dt.strftime("%Y-%m")
        return {
            "transactions": frame.sort_values("occurred_at_utc", ascending=False),
            "items_taken": (
                taken.groupby(["sku", "item_name"], as_index=False)["quantity"]
                .sum()
                .sort_values("quantity", ascending=False)
            ),
            "monthly_summary": (
                monthly.groupby(["month", "movement_type"], as_index=False)["quantity"]
                .sum()
            ),
            "total_taken": int(taken["quantity"].sum()),
        }
