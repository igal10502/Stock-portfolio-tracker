"""Lenient number and date parsing for forms and broker CSVs."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d.%m.%Y", "%d-%m-%Y", "%Y%m%d", "%d/%m/%y")


def parse_decimal(text: str) -> Decimal:
    """'1,234.50' / '1234,5' / ' 12 ' -> Decimal. Raises ValueError on junk."""
    s = text.strip().replace(" ", "").replace("\u00a0", "")
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        whole, _, frac = s.rpartition(",")
        # One comma not followed by exactly three digits is a decimal comma.
        s = f"{whole}.{frac}" if s.count(",") == 1 and len(frac) != 3 else s.replace(",", "")
    try:
        value = Decimal(s)
    except InvalidOperation as exc:
        raise ValueError(f"'{text}' is not a number") from exc
    if not value.is_finite():
        raise ValueError(f"'{text}' is not a number")
    return value


def parse_date(text: str) -> date:
    """ISO or day-first dates; a trailing time ('2024-01-15, 09:30:00') is ignored.

    Month-first US dates (01/15/2024) are not accepted: 03/04 would be ambiguous.
    """
    s = re.split(r"[ ,T]", text.strip(), maxsplit=1)[0]
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"'{text}' is not a date (use YYYY-MM-DD or DD/MM/YYYY)")
