"""End-to-end Streamlit navigation smoke tests."""

import os
from pathlib import Path
import tempfile
import unittest

from tests.test_support import TEST_PASSWORD

from streamlit.testing.v1 import AppTest
from inventory_tracker.config import settings


class StreamlitRoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary_directory = tempfile.TemporaryDirectory()
        cls.original_database_path = settings.database_path
        test_path = Path(cls.temporary_directory.name) / "ui_inventory.db"
        os.environ["INVENTORY_DB_PATH"] = str(test_path)
        object.__setattr__(settings, "database_path", test_path)

    @classmethod
    def tearDownClass(cls) -> None:
        object.__setattr__(settings, "database_path", cls.original_database_path)
        os.environ.pop("INVENTORY_DB_PATH", None)
        cls.temporary_directory.cleanup()

    def login(self, employee_id: str) -> AppTest:
        app = AppTest.from_file("app.py").run(timeout=30)
        app.text_input[0].input(employee_id)
        app.text_input[1].input(TEST_PASSWORD)
        app.button[0].click()
        app.run(timeout=30)
        self.assertFalse(app.exception)
        return app

    def assert_pages(self, employee_id: str, expected: list[str]) -> None:
        app = self.login(employee_id)
        self.assertEqual(expected, list(app.radio[0].options))
        for page in expected:
            app = self.login(employee_id)
            app.radio[0].set_value(page)
            app.run(timeout=30)
            self.assertFalse(app.exception, f"{employee_id} failed on {page}")

    def test_admin_pages(self) -> None:
        self.assert_pages(
            "EMP0001",
            [
                "Dashboard",
                "Record Movement",
                "Current Inventory",
                "Monthly Report",
                "Administration",
                "Audit Trail",
                "My Profile",
            ],
        )

    def test_supervisor_pages(self) -> None:
        self.assert_pages(
            "EMP0002",
            [
                "Dashboard",
                "Record Movement",
                "Current Inventory",
                "Monthly Report",
                "My Profile",
            ],
        )

    def test_user_pages(self) -> None:
        self.assert_pages(
            "EMP0005",
            ["Dashboard", "Record Movement", "Current Inventory", "My Profile"],
        )


if __name__ == "__main__":
    unittest.main()
