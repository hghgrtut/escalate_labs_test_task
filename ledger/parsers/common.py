"""Parsing helpers shared by all broker readers."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..models import Anomaly

KNOWN_CURRENCIES = frozenset({"USD", "EUR", "PLN", "CHF", "GBP"})


def read_text(path: Path) -> str:
    """Decode an export, tolerating a UTF-8 BOM and non-UTF-8 bytes."""
    data = path.read_bytes()
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252")


def parse_decimal(raw: object, *, decimal_comma: bool = False) -> Decimal:
    """Parse a number, optionally accepting EU style (space thousands, comma)."""
    if raw is None or isinstance(raw, bool):
        raise ValueError(f"bad number: {raw!r}")

    if isinstance(raw, (int, Decimal)):
        value = Decimal(raw)
    elif isinstance(raw, float):
        value = Decimal(str(raw))
    else:
        text = str(raw)
        text = text.replace("\u00a0", " ").replace("\u202f", " ").replace("\u2009", " ")
        text = text.replace(" ", "").strip()
        if not text:
            raise ValueError("empty number")
        if decimal_comma:
            if "," in text and "." in text:
                # "1.179,46" -> 1179.46
                text = text.replace(".", "").replace(",", ".")
            elif "," in text:
                text = text.replace(",", ".")
        try:
            value = Decimal(text)
        except InvalidOperation as exc:
            raise ValueError(f"bad number: {raw!r}") from exc

    if not value.is_finite():
        raise ValueError(f"bad number: {raw!r}")
    return value


def parse_date_us(raw: str) -> datetime:
    """Parse ``MM/DD/YYYY`` as midnight UTC."""
    return datetime.strptime(raw.strip(), "%m/%d/%Y").replace(tzinfo=timezone.utc)


def parse_date_eu(raw: str) -> datetime:
    """Parse ``DD.MM.YYYY`` as midnight UTC."""
    return datetime.strptime(raw.strip(), "%d.%m.%Y").replace(tzinfo=timezone.utc)


def parse_iso_utc(raw: object) -> datetime:
    """Parse an ISO-8601 timestamp and normalise it to UTC whole seconds."""
    text = str(raw).strip()
    if not text:
        raise ValueError("empty timestamp")
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    value = datetime.fromisoformat(text)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).replace(microsecond=0)


def normalize_ticker(raw: object) -> str:
    """Upper-case a ticker and drop an exchange suffix (``AAPL.US`` -> ``AAPL``)."""
    if raw is None:
        return ""
    text = str(raw).strip().upper()
    if not text:
        return ""
    return text.rsplit(".", 1)[0].strip()


def normalize_side(raw: object) -> str | None:
    """Map the many side spellings to ``BUY``/``SELL``; ``None`` if unknown."""
    text = str(raw).strip().upper()
    if text in ("BUY", "B"):
        return "BUY"
    if text in ("SELL", "S"):
        return "SELL"
    return None


def anomaly(source_file: str, source_row: int, reason: str, raw: str) -> Anomaly:
    return Anomaly(
        source_file=source_file,
        source_row=source_row,
        reason=reason,
        raw=raw,
    )
