"""Role-based access-control policy."""

from collections.abc import Iterable

from inventory_tracker.models import Role, User


ROLE_PERMISSIONS: dict[Role, frozenset[str]] = {
    "user": frozenset(
        {
            "movement.create",
            "adjustment.request",
            "inventory.read",
            "own_dashboard.read",
            "executive_dashboard.read",
        }
    ),
    "supervisor": frozenset(
        {
            "movement.create",
            "inventory.read",
            "own_dashboard.read",
            "warehouse_dashboard.read",
            "reports.read",
            "executive_dashboard.read",
            "adjustment.request",
        }
    ),
    "admin": frozenset(
        {
            "movement.create",
            "movement.adjust",
            "adjustment.request",
            "adjustment.approve",
            "movement.reverse",
            "inventory.read",
            "inventory.manage",
            "users.manage",
            "own_dashboard.read",
            "warehouse_dashboard.read",
            "executive_dashboard.read",
            "reports.read",
        }
    ),
}


def can(user: User, permission: str) -> bool:
    """Return whether an active user has a named permission."""
    return user.is_active and permission in ROLE_PERMISSIONS[user.role]


def require_any(user: User, permissions: Iterable[str]) -> bool:
    """Return whether the user has at least one requested permission."""
    return any(can(user, permission) for permission in permissions)
