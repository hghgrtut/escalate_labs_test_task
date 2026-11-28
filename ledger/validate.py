"""Validation-adjacent pipeline steps: duplicate detection and ordering."""

from __future__ import annotations

from datetime import datetime

from .models import Anomaly, Trade

#: A trade is a duplicate when the same broker/ticker/side/quantity/price row
#: is within one second of an already kept row.
DEDUPE_WINDOW_SECONDS = 1.0


def dedupe(trades: list[Trade]) -> tuple[list[Trade], list[Anomaly]]:
    """Keep the first occurrence of each logical trade, flag the rest.

    Rows are inspected in their original source order. Only already kept rows
    participate, so a chain of copies collapses onto the first one.
    """
    kept: list[Trade] = []
    anomalies: list[Anomaly] = []
    seen: dict[tuple[object, ...], list[datetime]] = {}

    for trade in trades:
        key = (
            trade.broker,
            trade.ticker,
            trade.side,
            trade.quantity,
            trade.price,
        )
        timestamps = seen.get(key)
        if timestamps is not None and any(
            abs((trade.executed_at - kept_at).total_seconds()) <= DEDUPE_WINDOW_SECONDS
            for kept_at in timestamps
        ):
            anomalies.append(
                Anomaly(
                    source_file=trade.source_file,
                    source_row=trade.source_row,
                    reason="duplicate",
                    raw=trade.raw,
                )
            )
            continue

        seen.setdefault(key, []).append(trade.executed_at)
        kept.append(trade)

    return kept, anomalies


def sort_trades(trades: list[Trade]) -> list[Trade]:
    """Ledger order: UTC timestamp, then trade_id compared as a plain string."""
    return sorted(trades, key=lambda trade: (trade.executed_at, trade.trade_id))
