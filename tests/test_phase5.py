"""Phase 5 dashboard analytics tests."""

from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest

from tests.test_support import TEST_PASSWORD

from inventory_tracker.database.sqlite_repository import SQLiteRepository
from inventory_tracker.services.dashboard_service import DashboardService


class DashboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.repository = SQLiteRepository(
            Path(self.temporary_directory.name) / "inventory.db"
        )
        self.repository.initialize()
        self.service = DashboardService(self.repository)
        self.end = date.today()
        self.start = self.end - timedelta(days=200)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_executive_dashboard_contains_all_requested_views(self) -> None:
        result = self.service.executive(self.start, self.end)
        expected = {
            "inventory_value",
            "total_items",
            "low_stock_items",
            "transactions",
            "most_active_users",
            "frequent_skus",
            "daily_trend",
            "monthly_trend",
            "by_location",
            "by_department",
            "top_issued",
            "least_used",
            "recent",
        }
        self.assertEqual(expected, set(result))
        self.assertEqual(100, result["total_items"])
        self.assertEqual(2_000, result["transactions"])
        self.assertGreater(result["inventory_value"], 0)
        self.assertLessEqual(len(result["top_issued"]), 10)
        self.assertLessEqual(len(result["least_used"]), 10)

    def test_supervisor_filters_are_applied(self) -> None:
        frame = self.service.movements(
            self.start,
            self.end,
            employee_id="EMP0005",
            sku="SKU-0001",
            location="WH-A",
            department="Production",
        )
        if not frame.empty:
            self.assertEqual({"EMP0005"}, set(frame["employee_id"]))
            self.assertEqual({"SKU-0001"}, set(frame["sku"]))
            self.assertEqual({"Production"}, set(frame["department"]))
            self.assertTrue(
                (
                    (frame["from_location"] == "WH-A")
                    | (frame["to_location"] == "WH-A")
                ).all()
            )

    def test_user_dashboard_is_scoped_to_employee(self) -> None:
        result = self.service.user_dashboard("EMP0005", self.start, self.end)
        self.assertFalse(result["transactions"].empty)
        self.assertEqual(
            {"EMP0005"}, set(result["transactions"]["employee_id"])
        )
        self.assertGreaterEqual(result["total_taken"], 0)

    def test_invalid_date_range_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "Start date"):
            self.service.movements(self.end, self.start)


if __name__ == "__main__":
    unittest.main()
