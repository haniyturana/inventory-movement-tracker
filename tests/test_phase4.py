"""Phase 4 transactional inventory movement tests."""

from pathlib import Path
import tempfile
import unittest

from tests.test_support import TEST_PASSWORD

from inventory_tracker.database.sqlite_repository import SQLiteRepository
from inventory_tracker.services.auth_service import AuthenticationService
from inventory_tracker.services.movement_service import MovementService
from inventory_tracker.validation import ValidationError


class MovementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.repository = SQLiteRepository(
            Path(self.temporary_directory.name) / "inventory.db"
        )
        self.repository.initialize()
        auth = AuthenticationService(self.repository)
        self.admin = auth.authenticate("EMP0001", TEST_PASSWORD).user
        self.user = auth.authenticate("EMP0005", TEST_PASSWORD).user
        self.service = MovementService(self.repository)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def balance(self, sku: str, location: str) -> int:
        return next(
            row["quantity"]
            for row in self.repository.list_inventory()
            if row["sku"] == sku and row["location_code"] == location
        )

    def test_take_add_return_and_transfer_update_stock(self) -> None:
        before_a = self.balance("SKU-0001", "WH-A")
        before_b = self.balance("SKU-0001", "WH-B")
        take = self.service.record(
            movement_type="TAKE",
            sku="SKU-0001",
            quantity=5,
            from_location="WH-A",
            to_location=None,
            remarks="Issued to maintenance",
            actor=self.user,
        )
        self.assertEqual(before_a - 5, self.balance("SKU-0001", "WH-A"))
        self.assertTrue(take.transaction_no.startswith("MOV-"))

        self.service.record(
            movement_type="RETURN",
            sku="SKU-0001",
            quantity=2,
            from_location=None,
            to_location="WH-A",
            remarks="Unused items returned",
            actor=self.user,
        )
        self.assertEqual(before_a - 3, self.balance("SKU-0001", "WH-A"))

        self.service.record(
            movement_type="TRANSFER",
            sku="SKU-0001",
            quantity=4,
            from_location="WH-A",
            to_location="WH-B",
            remarks="Warehouse replenishment",
            actor=self.user,
        )
        self.assertEqual(before_a - 7, self.balance("SKU-0001", "WH-A"))
        self.assertEqual(before_b + 4, self.balance("SKU-0001", "WH-B"))

    def test_negative_inventory_rolls_back_entire_transaction(self) -> None:
        before = self.balance("SKU-0002", "WH-A")
        movement_count = self.repository.get_system_summary().movements
        with self.assertRaisesRegex(ValueError, "Insufficient stock"):
            self.service.record(
                movement_type="TAKE",
                sku="SKU-0002",
                quantity=before + 1,
                from_location="WH-A",
                to_location=None,
                remarks="Should fail",
                actor=self.user,
            )
        self.assertEqual(before, self.balance("SKU-0002", "WH-A"))
        self.assertEqual(
            movement_count, self.repository.get_system_summary().movements
        )

    def test_adjustment_requires_admin_approval(self) -> None:
        with self.assertRaises(PermissionError):
            self.service.record(
                movement_type="ADJUSTMENT",
                sku="SKU-0003",
                quantity=3,
                from_location=None,
                to_location="WH-A",
                remarks="Cycle count increase",
                actor=self.admin,
            )
        before = self.balance("SKU-0003", "WH-A")
        request_no = self.service.request_adjustment(
            sku="SKU-0003",
            location="WH-A",
            direction="INCREASE",
            quantity=3,
            reason="Cycle count increase",
            actor=self.user,
        )
        self.assertEqual(before, self.balance("SKU-0003", "WH-A"))
        result = self.service.review_adjustment(
            request_no,
            approve=True,
            remarks="Count evidence checked",
            actor=self.admin,
        )
        self.assertIsNotNone(result)
        self.assertEqual(before + 3, self.balance("SKU-0003", "WH-A"))

    def test_reversal_restores_stock_and_cannot_repeat(self) -> None:
        before = self.balance("SKU-0004", "WH-A")
        original = self.service.record(
            movement_type="TAKE",
            sku="SKU-0004",
            quantity=7,
            from_location="WH-A",
            to_location=None,
            remarks="Issue later corrected",
            actor=self.user,
        )
        reversal = self.service.reverse(
            original.transaction_no, "Incorrect issue quantity", self.admin
        )
        self.assertTrue(reversal.transaction_no.startswith("REV-"))
        self.assertEqual(before, self.balance("SKU-0004", "WH-A"))
        with self.assertRaisesRegex(ValueError, "already been reversed"):
            self.service.reverse(
                original.transaction_no, "Duplicate attempt", self.admin
            )

    def test_validation_rejects_invalid_transfer(self) -> None:
        with self.assertRaises(ValidationError):
            self.service.record(
                movement_type="TRANSFER",
                sku="SKU-0001",
                quantity=1,
                from_location="WH-A",
                to_location="WH-A",
                remarks="Invalid",
                actor=self.user,
            )


if __name__ == "__main__":
    unittest.main()
