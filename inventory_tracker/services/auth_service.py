"""Authentication and session business rules."""

from datetime import datetime, timedelta, timezone
import re

from passlib.hash import bcrypt

from inventory_tracker.database.sqlite_repository import SQLiteRepository
from inventory_tracker.models import AuthResult, User


SESSION_TIMEOUT = timedelta(minutes=30)
EMPLOYEE_ID_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,19}$")


class AuthenticationService:
    """Authenticate employees without exposing password hashes to the UI."""

    def __init__(self, repository: SQLiteRepository) -> None:
        self.repository = repository

    def authenticate(self, employee_id: str, password: str) -> AuthResult:
        now = datetime.now(timezone.utc)
        normalized_id = employee_id.strip().upper()
        if not EMPLOYEE_ID_PATTERN.fullmatch(normalized_id) or not password:
            self.repository.record_login(normalized_id or None, False)
            return AuthResult(None, "Invalid Employee ID or password.", now)

        record = self.repository.get_user_credentials(normalized_id)
        authenticated = bool(
            record
            and record["is_active"]
            and bcrypt.verify(password, record["password_hash"])
        )
        self.repository.record_login(normalized_id, authenticated)
        if not authenticated:
            return AuthResult(None, "Invalid Employee ID or password.", now)

        user = User(
            employee_id=record["employee_id"],
            full_name=record["full_name"],
            department=record["department"],
            role=record["role"],
            is_active=bool(record["is_active"]),
            must_change_password=bool(record["must_change_password"]),
        )
        return AuthResult(user, "Login successful.", now)

    @staticmethod
    def session_expired(last_activity: datetime, now: datetime | None = None) -> bool:
        current = now or datetime.now(timezone.utc)
        return current - last_activity > SESSION_TIMEOUT

    def change_password(
        self, user: User, current_password: str, new_password: str
    ) -> None:
        from inventory_tracker.validation import strong_password

        record = self.repository.get_user_credentials(user.employee_id)
        if not record or not bcrypt.verify(current_password, record["password_hash"]):
            raise ValueError("Current password is incorrect.")
        if bcrypt.verify(new_password, record["password_hash"]):
            raise ValueError("New password must differ from the current password.")
        self.repository.change_own_password(
            user.employee_id, bcrypt.hash(strong_password(new_password))
        )
