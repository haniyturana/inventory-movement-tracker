"""Monthly movement report and Excel export."""

from datetime import date
from io import BytesIO

from openpyxl.styles import Alignment, Font, PatternFill
import pandas as pd

from inventory_tracker.services.dashboard_service import DashboardService


REPORT_COLUMNS = (
    "Transaction Number",
    "Date (UTC)",
    "Time (UTC)",
    "Employee ID",
    "Employee Name",
    "Department",
    "Movement Type",
    "SKU",
    "Item Name",
    "Quantity",
    "From Location",
    "To Location",
    "Balance Before",
    "Balance After",
    "Remarks",
    "Reversal Of Movement ID",
    "Created By",
    "Created Date (UTC)",
)


class ReportService:
    """Build report projections independently of Streamlit."""

    def __init__(self, dashboards: DashboardService) -> None:
        self.dashboards = dashboards

    def monthly_report(
        self,
        year: int,
        month: int,
        **filters: str | None,
    ) -> pd.DataFrame:
        if not 1 <= month <= 12:
            raise ValueError("Month must be between 1 and 12.")
        start = date(year, month, 1)
        end = (
            date(year + 1, 1, 1)
            if month == 12
            else date(year, month + 1, 1)
        )
        source = self.dashboards.movements(
            start, end - pd.Timedelta(days=1), **filters
        )
        if source.empty:
            return pd.DataFrame(columns=REPORT_COLUMNS)
        occurred = source["occurred_at_utc"]
        created = pd.to_datetime(source["created_at_utc"], utc=True)
        result = pd.DataFrame(
            {
                "Transaction Number": source["transaction_no"],
                "Date (UTC)": occurred.dt.strftime("%Y-%m-%d"),
                "Time (UTC)": occurred.dt.strftime("%H:%M:%S"),
                "Employee ID": source["employee_id"],
                "Employee Name": source["full_name"],
                "Department": source["department"],
                "Movement Type": source["movement_type"],
                "SKU": source["sku"],
                "Item Name": source["item_name"],
                "Quantity": source["quantity"],
                "From Location": source["from_location"],
                "To Location": source["to_location"],
                "Balance Before": source["balance_before"],
                "Balance After": source["balance_after"],
                "Remarks": source["remarks"],
                "Reversal Of Movement ID": source["reversal_of_movement_id"],
                "Created By": source["created_by"],
                "Created Date (UTC)": created.dt.strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
        return result.loc[:, REPORT_COLUMNS]

    @staticmethod
    def to_excel(report: pd.DataFrame) -> bytes:
        output = BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            report.to_excel(writer, index=False, sheet_name="Movement Report")
            worksheet = writer.book["Movement Report"]
            worksheet.freeze_panes = "A2"
            worksheet.auto_filter.ref = worksheet.dimensions
            header_fill = PatternFill("solid", fgColor="1E3A5F")
            for cell in worksheet[1]:
                cell.fill = header_fill
                cell.font = Font(color="FFFFFF", bold=True)
                cell.alignment = Alignment(horizontal="center")
            for column_cells in worksheet.columns:
                width = min(
                    max(
                        12,
                        max(
                            len(str(cell.value)) if cell.value is not None else 0
                            for cell in column_cells
                        )
                        + 2,
                    ),
                    40,
                )
                worksheet.column_dimensions[
                    column_cells[0].column_letter
                ].width = width
        return output.getvalue()
