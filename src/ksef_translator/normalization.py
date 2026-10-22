from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import re


def normalize_nip(value: str | None) -> str | None:
    if not value:
        return None
    return "".join(ch for ch in value if ch.isdigit())


def normalize_decimal(value: str | None) -> Decimal:
    if not value:
        return Decimal("0")
    # SORT may use regular, non-breaking or narrow non-breaking spaces
    # as thousands separators in monetary values.
    normalized = "".join(value.split()).replace(",", ".")
    return Decimal(normalized)


def normalize_date(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(normalized, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def normalize_date_range(value: str | None) -> tuple[str | None, str | None]:
    if not value:
        return None, None
    parts = [part.strip() for part in value.split(" - ", maxsplit=1)]
    if len(parts) != 2:
        return None, None
    return normalize_date(parts[0]), normalize_date(parts[1])


def extract_date_range_from_text(value: str | None) -> tuple[str | None, str | None]:
    if not value:
        return None, None

    normalized = " ".join(value.split())
    lower_value = normalized.casefold()

    compact_period = re.search(r"za okres\s+(\d{2})-(\d{2})\.(\d{2})\.(\d{4})", lower_value)
    if compact_period:
        start_day, end_day, month, year = compact_period.groups()
        return f"{year}-{month}-{start_day}", f"{year}-{month}-{end_day}"

    explicit_range = re.search(
        r"(?:okres(?:y)? rozliczeniow(?:e|y)?[: ]*)?(?:od\s+)?"
        r"(\d{4}-\d{2}-\d{2}|\d{2}\.\d{2}\.\d{4}|\d{8})"
        r"\s+(?:do|-)\s+"
        r"(\d{4}-\d{2}-\d{2}|\d{2}\.\d{2}\.\d{4}|\d{8})",
        lower_value,
    )
    if explicit_range:
        return normalize_date(explicit_range.group(1)), normalize_date(explicit_range.group(2))

    return None, None


def normalize_vat_rate(value: str | None) -> str:
    if not value:
        return "0"
    return value.replace("%", "").strip()


def current_utc_timestamp() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def format_decimal(value: Decimal) -> str:
    normalized = value.normalize()
    text = format(normalized, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def build_address_line(
    street_prefix: str | None,
    street_name: str | None,
    building_number: str | None,
    postal_code: str | None,
    city: str | None,
    *,
    include_city_in_street: bool = True,
    separator: str = "\n",
    locality_city: str | None = None,
) -> str:
    normalized_street_name = _normalize_street_name(street_name)
    normalized_street_name, normalized_street_prefix = _normalize_duplicate_street_and_city(
        street_prefix,
        normalized_street_name,
        city,
    )
    street_parts = [normalized_street_prefix, normalized_street_name, building_number]
    if include_city_in_street:
        street_parts.append(city)
    street = " ".join(part for part in street_parts if part)
    locality = " ".join(part for part in [postal_code, locality_city or city] if part)
    return separator.join(part for part in [street, locality] if part)


def _normalize_street_name(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.split())
    if normalized.casefold() == "brak":
        return None
    return normalized or None


def _normalize_duplicate_street_and_city(
    street_prefix: str | None,
    street_name: str | None,
    city: str | None,
) -> tuple[str | None, str | None]:
    if not street_name:
        return None, None
    if not city:
        return street_name, street_prefix
    if street_name.casefold() != city.casefold():
        return street_name, street_prefix
    if (street_prefix or "").strip().casefold() not in {"ul.", "ul"}:
        return street_name, street_prefix
    return None, None
