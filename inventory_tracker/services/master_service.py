"""Inventory master and user-administration business rules."""

from passlib.hash import bcrypt

from inventory_tracker.database.sqlite_repository import SQLiteRepository
from inventory_tracker.models import Item, Location, Role, User
from inventory_tracker.validation import (
    identifier,
    money_to_cents,
    nonnegative_integer,
    required_text,
    strong_password,
)


class MasterDataService:
    """Validate master-data commands before repository persistence."""

    def __init__(self, repository: SQLiteRepository) -> None:
        self.repository = repository

    def save_item(
        self,
        *,
        sku: str,
        item_name: str,
        category: str,
        unit_of_measure: str,
        unit_cost: str | float,
        minimum_stock: int,
        actor: User,
    ) -> None:
        item = Item(
            sku=identifier(sku, "SKU"),
            item_name=required_text(item_name, "Item name"),
            category=required_text(category, "Category", 50),
            unit_of_measure=identifier(unit_of_measure, "Unit of measure"),
            unit_cost_cents=money_to_cents(unit_cost),
            minimum_stock=nonnegative_integer(minimum_stock, "Minimum stock"),
        )
        self.repository.save_item(item, actor.employee_id)

    def set_item_active(self, sku: str, active: bool, actor: User) -> None:
        self.repository.set_item_active(
            identifier(sku, "SKU"), active, actor.employee_id
        )

    def save_location(
        self, *, code: str, name: str, actor: User
    ) -> None:
        location = Location(
            location_code=identifier(code, "Location code"),
            location_name=required_text(name, "Location name"),
        )
        self.repository.save_location(location, actor.employee_id)

    def set_location_active(self, code: str, active: bool, actor: User) -> None:
        self.repository.set_location_active(
            identifier(code, "Location code"), active, actor.employee_id
        )

    def create_user(
        self,
        *,
        employee_id: str,
        full_name: str,
        department: str,
        role: Role,
        password: str,
        actor: User,
    ) -> None:
        if role not in ("admin", "supervisor", "user"):
            raise ValueError("Invalid role.")
        self.repository.create_user(
            employee_id=identifier(employee_id, "Employee ID"),
            full_name=required_text(full_name, "Full name"),
            department=required_text(department, "Department", 50),
            role=role,
            password_hash=bcrypt.hash(strong_password(password)),
            actor_id=actor.employee_id,
        )

    def reset_password(self, employee_id: str, password: str, actor: User) -> None:
        self.repository.reset_password(
            identifier(employee_id, "Employee ID"),
            bcrypt.hash(strong_password(password)),
            actor.employee_id,
        )

    def set_user_active(
        self, employee_id: str, active: bool, actor: User
    ) -> None:
        normalized = identifier(employee_id, "Employee ID")
        if normalized == actor.employee_id and not active:
            raise ValueError("You cannot deactivate your own account.")
        self.repository.set_user_active(normalized, active, actor.employee_id)
