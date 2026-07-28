"""Shared domain and projection models."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal


Role = Literal["admin", "supervisor", "user"]


@dataclass(frozen=True, slots=True)
class SystemSummary:
    """Counts displayed by the Phase 1 application health page."""

    users: int
    items: int
    locations: int
    movements: int


@dataclass(frozen=True, slots=True)
class User:
    """Authenticated employee identity."""

    employee_id: str
    full_name: str
    department: str
    role: Role
    is_active: bool
    must_change_password: bool = False


@dataclass(frozen=True, slots=True)
class Item:
    """Inventory master item."""

    sku: str
    item_name: str
    category: str
    unit_of_measure: str
    unit_cost_cents: int
    minimum_stock: int
    is_active: bool = True


@dataclass(frozen=True, slots=True)
class Location:
    """Warehouse location."""

    location_code: str
    location_name: str
    is_active: bool = True


@dataclass(frozen=True, slots=True)
class AuthResult:
    """Authentication result safe for presentation by the UI."""

    user: User | None
    message: str
    authenticated_at: datetime


@dataclass(frozen=True, slots=True)
class MovementResult:
    """Committed inventory movement result."""

    movement_id: int
    transaction_no: str
    balance_before: int
    balance_after: int
