from datetime import datetime, date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re

MAX_MONEY_AMOUNT = Decimal("9999999999.99")
HEX_COLOR_REGEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def clean_str(
    value,
    field_name: str,
    *,
    required: bool = False,
    min_len: int | None = None,
    max_len: int | None = None,
) -> tuple[str | None, str | None]:
    """Validate and strip a string input, rejecting non-string JSON types."""
    if value is None:
        if required:
            return None, f"{field_name} is required."
        return None, None

    if not isinstance(value, str):
        return None, f"{field_name} must be a text string."

    cleaned = value.strip()
    if required and not cleaned:
        return None, f"{field_name} is required."
    if min_len is not None and cleaned and len(cleaned) < min_len:
        return None, f"{field_name} must be at least {min_len} characters long."
    if max_len is not None and len(cleaned) > max_len:
        return None, f"{field_name} must be at most {max_len} characters long."

    return cleaned, None


def parse_decimal_amount(
    value,
    field_name: str = "Amount",
    *,
    allow_zero: bool = False,
) -> tuple[Decimal | None, str | None]:
    """Parse a finite decimal currency amount within Numeric(12, 2) bounds."""
    if isinstance(value, bool) or value is None:
        return None, f"Invalid {field_name.lower()} specified."

    try:
        dec = Decimal(str(value).strip() if isinstance(value, str) else str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None, f"Invalid {field_name.lower()} specified."

    if not dec.is_finite():
        return None, f"{field_name} must be a finite number."

    if allow_zero:
        if dec < Decimal("0"):
            return None, f"{field_name} cannot be negative."
    else:
        if dec <= Decimal("0"):
            return None, f"{field_name} must be greater than zero."

    if dec > MAX_MONEY_AMOUNT:
        return None, f"{field_name} exceeds maximum allowed value."

    return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), None


def validate_hex_color(value, default: str = "#6366F1") -> tuple[str | None, str | None]:
    """Validate a 6-digit hex color string."""
    if value is None:
        return default, None
    if not isinstance(value, str):
        return None, "Color must be a valid hex string (e.g. #10B981)."
    cleaned = value.strip()
    if not cleaned:
        return default, None
    if not HEX_COLOR_REGEX.match(cleaned):
        return None, "Color must be a valid 6-digit hex code (e.g. #10B981)."
    return cleaned.upper(), None


def parse_iso_date(value, field_name: str = "Date") -> tuple[date | None, str | None]:
    """Parse a YYYY-MM-DD date string."""
    if value is None:
        return None, None
    if not isinstance(value, str):
        return None, f"Invalid date format for {field_name.lower()}. Expected YYYY-MM-DD."
    cleaned = value.strip()
    if not cleaned:
        return None, None
    try:
        return datetime.strptime(cleaned, "%Y-%m-%d").date(), None
    except ValueError:
        return None, f"Invalid date format for {field_name.lower()}. Expected YYYY-MM-DD."
