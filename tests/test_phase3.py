"""Phase 3 master-data tests."""

from pathlib import Path
import tempfile
import unittest

from tests.test_support import TEST_PASSWORD

from inventory_tracker.database.sqlite_repository import SQLiteRepository
from inventory_tracker.services.auth_service import AuthenticationService
from inventory_tracker.services.master_service import MasterDataService
from inventory_tracker.validation import ValidationError


class MasterDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.repository = SQLiteRepository(
            Path(self.temporary_directory.name) / "inventory.db"
        )
        self.repository.initialize()
        self.admin = AuthenticationService(self.repository).authenticate(
            "EMP0001", TEST_PASSWORD
        ).user
        self.service = MasterDataService(self.repository)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_item_create_update_and_soft_deactivate(self) -> None:
        self.service.save_item(
            sku=" test-001 ",
            item_name="Test Component",
            category="Parts",
            unit_of_measure="ea",
            unit_cost="12.345",
            minimum_stock=10,
            actor=self.admin,
        )
        item = next(
            row for row in self.repository.list_items() if row["sku"] == "TEST-001"
        )
        self.assertEqual(1_235, item["unit_cost_cents"])
        self.service.save_item(
            sku="TEST-001",
            item_name="Updated Component",
            category="Parts",
            unit_of_measure="EA",
            unit_cost="10.00",
            minimum_stock=5,
            actor=self.admin,
        )
        self.service.set_item_active("TEST-001", False, self.admin)
        updated = next(
            row for row in self.repository.list_items() if row["sku"] == "TEST-001"
        )
        self.assertEqual("Updated Component", updated["item_name"])
        self.assertEqual(0, updated["is_active"])

    def test_location_create_update_and_soft_deactivate(self) -> None:
        self.service.save_location(
            code=" rack-99 ", name="Overflow Rack", actor=self.admin
        )
        self.service.save_location(
            code="RACK-99", name="Overflow Rack Updated", actor=self.admin
        )
        self.service.set_location_active("RACK-99", False, self.admin)
        location = next(
            row
            for row in self.repository.list_locations()
            if row["location_code"] == "RACK-99"
        )
        self.assertEqual("Overflow Rack Updated", location["location_name"])
        self.assertEqual(0, location["is_active"])

    def test_user_create_password_reset_and_deactivate(self) -> None:
        self.service.create_user(
            employee_id="EMP9999",
            full_name="Test Employee",
            department="Warehouse",
            role="user",
            password="Initial@123",
            actor=self.admin,
        )
        authenticated = AuthenticationService(self.repository).authenticate(
            "EMP9999", "Initial@123"
        )
        self.assertIsNotNone(authenticated.user)
        self.service.reset_password("EMP9999", "Changed@123", self.admin)
        self.assertIsNotNone(
            AuthenticationService(self.repository)
            .authenticate("EMP9999", "Changed@123")
            .user
        )
        self.service.set_user_active("EMP9999", False, self.admin)
        self.assertIsNone(
            AuthenticationService(self.repository)
            .authenticate("EMP9999", "Changed@123")
            .user
        )

    def test_validation_rejects_bad_inputs(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.save_item(
                sku="!",
                item_name="",
                category="Parts",
                unit_of_measure="EA",
                unit_cost="-1",
                minimum_stock=-1,
                actor=self.admin,
            )
        with self.assertRaises(ValidationError):
            self.service.create_user(
                employee_id="EMP9998",
                full_name="Test",
                department="Warehouse",
                role="user",
                password="weak",
                actor=self.admin,
            )


if __name__ == "__main__":
    unittest.main()
