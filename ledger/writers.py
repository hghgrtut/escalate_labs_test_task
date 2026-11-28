"""CSV output with rounding applied only at write time."""

from __future__ import annotations

import csv
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .models import Anomaly, PnlRow, Trade

LEDGER_HEADER = [
    "trade_id",
    "broker",
    "executed_at_utc",
    "ticker",
    "side",
    "quantity",
    "price",
    "currency",
    "fee",
    "price_usd",
    "fee_usd",
    "fx_rate",
    "fx_date",
    "source_file",
    "source_row",
]

PNL_HEADER = [
    "ticker",
    "buys",
    "sells",
    "quantity_bought",
    "quantity_sold",
    "realized_pnl_usd",
    "fees_usd",
    "open_quantity",
]

ANOMALY_HEADER = ["source_file", "source_row", "reason", "raw"]


def format_plain(value: Decimal) -> str:
    """Plain decimal string without exponent or trailing fractional zeros."""
    if value == 0:
        return "0"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def format_fixed(value: Decimal, places: int) -> str:
    """Round half-up to a fixed number of decimals."""
    quantum = Decimal(1).scaleb(-places)
    rounded = value.quantize(quantum, rounding=ROUND_HALF_UP)
    if rounded == 0:
        rounded = abs(rounded)  # avoid "-0.00"
    return f"{rounded:.{places}f}"


def format_timestamp(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


def _open_writer(path: Path):
    handle = path.open("w", encoding="utf-8", newline="")
    writer = csv.writer(handle, lineterminator="\n")
    return handle, writer


def write_ledger(path: Path, trades: list[Trade]) -> None:
    handle, writer = _open_writer(path)
    with handle:
        writer.writerow(LEDGER_HEADER)
        for trade in trades:
            if (
                trade.fx_rate is None
                or trade.fx_date is None
                or trade.price_usd is None
                or trade.fee_usd is None
            ):
                raise ValueError(f"{trade.trade_id}: FX fields are not populated")
            writer.writerow(
                [
                    trade.trade_id,
                    trade.broker,
                    format_timestamp(trade.executed_at),
                    trade.ticker,
                    trade.side,
                    format_plain(trade.quantity),
                    format_plain(trade.price),
                    trade.currency,
                    format_plain(trade.fee),
                    format_fixed(trade.price_usd, 4),
                    format_fixed(trade.fee_usd, 4),
                    format_fixed(trade.fx_rate, 6),
                    trade.fx_date.isoformat(),
                    trade.source_file,
                    trade.source_row,
                ]
            )


def write_pnl(path: Path, rows: list[PnlRow]) -> None:
    handle, writer = _open_writer(path)
    with handle:
        writer.writerow(PNL_HEADER)
        for row in rows:
            writer.writerow(
                [
                    row.ticker,
                    row.buys,
                    row.sells,
                    format_plain(row.quantity_bought),
                    format_plain(row.quantity_sold),
                    format_fixed(row.realized_pnl_usd, 2),
                    format_fixed(row.fees_usd, 2),
                    format_plain(row.open_quantity),
                ]
            )


def write_anomalies(path: Path, anomalies: list[Anomaly]) -> None:
    handle, writer = _open_writer(path)
    with handle:
        writer.writerow(ANOMALY_HEADER)
        for item in sorted(anomalies, key=lambda anomaly: anomaly.sort_key):
            writer.writerow(
                [item.source_file, item.source_row, item.reason, item.raw]
            )
