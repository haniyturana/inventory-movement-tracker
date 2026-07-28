"""Transactional inventory movement business rules."""

from inventory_tracker.database.sqlite_repository import SQLiteRepository
from inventory_tracker.models import MovementResult, User
from inventory_tracker.services.permissions import can
from inventory_tracker.validation import (
    ValidationError,
    identifier,
    positive_integer,
    required_text,
)


MOVEMENT_TYPES = ("TAKE", "RETURN", "ADD", "TRANSFER", "ADJUSTMENT")


class MovementService:
    """Validate and authorize stock movements."""

    def __init__(self, repository: SQLiteRepository) -> None:
        self.repository = repository

    def record(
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
        normalized_type = movement_type.strip().upper()
        if normalized_type not in MOVEMENT_TYPES:
            raise ValidationError("Select a valid movement type.")
        if normalized_type == "ADJUSTMENT":
            raise PermissionError(
                "Adjustments must be submitted for administrator approval."
            )
        if not can(actor, "movement.create"):
            raise PermissionError("You do not have permission to record movements.")

        normalized_from = (
            identifier(from_location, "From location") if from_location else None
        )
        normalized_to = (
            identifier(to_location, "To location") if to_location else None
        )
        if normalized_type == "TAKE" and not normalized_from:
            raise ValidationError("TAKE requires a source location.")
        if normalized_type in ("RETURN", "ADD") and not normalized_to:
            raise ValidationError(f"{normalized_type} requires a destination location.")
        if normalized_type == "TRANSFER":
            if not normalized_from or not normalized_to:
                raise ValidationError("TRANSFER requires source and destination locations.")
            if normalized_from == normalized_to:
                raise ValidationError("Source and destination locations must differ.")
        if normalized_type == "ADJUSTMENT" and bool(normalized_from) == bool(normalized_to):
            raise ValidationError(
                "ADJUSTMENT requires either a source (decrease) or destination (increase)."
            )

        return self.repository.record_movement(
            movement_type=normalized_type,
            sku=identifier(sku, "SKU"),
            quantity=positive_integer(quantity),
            from_location=normalized_from,
            to_location=normalized_to,
            remarks=required_text(remarks, "Remarks", 500),
            actor=actor,
        )

    def request_adjustment(
        self,
        *,
        sku: str,
        location: str,
        direction: str,
        quantity: int,
        reason: str,
        actor: User,
    ) -> str:
        if not can(actor, "adjustment.request"):
            raise PermissionError("You cannot request stock adjustments.")
        normalized_direction = direction.strip().upper()
        if normalized_direction not in ("INCREASE", "DECREASE"):
            raise ValidationError("Select Increase or Decrease.")
        return self.repository.create_adjustment_request(
            sku=identifier(sku, "SKU"),
            location_code=identifier(location, "Location"),
            direction=normalized_direction,
            quantity=positive_integer(quantity),
            reason=required_text(reason, "Adjustment reason", 500),
            actor=actor,
        )

    def review_adjustment(
        self,
        request_no: str,
        *,
        approve: bool,
        remarks: str,
        actor: User,
    ) -> MovementResult | None:
        if not can(actor, "adjustment.approve"):
            raise PermissionError("Only administrators can review adjustments.")
        return self.repository.review_adjustment_request(
            request_no=required_text(request_no, "Request number", 50),
            approve=approve,
            remarks=required_text(remarks, "Review remarks", 500),
            actor=actor,
        )

    def reverse(
        self, transaction_no: str, remarks: str, actor: User
    ) -> MovementResult:
        if not can(actor, "movement.reverse"):
            raise PermissionError("Only administrators can reverse movements.")
        return self.repository.reverse_movement(
            transaction_no=required_text(transaction_no, "Transaction number", 50),
            remarks=required_text(remarks, "Reversal reason", 500),
            actor=actor,
        )
