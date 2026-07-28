"""Repository contract used by application code."""

from abc import ABC, abstractmethod

from inventory_tracker.models import SystemSummary


class InventoryRepository(ABC):
    """Database-independent operations required by the current application."""

    @abstractmethod
    def initialize(self) -> None:
        """Create the schema and seed data when the database is empty."""

    @abstractmethod
    def get_system_summary(self) -> SystemSummary:
        """Return high-level record counts."""
