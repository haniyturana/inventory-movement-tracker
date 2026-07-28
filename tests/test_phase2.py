"""Phase 2 authentication and authorization tests."""

from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest

from tests.test_support import TEST_PASSWORD

from inventory_tracker.database.sqlite_repository import SQLiteRepository
from inventory_tracker.services.auth_service import (
    AuthenticationService,
    SESSION_TIMEOUT,
)
from inventory_tracker.services.permissions import can


class AuthenticationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.repository = SQLiteRepository(
            Path(self.temporary_directory.name) / "inventory.db"
        )
        self.repository.initialize()
        self.service = AuthenticationService(self.repository)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_valid_and_invalid_login_are_audited(self) -> None:
        valid = self.service.authenticate(" emp0001 ", TEST_PASSWORD)
        invalid = self.service.authenticate("EMP0001", "wrong-password")
        self.assertIsNotNone(valid.user)
        self.assertEqual("admin", valid.user.role)
        self.assertIsNone(invalid.user)

        with closing(sqlite3.connect(self.repository.database_path)) as connection:
            history = connection.execute(
                "SELECT was_successful FROM login_history ORDER BY login_id"
            ).fetchall()
            audits = connection.execute(
                "SELECT COUNT(*) FROM audit_events WHERE event_type = 'LOGIN_ATTEMPT'"
            ).fetchone()[0]
        self.assertEqual([(1,), (0,)], history)
        self.assertEqual(2, audits)

    def test_inactive_user_cannot_login(self) -> None:
        with self.repository.transaction() as connection:
            connection.execute(
                "UPDATE users SET is_active = 0 WHERE employee_id = 'EMP0005'"
            )
        self.assertIsNone(
            self.service.authenticate("EMP0005", TEST_PASSWORD).user
        )

    def test_role_permissions(self) -> None:
        admin = self.service.authenticate("EMP0001", TEST_PASSWORD).user
        supervisor = self.service.authenticate("EMP0002", TEST_PASSWORD).user
        user = self.service.authenticate("EMP0005", TEST_PASSWORD).user
        self.assertTrue(can(admin, "inventory.manage"))
        self.assertFalse(can(supervisor, "inventory.manage"))
        self.assertTrue(can(supervisor, "warehouse_dashboard.read"))
        self.assertFalse(can(user, "reports.read"))

    def test_session_timeout_boundary(self) -> None:
        now = datetime.now(timezone.utc)
        self.assertFalse(
            self.service.session_expired(now - SESSION_TIMEOUT, now)
        )
        self.assertTrue(
            self.service.session_expired(now - SESSION_TIMEOUT - timedelta(seconds=1), now)
        )


if __name__ == "__main__":
    unittest.main()
