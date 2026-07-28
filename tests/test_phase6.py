"""Phase 6 monthly report and Excel tests."""

from datetime import date
from io import BytesIO
from pathlib import Path
import tempfile
import unittest

from tests.test_support import TEST_PASSWORD

from openpyxl import load_workbook

from inventory_tracker.database.sqlite_repository import SQLiteRepository
from inventory_tracker.services.dashboard_service import DashboardService
from inventory_tracker.services.report_service import REPORT_COLUMNS, ReportService


class ReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        repository = SQLiteRepository(
            Path(self.temporary_directory.name) / "inventory.db"
        )
        repository.initialize()
        self.service = ReportService(DashboardService(repository))

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_monthly_report_has_exact_columns_and_month(self) -> None:
        today = date.today()
        report = self.service.monthly_report(today.year, today.month)
        self.assertEqual(REPORT_COLUMNS, tuple(report.columns))
        self.assertFalse(report.empty)
        self.assertTrue(
            report["Date (UTC)"].str.startswith(f"{today:%Y-%m}").all()
        )

    def test_monthly_report_filters_employee(self) -> None:
        today = date.today()
        report = self.service.monthly_report(
            today.year, today.month, employee_id="EMP0005"
        )
        if not report.empty:
            self.assertEqual({"EMP0005"}, set(report["Employee ID"]))

    def test_excel_workbook_is_formatted_and_complete(self) -> None:
        today = date.today()
        report = self.service.monthly_report(today.year, today.month)
        content = self.service.to_excel(report)
        self.assertTrue(content.startswith(b"PK"))
        workbook = load_workbook(BytesIO(content))
        worksheet = workbook["Movement Report"]
        self.assertEqual("A2", worksheet.freeze_panes)
        self.assertEqual(list(REPORT_COLUMNS), [cell.value for cell in worksheet[1]])
        self.assertEqual(len(report) + 1, worksheet.max_row)

    def test_invalid_month_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Month"):
            self.service.monthly_report(2026, 13)


if __name__ == "__main__":
    unittest.main()
