"""Shared phone-number normalization helpers for Indian mobile numbers."""

import re


def normalize_indian_phone(raw_phone: str) -> str:
    """Normalize Indian mobile inputs (98..., 098..., 9198..., +9198...) to +91XXXXXXXXXX."""
    cleaned = re.sub(r"[\s\-()]+", "", raw_phone.strip())
    if not cleaned:
        raise ValueError("Phone number is required")

    digits = cleaned[1:] if cleaned.startswith("+") else cleaned
    if not digits.isdigit():
        raise ValueError("Phone number must contain only digits")

    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    elif len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]

    if len(digits) != 10:
        raise ValueError("Indian mobile number must be 10 digits")

    return f"+91{digits}"


def to_national_10_digits(normalized_phone: str) -> str:
    """Return the 10-digit national mobile number required by Message Central."""
    normalized = normalize_indian_phone(normalized_phone)
    return normalized[3:]
