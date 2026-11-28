"""Broker B: EU-style semicolon separated CSV with decimal commas."""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from ..models import Anomaly, Trade
from .common import (
    KNOWN_CURRENCIES,
    anomaly,
    normalize_side,
    normalize_ticker,
    parse_date_eu,
    parse_decimal,
    read_text,
)

FILE_NAME = "broker_b.csv"


def parse(path: Path) -> list[Trade | Anomaly]:
    text = read_text(path)
    rows: list[Trade | Anomaly] = []

    for line_number, line in enumerate(text.splitlines(), start=1):
        if line_number == 1:
            continue
        if not line.strip():
            continue

        raw = line
        try:
            fields = next(csv.reader([line], delimiter=";"))
        except csv.Error:
            rows.append(anomaly(FILE_NAME, line_number, "unparseable_number", raw))
            continue
        if len(fields) != 7:
            rows.append(anomaly(FILE_NAME, line_number, "unparseable_number", raw))
            continue

        (
            date_raw,
            ticker_raw,
            side_raw,
            qty_raw,
            price_raw,
            currency_raw,
            fee_raw,
        ) = (field.strip() for field in fields)

        try:
            executed_at = parse_date_eu(date_raw)
        except ValueError:
            rows.append(anomaly(FILE_NAME, line_number, "bad_date", raw))
            continue

        ticker = normalize_ticker(ticker_raw)
        if not ticker:
            rows.append(anomaly(FILE_NAME, line_number, "missing_ticker", raw))
            continue

        side = normalize_side(side_raw)
        if side is None:
            rows.append(anomaly(FILE_NAME, line_number, "bad_side", raw))
            continue

        currency = currency_raw.upper()
        if currency not in KNOWN_CURRENCIES:
            rows.append(anomaly(FILE_NAME, line_number, "unknown_currency", raw))
            continue

        try:
            quantity = parse_decimal(qty_raw, decimal_comma=True)
            price = parse_decimal(price_raw, decimal_comma=True)
            fee = parse_decimal(fee_raw, decimal_comma=True) if fee_raw else Decimal("0")
        except ValueError:
            rows.append(anomaly(FILE_NAME, line_number, "unparseable_number", raw))
            continue

        if quantity <= 0:
            rows.append(anomaly(FILE_NAME, line_number, "non_positive_quantity", raw))
            continue
        if price <= 0:
            rows.append(anomaly(FILE_NAME, line_number, "non_positive_price", raw))
            continue

        rows.append(
            Trade(
                broker="B",
                source_file=FILE_NAME,
                source_row=line_number,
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
