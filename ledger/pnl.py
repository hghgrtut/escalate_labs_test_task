"""FIFO realized P&L per ticker across all brokers."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from decimal import Decimal

from .models import Anomaly, PnlRow, Trade


@dataclass(slots=True)
class _Stats:
    buys: int = 0
    sells: int = 0
    quantity_bought: Decimal = field(default_factory=lambda: Decimal(0))
    quantity_sold: Decimal = field(default_factory=lambda: Decimal(0))
    matched_sold: Decimal = field(default_factory=lambda: Decimal(0))
    matched_pnl: Decimal = field(default_factory=lambda: Decimal(0))
    fees: Decimal = field(default_factory=lambda: Decimal(0))


def compute(trades: list[Trade]) -> tuple[list[PnlRow], list[Anomaly]]:
    """Walk the sorted ledger once: match sells FIFO and collect per-ticker stats."""
    lots: dict[str, deque[list[Decimal]]] = {}
    stats: dict[str, _Stats] = {}
    anomalies: list[Anomaly] = []

    for trade in trades:
        if trade.price_usd is None or trade.fee_usd is None:
            raise ValueError("FX rates must be applied before computing P&L")

        ticker = trade.ticker
        current = stats.setdefault(ticker, _Stats())
        current.fees += trade.fee_usd

        if trade.side == "BUY":
            current.buys += 1
            current.quantity_bought += trade.quantity
            lots.setdefault(ticker, deque()).append([trade.quantity, trade.price_usd])
            continue

        current.sells += 1
        current.quantity_sold += trade.quantity

        remaining = trade.quantity
        queue = lots.get(ticker)
        while remaining > 0 and queue:
            lot = queue[0]
            take = min(remaining, lot[0])
            current.matched_pnl += take * (trade.price_usd - lot[1])
            current.matched_sold += take
            lot[0] -= take
            remaining -= take
            if lot[0] == 0:
                queue.popleft()

        if remaining > 0:
            anomalies.append(
                Anomaly(
                    source_file=trade.source_file,
                    source_row=trade.source_row,
                    reason="sell_exceeds_holdings",
                    raw=trade.raw,
                )
            )

    rows = [
        PnlRow(
            ticker=ticker,
            buys=current.buys,
            sells=current.sells,
            quantity_bought=current.quantity_bought,
            quantity_sold=current.quantity_sold,
            realized_pnl_usd=current.matched_pnl - current.fees,
            fees_usd=current.fees,
            open_quantity=current.quantity_bought - current.matched_sold,
        )
        for ticker, current in stats.items()
    ]
    rows.sort(key=lambda row: row.ticker)
    return rows, anomalies
