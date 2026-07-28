"""Reusable input validation and normalization."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re


IDENTIFIER = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,29}$")
PASSWORD_UPPER = re.compile(r"[A-Z]")
PASSWORD_LOWER = re.compile(r"[a-z]")
PASSWORD_DIGIT = re.compile(r"\d")
PASSWORD_SPECIAL = re.compile(r"[^A-Za-z0-9]")


class ValidationError(ValueError):
    """A safe, user-facing validation failure."""


def identifier(value: str, label: str) -> str:
    normalized = value.strip().upper()
    if not IDENTIFIER.fullmatch(normalized):
        raise ValidationError(
            f"{label} must be 2–30 characters using letters, numbers, hyphens, or underscores."
        )
    return normalized


def required_text(value: str, label: str, maximum: int = 100) -> str:
    normalized = " ".join(value.split())
    if not normalized:
        raise ValidationError(f"{label} is required.")
    if len(normalized) > maximum:
        raise ValidationError(f"{label} must not exceed {maximum} characters.")
    return normalized


def nonnegative_integer(value: int, label: str) -> int:
    if isinstance(value, bool) or int(value) != value or value < 0:
        raise ValidationError(f"{label} must be a non-negative whole number.")
    return int(value)


def positive_integer(value: int, label: str = "Quantity") -> int:
    normalized = nonnegative_integer(value, label)
    if normalized == 0:
        raise ValidationError(f"{label} must be greater than zero.")
    return normalized


def money_to_cents(value: str | float | Decimal) -> int:
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"), ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValidationError("Unit cost must be a valid monetary amount.") from exc
    if amount < 0:
        raise ValidationError("Unit cost cannot be negative.")
    return int(amount * 100)


def strong_password(value: str) -> str:
    if (
        len(value) < 10
        or not PASSWORD_UPPER.search(value)
        or not PASSWORD_LOWER.search(value)
        or not PASSWORD_DIGIT.search(value)
        or not PASSWORD_SPECIAL.search(value)
    ):
        raise ValidationError(
            "Password must contain at least 10 characters with uppercase, "
            "lowercase, number, and special characters."
        )
    return value
