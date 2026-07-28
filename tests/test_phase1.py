"""Phase 1 database and startup tests."""

from pathlib import Path
from contextlib import closing
import sqlite3
import tempfile
import unittest

from tests.test_support import TEST_PASSWORD

from inventory_tracker.database.sqlite_repository import SQLiteRepository


class PhaseOneDatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "inventory.db"
        self.repository = SQLiteRepository(database_path)
        self.repository.initialize()

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_seed_counts_and_idempotent_initialization(self) -> None:
        self.assertEqual(
            (30, 100, 5, 2_000),
            tuple(self.repository.get_system_summary().__dict__.values())
            if hasattr(self.repository.get_system_summary(), "__dict__")
            else (
                self.repository.get_system_summary().users,
                self.repository.get_system_summary().items,
                self.repository.get_system_summary().locations,
                self.repository.get_system_summary().movements,
            ),
        )
        self.repository.initialize()
        self.assertEqual(2_000, self.repository.get_system_summary().movements)

    def test_referential_and_inventory_integrity(self) -> None:
        with closing(sqlite3.connect(self.repository.database_path)) as connection:
            self.assertEqual([], connection.execute("PRAGMA foreign_key_check").fetchall())
            self.assertEqual(
                0,
                connection.execute(
                    "SELECT COUNT(*) FROM inventory_balances WHERE quantity < 0"
                ).fetchone()[0],
            )
            self.assertEqual(
                0,
                connection.execute(
                    """
                    SELECT COUNT(*) - COUNT(DISTINCT transaction_no)
                    FROM inventory_movements
                    """
                ).fetchone()[0],
            )
            self.assertEqual(
                0,
                connection.execute(
                    """
                    SELECT COUNT(*) FROM inventory_movements
                    WHERE occurred_at_utc NOT LIKE '%+00:00'
                    """
                ).fetchone()[0],
            )

    def test_movement_history_cannot_be_updated_or_deleted(self) -> None:
        with closing(sqlite3.connect(self.repository.database_path)) as connection:
            movement_id = connection.execute(
                "SELECT movement_id FROM inventory_movements LIMIT 1"
            ).fetchone()[0]
            with self.assertRaisesRegex(sqlite3.IntegrityError, "immutable"):
                connection.execute(
                    "UPDATE inventory_movements SET remarks = ? WHERE movement_id = ?",
                    ("changed", movement_id),
                )
            with self.assertRaisesRegex(sqlite3.IntegrityError, "cannot be deleted"):
                connection.execute(
                    "DELETE FROM inventory_movements WHERE movement_id = ?",
                    (movement_id,),
                )


if __name__ == "__main__":
    unittest.main()
