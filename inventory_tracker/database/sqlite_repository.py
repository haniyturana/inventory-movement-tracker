"""SQLite-backed repository implementation."""

from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator

from inventory_tracker.database.repository import InventoryRepository
from inventory_tracker.database.seed import seed_database
from inventory_tracker.models import SystemSummary
from datetime import datetime, timezone
import json
import os

from inventory_tracker.models import Item, Location, MovementResult, User
from uuid import uuid4


class SQLiteRepository(InventoryRepository):
    """Own SQLite connections, schema creation, and Phase 1 queries."""

    def __init__(
        self, database_path: Path, seed_password: str | None = None
    ) -> None:
        self.database_path = database_path
        self.seed_password = seed_password or os.getenv("INVENTORY_SEED_PASSWORD")
        self.schema_path = Path(__file__).with_name("schema.sql")

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Commit all writes atomically, rolling back on any failure."""
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection:
            connection.executescript(self.schema_path.read_text(encoding="utf-8"))
            user_columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(users)")
            }
            if "must_change_password" not in user_columns:
                connection.execute(
                    """
                    ALTER TABLE users
                    ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 1
                    CHECK (must_change_password IN (0, 1))
                    """
                )
                connection.commit()

        with self.transaction() as connection:
            counts = {
                table: connection.execute(
                    f"SELECT COUNT(*) FROM {table}"  # Table names are fixed internally.
                ).fetchone()[0]
                for table in ("users", "items", "locations", "inventory_movements")
            }
            if not any(counts.values()):
                if not self.seed_password:
                    raise RuntimeError(
                        "INVENTORY_SEED_PASSWORD is required when creating "
                        "a new database."
                    )
                seed_database(connection, self.seed_password)
            elif not all(counts.values()):
                raise RuntimeError(
                    "Database is partially initialized. Restore a valid backup "
                    "or use a new INVENTORY_DB_PATH."
                )

    def get_system_summary(self) -> SystemSummary:
        with closing(self._connect()) as connection:
            counts = [
                connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("users", "items", "locations", "inventory_movements")
            ]
        return SystemSummary(*counts)

    def get_user_credentials(self, employee_id: str) -> sqlite3.Row | None:
        """Return one credential record for the authentication service."""
        with closing(self._connect()) as connection:
            return connection.execute(
                """
                SELECT employee_id, full_name, department, role, password_hash,
                       is_active, must_change_password
                FROM users
                WHERE employee_id = ?
                """,
                (employee_id,),
            ).fetchone()

    def record_login(self, employee_id: str | None, was_successful: bool) -> None:
        """Append an immutable login attempt."""
        occurred_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self.transaction() as connection:
            connection.execute(
                """
                INSERT INTO login_history (
                    employee_id, was_successful, occurred_at_utc
                ) VALUES (?, ?, ?)
                """,
                (employee_id, int(was_successful), occurred_at),
            )
            connection.execute(
                """
                INSERT INTO audit_events (
                    event_type, entity_type, entity_id, employee_id,
                    details_json, occurred_at_utc
                ) VALUES ('LOGIN_ATTEMPT', 'user', ?, ?, ?, ?)
                """,
                (
                    employee_id,
                    employee_id if was_successful else None,
                    '{"successful":true}' if was_successful else '{"successful":false}',
                    occurred_at,
                ),
            )

    @staticmethod
    def _utc_now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    @staticmethod
    def _audit(
        connection: sqlite3.Connection,
        *,
        event_type: str,
        entity_type: str,
        entity_id: str,
        employee_id: str,
        details: dict[str, object],
        occurred_at: str,
    ) -> None:
        connection.execute(
            """
            INSERT INTO audit_events (
                event_type, entity_type, entity_id, employee_id,
                details_json, occurred_at_utc
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                event_type,
                entity_type,
                entity_id,
                employee_id,
                json.dumps(details, separators=(",", ":"), sort_keys=True),
                occurred_at,
            ),
        )

    def list_items(self, active_only: bool = False) -> list[dict[str, object]]:
        query = """
            SELECT sku, item_name, category, unit_of_measure, unit_cost_cents,
                   minimum_stock, is_active, created_by, created_at_utc,
                   modified_by, modified_at_utc
            FROM items
        """
        if active_only:
            query += " WHERE is_active = 1"
        query += " ORDER BY sku"
        with closing(self._connect()) as connection:
            return [dict(row) for row in connection.execute(query)]

    def save_item(self, item: Item, actor_id: str) -> None:
        now = self._utc_now()
        with self.transaction() as connection:
            connection.execute(
                """
                INSERT INTO items (
                    sku, item_name, category, unit_of_measure, unit_cost_cents,
                    minimum_stock, is_active, created_by, created_at_utc,
                    modified_by, modified_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)
                ON CONFLICT(sku) DO UPDATE SET
                    item_name = excluded.item_name,
                    category = excluded.category,
                    unit_of_measure = excluded.unit_of_measure,
                    unit_cost_cents = excluded.unit_cost_cents,
                    minimum_stock = excluded.minimum_stock,
                    modified_by = excluded.modified_by,
                    modified_at_utc = excluded.modified_at_utc
                """,
                (
                    item.sku,
                    item.item_name,
                    item.category,
                    item.unit_of_measure,
                    item.unit_cost_cents,
                    item.minimum_stock,
                    actor_id,
                    now,
                    actor_id,
                    now,
                ),
            )
            self._audit(
                connection,
                event_type="ITEM_SAVED",
                entity_type="item",
                entity_id=item.sku,
                employee_id=actor_id,
                details={"item_name": item.item_name},
                occurred_at=now,
            )

    def set_item_active(self, sku: str, active: bool, actor_id: str) -> None:
        now = self._utc_now()
        with self.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE items SET is_active = ?, modified_by = ?, modified_at_utc = ?
                WHERE sku = ?
                """,
                (int(active), actor_id, now, sku),
            )
            if cursor.rowcount != 1:
                raise ValueError("SKU was not found.")
            self._audit(
                connection,
                event_type="ITEM_ACTIVATED" if active else "ITEM_DEACTIVATED",
                entity_type="item",
                entity_id=sku,
                employee_id=actor_id,
                details={"active": active},
                occurred_at=now,
            )

    def list_locations(self, active_only: bool = False) -> list[dict[str, object]]:
        query = """
            SELECT location_code, location_name, is_active, created_by,
                   created_at_utc, modified_by, modified_at_utc
            FROM locations
        """
        if active_only:
            query += " WHERE is_active = 1"
        query += " ORDER BY location_code"
        with closing(self._connect()) as connection:
            return [dict(row) for row in connection.execute(query)]

    def save_location(self, location: Location, actor_id: str) -> None:
        now = self._utc_now()
        with self.transaction() as connection:
            connection.execute(
                """
                INSERT INTO locations (
                    location_code, location_name, is_active, created_by,
                    created_at_utc, modified_by, modified_at_utc
                ) VALUES (?, ?, 1, ?, ?, ?, ?)
                ON CONFLICT(location_code) DO UPDATE SET
                    location_name = excluded.location_name,
                    modified_by = excluded.modified_by,
                    modified_at_utc = excluded.modified_at_utc
                """,
                (
                    location.location_code,
                    location.location_name,
                    actor_id,
                    now,
                    actor_id,
                    now,
                ),
            )
            self._audit(
                connection,
                event_type="LOCATION_SAVED",
                entity_type="location",
                entity_id=location.location_code,
                employee_id=actor_id,
                details={"location_name": location.location_name},
                occurred_at=now,
            )

    def set_location_active(
        self, location_code: str, active: bool, actor_id: str
    ) -> None:
        now = self._utc_now()
        with self.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE locations SET is_active = ?, modified_by = ?,
                                     modified_at_utc = ?
                WHERE location_code = ?
                """,
                (int(active), actor_id, now, location_code),
            )
            if cursor.rowcount != 1:
                raise ValueError("Location was not found.")
            self._audit(
                connection,
                event_type="LOCATION_ACTIVATED" if active else "LOCATION_DEACTIVATED",
                entity_type="location",
                entity_id=location_code,
                employee_id=actor_id,
                details={"active": active},
                occurred_at=now,
            )

    def list_users(self) -> list[dict[str, object]]:
        with closing(self._connect()) as connection:
            return [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT employee_id, full_name, department, role, is_active,
                           must_change_password, created_by, created_at_utc,
                           modified_by, modified_at_utc
                    FROM users ORDER BY employee_id
                    """
                )
            ]

    def create_user(
        self,
        *,
        employee_id: str,
        full_name: str,
        department: str,
        role: str,
        password_hash: str,
        actor_id: str,
    ) -> None:
        now = self._utc_now()
        with self.transaction() as connection:
            connection.execute(
                """
                INSERT INTO users (
                    employee_id, full_name, department, role, password_hash,
                    is_active, must_change_password, created_by, created_at_utc,
                    modified_by, modified_at_utc
                ) VALUES (?, ?, ?, ?, ?, 1, 1, ?, ?, ?, ?)
                """,
                (
                    employee_id,
                    full_name,
                    department,
                    role,
                    password_hash,
                    actor_id,
                    now,
                    actor_id,
                    now,
                ),
            )
            self._audit(
                connection,
                event_type="USER_CREATED",
                entity_type="user",
                entity_id=employee_id,
                employee_id=actor_id,
                details={"role": role, "department": department},
                occurred_at=now,
            )

    def reset_password(
        self, employee_id: str, password_hash: str, actor_id: str
    ) -> None:
        now = self._utc_now()
        with self.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE users
                SET password_hash = ?, must_change_password = 1,
                    modified_by = ?, modified_at_utc = ?
                WHERE employee_id = ?
                """,
                (password_hash, actor_id, now, employee_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Employee ID was not found.")
            self._audit(
                connection,
                event_type="PASSWORD_RESET",
                entity_type="user",
                entity_id=employee_id,
                employee_id=actor_id,
                details={},
                occurred_at=now,
            )

    def set_user_active(
        self, employee_id: str, active: bool, actor_id: str
    ) -> None:
        now = self._utc_now()
        with self.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE users SET is_active = ?, modified_by = ?,
                                 modified_at_utc = ?
                WHERE employee_id = ?
                """,
                (int(active), actor_id, now, employee_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Employee ID was not found.")
            self._audit(
                connection,
                event_type="USER_ACTIVATED" if active else "USER_DEACTIVATED",
                entity_type="user",
                entity_id=employee_id,
                employee_id=actor_id,
                details={"active": active},
                occurred_at=now,
            )

    def change_own_password(
        self, employee_id: str, password_hash: str
    ) -> None:
        now = self._utc_now()
        with self.transaction() as connection:
            cursor = connection.execute(
                """
                UPDATE users
                SET password_hash = ?, must_change_password = 0,
                    modified_by = ?, modified_at_utc = ?
                WHERE employee_id = ? AND is_active = 1
                """,
                (password_hash, employee_id, now, employee_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Active user account was not found.")
            self._audit(
                connection,
                event_type="PASSWORD_CHANGED",
                entity_type="user",
                entity_id=employee_id,
                employee_id=employee_id,
                details={},
                occurred_at=now,
            )

    @staticmethod
    def _transaction_number(prefix: str = "MOV") -> str:
        now = datetime.now(timezone.utc)
        return f"{prefix}-{now:%Y%m%d}-{uuid4().hex[:10].upper()}"

    @staticmethod
    def _balance(
        connection: sqlite3.Connection, sku: str, location_code: str
    ) -> int:
        row = connection.execute(
            """
            SELECT quantity FROM inventory_balances
            WHERE sku = ? AND location_code = ?
            """,
            (sku, location_code),
        ).fetchone()
        return int(row["quantity"]) if row else 0

    @staticmethod
    def _set_balance(
        connection: sqlite3.Connection,
        *,
        sku: str,
        location_code: str,
        quantity: int,
        actor_id: str,
        occurred_at: str,
    ) -> None:
        if quantity < 0:
            raise ValueError("Insufficient stock for this transaction.")
        connection.execute(
            """
            INSERT INTO inventory_balances (
                sku, location_code, quantity, modified_by, modified_at_utc
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(sku, location_code) DO UPDATE SET
                quantity = excluded.quantity,
                modified_by = excluded.modified_by,
                modified_at_utc = excluded.modified_at_utc
            """,
            (sku, location_code, quantity, actor_id, occurred_at),
        )

    def _validate_active_master(
        self,
        connection: sqlite3.Connection,
        sku: str,
        locations: tuple[str | None, ...],
    ) -> None:
        item = connection.execute(
            "SELECT is_active FROM items WHERE sku = ?", (sku,)
        ).fetchone()
        if not item or not item["is_active"]:
            raise ValueError("The selected SKU does not exist or is inactive.")
        for location in (value for value in locations if value):
            row = connection.execute(
                "SELECT is_active FROM locations WHERE location_code = ?",
                (location,),
            ).fetchone()
            if not row or not row["is_active"]:
                raise ValueError(
                    f"Location {location} does not exist or is inactive."
                )

    def record_movement(
        self,
        *,
        movement_type: str,
        sku: str,
        quantity: int,
        from_location: str | None,
        to_location: str | None,
        remarks: str,
        actor: User,
    ) -> MovementResult:
        occurred_at = self._utc_now()
        transaction_no = self._transaction_number()
        with self.transaction() as connection:
            self._validate_active_master(
                connection, sku, (from_location, to_location)
            )
            if movement_type in ("TAKE", "TRANSFER") or (
                movement_type == "ADJUSTMENT" and from_location
            ):
                primary_location = from_location
                balance_before = self._balance(connection, sku, primary_location)
                balance_after = balance_before - quantity
                self._set_balance(
                    connection,
                    sku=sku,
                    location_code=primary_location,
                    quantity=balance_after,
                    actor_id=actor.employee_id,
                    occurred_at=occurred_at,
                )
            else:
                primary_location = to_location
                balance_before = self._balance(connection, sku, primary_location)
                balance_after = balance_before + quantity
                self._set_balance(
                    connection,
                    sku=sku,
                    location_code=primary_location,
                    quantity=balance_after,
                    actor_id=actor.employee_id,
                    occurred_at=occurred_at,
                )

            if movement_type == "TRANSFER":
                destination_before = self._balance(connection, sku, to_location)
                self._set_balance(
                    connection,
                    sku=sku,
                    location_code=to_location,
                    quantity=destination_before + quantity,
                    actor_id=actor.employee_id,
                    occurred_at=occurred_at,
                )

            cursor = connection.execute(
                """
                INSERT INTO inventory_movements (
                    transaction_no, occurred_at_utc, employee_id, department,
                    movement_type, sku, quantity, from_location, to_location,
                    balance_before, balance_after, remarks, created_by,
                    created_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    transaction_no,
                    occurred_at,
                    actor.employee_id,
                    actor.department,
                    movement_type,
                    sku,
                    quantity,
                    from_location,
                    to_location,
                    balance_before,
                    balance_after,
                    remarks,
                    actor.employee_id,
                    occurred_at,
                ),
            )
            movement_id = int(cursor.lastrowid)
            self._audit(
                connection,
                event_type="MOVEMENT_RECORDED",
                entity_type="movement",
                entity_id=transaction_no,
                employee_id=actor.employee_id,
                details={"type": movement_type, "sku": sku, "quantity": quantity},
                occurred_at=occurred_at,
            )
        return MovementResult(
            movement_id, transaction_no, balance_before, balance_after
        )

    def create_adjustment_request(
        self,
        *,
        sku: str,
        location_code: str,
        direction: str,
        quantity: int,
        reason: str,
        actor: User,
    ) -> str:
        occurred_at = self._utc_now()
        request_no = self._transaction_number("ADJ")
        with self.transaction() as connection:
            self._validate_active_master(connection, sku, (location_code,))
            connection.execute(
                """
                INSERT INTO adjustment_requests (
                    request_no, requested_at_utc, requested_by, sku,
                    location_code, direction, quantity, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    request_no,
                    occurred_at,
                    actor.employee_id,
                    sku,
                    location_code,
                    direction,
                    quantity,
                    reason,
                ),
            )
            self._audit(
                connection,
                event_type="ADJUSTMENT_REQUESTED",
                entity_type="adjustment_request",
                entity_id=request_no,
                employee_id=actor.employee_id,
                details={
                    "sku": sku,
                    "location": location_code,
                    "direction": direction,
                    "quantity": quantity,
                },
                occurred_at=occurred_at,
            )
        return request_no

    def list_adjustment_requests(
        self, status: str | None = None
    ) -> list[dict[str, object]]:
        query = """
            SELECT a.request_no, a.requested_at_utc, a.requested_by,
                   u.full_name AS requested_by_name, a.sku, i.item_name,
                   a.location_code, a.direction, a.quantity, a.reason,
                   a.status, a.reviewed_by, a.reviewed_at_utc,
                   a.review_remarks, m.transaction_no
            FROM adjustment_requests a
            JOIN users u ON u.employee_id = a.requested_by
            JOIN items i ON i.sku = a.sku
            LEFT JOIN inventory_movements m ON m.movement_id = a.movement_id
        """
        parameters: tuple[object, ...] = ()
        if status:
            query += " WHERE a.status = ?"
            parameters = (status,)
        query += " ORDER BY a.requested_at_utc DESC, a.request_id DESC"
        with closing(self._connect()) as connection:
            return [
                dict(row) for row in connection.execute(query, parameters)
            ]

    def review_adjustment_request(
        self,
        *,
        request_no: str,
        approve: bool,
        remarks: str,
        actor: User,
    ) -> MovementResult | None:
        occurred_at = self._utc_now()
        with self.transaction() as connection:
            request = connection.execute(
                """
                SELECT * FROM adjustment_requests
                WHERE request_no = ? AND status = 'PENDING'
                """,
                (request_no,),
            ).fetchone()
            if not request:
                raise ValueError("Pending adjustment request was not found.")
            if request["requested_by"] == actor.employee_id:
                raise ValueError("You cannot approve your own adjustment request.")

            result = None
            movement_id = None
            if approve:
                sku = request["sku"]
                location = request["location_code"]
                quantity = int(request["quantity"])
                balance_before = self._balance(connection, sku, location)
                if request["direction"] == "INCREASE":
                    balance_after = balance_before + quantity
                    from_location, to_location = None, location
                else:
                    balance_after = balance_before - quantity
                    from_location, to_location = location, None
                self._set_balance(
                    connection,
                    sku=sku,
                    location_code=location,
                    quantity=balance_after,
                    actor_id=actor.employee_id,
                    occurred_at=occurred_at,
                )
                transaction_no = self._transaction_number()
                cursor = connection.execute(
                    """
                    INSERT INTO inventory_movements (
                        transaction_no, occurred_at_utc, employee_id, department,
                        movement_type, sku, quantity, from_location, to_location,
                        balance_before, balance_after, remarks, created_by,
                        created_at_utc
                    ) VALUES (?, ?, ?, ?, 'ADJUSTMENT', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        transaction_no,
                        occurred_at,
                        actor.employee_id,
                        actor.department,
                        sku,
                        quantity,
                        from_location,
                        to_location,
                        balance_before,
                        balance_after,
                        f"Approved {request_no}: {request['reason']}",
                        actor.employee_id,
                        occurred_at,
                    ),
                )
                movement_id = int(cursor.lastrowid)
                result = MovementResult(
                    movement_id, transaction_no, balance_before, balance_after
                )

            status = "APPROVED" if approve else "REJECTED"
            connection.execute(
                """
                UPDATE adjustment_requests
                SET status = ?, reviewed_by = ?, reviewed_at_utc = ?,
                    review_remarks = ?, movement_id = ?
                WHERE request_id = ?
                """,
                (
                    status,
                    actor.employee_id,
                    occurred_at,
                    remarks,
                    movement_id,
                    request["request_id"],
                ),
            )
            self._audit(
                connection,
                event_type=f"ADJUSTMENT_{status}",
                entity_type="adjustment_request",
                entity_id=request_no,
                employee_id=actor.employee_id,
                details={"remarks": remarks},
                occurred_at=occurred_at,
            )
        return result

    def reverse_movement(
        self, *, transaction_no: str, remarks: str, actor: User
    ) -> MovementResult:
        occurred_at = self._utc_now()
        reversal_transaction = self._transaction_number("REV")
        with self.transaction() as connection:
            original = connection.execute(
                """
                SELECT * FROM inventory_movements
                WHERE transaction_no = ? AND movement_type != 'REVERSAL'
                """,
                (transaction_no,),
            ).fetchone()
            if not original:
                raise ValueError("The original transaction was not found.")
            already_reversed = connection.execute(
                """
                SELECT 1 FROM inventory_movements
                WHERE reversal_of_movement_id = ?
                """,
                (original["movement_id"],),
            ).fetchone()
            if already_reversed:
                raise ValueError("This transaction has already been reversed.")

            movement_type = original["movement_type"]
            sku = original["sku"]
            quantity = int(original["quantity"])
            original_from = original["from_location"]
            original_to = original["to_location"]

            if movement_type in ("TAKE",) or (
                movement_type == "ADJUSTMENT" and original_from
            ):
                reversal_from, reversal_to = None, original_from
                primary_location = original_from
                balance_before = self._balance(connection, sku, primary_location)
                balance_after = balance_before + quantity
                self._set_balance(
                    connection,
                    sku=sku,
                    location_code=primary_location,
                    quantity=balance_after,
                    actor_id=actor.employee_id,
                    occurred_at=occurred_at,
                )
            elif movement_type in ("ADD", "RETURN") or (
                movement_type == "ADJUSTMENT" and original_to
            ):
                reversal_from, reversal_to = original_to, None
                primary_location = original_to
                balance_before = self._balance(connection, sku, primary_location)
                balance_after = balance_before - quantity
                self._set_balance(
                    connection,
                    sku=sku,
                    location_code=primary_location,
                    quantity=balance_after,
                    actor_id=actor.employee_id,
                    occurred_at=occurred_at,
                )
            elif movement_type == "TRANSFER":
                reversal_from, reversal_to = original_to, original_from
                balance_before = self._balance(connection, sku, original_to)
                balance_after = balance_before - quantity
                self._set_balance(
                    connection,
                    sku=sku,
                    location_code=original_to,
                    quantity=balance_after,
                    actor_id=actor.employee_id,
                    occurred_at=occurred_at,
                )
                destination_before = self._balance(connection, sku, original_from)
                self._set_balance(
                    connection,
                    sku=sku,
                    location_code=original_from,
                    quantity=destination_before + quantity,
                    actor_id=actor.employee_id,
                    occurred_at=occurred_at,
                )
            else:
                raise ValueError("This movement type cannot be reversed.")

            cursor = connection.execute(
                """
                INSERT INTO inventory_movements (
                    transaction_no, occurred_at_utc, employee_id, department,
                    movement_type, sku, quantity, from_location, to_location,
                    balance_before, balance_after, remarks,
                    reversal_of_movement_id, created_by, created_at_utc
                ) VALUES (?, ?, ?, ?, 'REVERSAL', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    reversal_transaction,
                    occurred_at,
                    actor.employee_id,
                    actor.department,
                    sku,
                    quantity,
                    reversal_from,
                    reversal_to,
                    balance_before,
                    balance_after,
                    remarks,
                    original["movement_id"],
                    actor.employee_id,
                    occurred_at,
                ),
            )
            movement_id = int(cursor.lastrowid)
            self._audit(
                connection,
                event_type="MOVEMENT_REVERSED",
                entity_type="movement",
                entity_id=reversal_transaction,
                employee_id=actor.employee_id,
                details={"reversal_of": transaction_no},
                occurred_at=occurred_at,
            )
        return MovementResult(
            movement_id, reversal_transaction, balance_before, balance_after
        )

    def list_inventory(self) -> list[dict[str, object]]:
        with closing(self._connect()) as connection:
            return [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT b.sku, i.item_name, i.category, i.unit_of_measure,
                           b.location_code, l.location_name, b.quantity,
                           i.minimum_stock, i.unit_cost_cents,
                           ROUND(b.quantity * i.unit_cost_cents / 100.0, 2)
                               AS inventory_value,
                           b.modified_at_utc
                    FROM inventory_balances b
                    JOIN items i ON i.sku = b.sku
                    JOIN locations l ON l.location_code = b.location_code
                    ORDER BY b.sku, b.location_code
                    """
                )
            ]

    def inventory_summary(self) -> list[dict[str, object]]:
        """Return one aggregate row per SKU for executive KPIs."""
        with closing(self._connect()) as connection:
            return [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT i.sku, i.item_name, i.category, i.minimum_stock,
                           COALESCE(SUM(b.quantity), 0) AS total_quantity,
                           ROUND(
                               COALESCE(SUM(b.quantity), 0)
                               * i.unit_cost_cents / 100.0, 2
                           ) AS inventory_value,
                           CASE WHEN COALESCE(SUM(b.quantity), 0) <= i.minimum_stock
                                THEN 1 ELSE 0 END AS is_low_stock
                    FROM items i
                    LEFT JOIN inventory_balances b ON b.sku = i.sku
                    WHERE i.is_active = 1
                    GROUP BY i.sku, i.item_name, i.category, i.minimum_stock,
                             i.unit_cost_cents
                    ORDER BY i.sku
                    """
                )
            ]

    def query_movements(
        self,
        *,
        start_date: str,
        end_exclusive: str,
        employee_id: str | None = None,
        sku: str | None = None,
        location: str | None = None,
        department: str | None = None,
    ) -> list[dict[str, object]]:
        """Return filtered movement history with master-data labels."""
        query = """
            SELECT m.movement_id, m.transaction_no, m.occurred_at_utc,
                   m.employee_id, u.full_name, m.department, m.movement_type,
                   m.sku, i.item_name, m.quantity, m.from_location,
                   m.to_location, m.balance_before, m.balance_after,
                   m.remarks, m.reversal_of_movement_id, m.created_by,
                   m.created_at_utc
            FROM inventory_movements m
            JOIN users u ON u.employee_id = m.employee_id
            JOIN items i ON i.sku = m.sku
            WHERE m.occurred_at_utc >= ? AND m.occurred_at_utc < ?
        """
        parameters: list[object] = [start_date, end_exclusive]
        if employee_id:
            query += " AND m.employee_id = ?"
            parameters.append(employee_id)
        if sku:
            query += " AND m.sku = ?"
            parameters.append(sku)
        if location:
            query += " AND (m.from_location = ? OR m.to_location = ?)"
            parameters.extend((location, location))
        if department:
            query += " AND m.department = ?"
            parameters.append(department)
        query += " ORDER BY m.occurred_at_utc DESC, m.movement_id DESC"
        with closing(self._connect()) as connection:
            return [
                dict(row)
                for row in connection.execute(query, tuple(parameters))
            ]

    def list_audit_events(self, limit: int = 500) -> list[dict[str, object]]:
        safe_limit = min(max(int(limit), 1), 5_000)
        with closing(self._connect()) as connection:
            return [
                dict(row)
                for row in connection.execute(
                    """
                    SELECT audit_id, event_type, entity_type, entity_id,
                           employee_id, details_json, occurred_at_utc
                    FROM audit_events
                    ORDER BY occurred_at_utc DESC, audit_id DESC
                    LIMIT ?
                    """,
                    (safe_limit,),
                )
            ]
