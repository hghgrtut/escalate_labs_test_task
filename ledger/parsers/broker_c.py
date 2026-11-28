"""Broker C: JSON orders with nested fills."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from ..models import Anomaly, Trade
from .common import (
    KNOWN_CURRENCIES,
    anomaly,
    normalize_side,
    normalize_ticker,
    parse_decimal,
    parse_iso_utc,
    read_text,
)

FILE_NAME = "broker_c.json"


def parse(path: Path) -> list[Trade | Anomaly]:
    text = read_text(path)
    try:
        document = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{FILE_NAME}: invalid JSON ({exc})") from exc
    if not isinstance(document, dict):
        raise ValueError(f"{FILE_NAME}: expected a JSON object at the top level")

    rows: list[Trade | Anomaly] = []
    fill_number = 0

    for order in document.get("orders") or []:
        if not isinstance(order, dict):
            continue

        ticker = normalize_ticker(order.get("symbol"))
        side = normalize_side(order.get("side"))
        currency = str(order.get("currency") or "").strip().upper()

        for fill in order.get("fills") or []:
            fill_number += 1
            if not isinstance(fill, dict):
                rows.append(anomaly(FILE_NAME, fill_number, "unparseable_number", "{}"))
                continue

            # "raw" is the original fill as compact JSON.
            raw = json.dumps(fill, ensure_ascii=False, separators=(",", ":"))

            try:
                executed_at = parse_iso_utc(fill.get("executed_at"))
            except (TypeError, ValueError):
                rows.append(anomaly(FILE_NAME, fill_number, "bad_date", raw))
                continue

            if not ticker:
                rows.append(anomaly(FILE_NAME, fill_number, "missing_ticker", raw))
                continue

            if side is None:
                rows.append(anomaly(FILE_NAME, fill_number, "bad_side", raw))
                continue

            if currency not in KNOWN_CURRENCIES:
                rows.append(anomaly(FILE_NAME, fill_number, "unknown_currency", raw))
                continue

            fee_raw = fill.get("fee")
            try:
                quantity = parse_decimal(fill.get("quantity"))
                price = parse_decimal(fill.get("price"))
                if fee_raw is None or (isinstance(fee_raw, str) and not fee_raw.strip()):
                    fee = Decimal("0")
                else:
                    fee = parse_decimal(fee_raw)
            except ValueError:
                rows.append(anomaly(FILE_NAME, fill_number, "unparseable_number", raw))
                continue

            if quantity <= 0:
                rows.append(anomaly(FILE_NAME, fill_number, "non_positive_quantity", raw))
                continue
            if price <= 0:
                rows.append(anomaly(FILE_NAME, fill_number, "non_positive_price", raw))
                continue

            rows.append(
                Trade(
                    broker="C",
                    source_file=FILE_NAME,
                    source_row=fill_number,
                    executed_at=executed_at,
                    ticker=ticker,
                    side=side,
                    quantity=quantity,
                    price=price,
                    currency=currency,
                    fee=fee,
                    raw=raw,
                )
            )

    return rows
