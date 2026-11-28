"""Core data models shared by parsers, validation and output writers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

#: Sort order used for ``anomalies.csv`` (broker order, then source row).
SOURCE_ORDER = {"broker_a.csv": 0, "broker_b.csv": 1, "broker_c.json": 2}


@dataclass(slots=True)
class Trade:
    """A parsed, valid trade in its original currency."""

    broker: str
    source_file: str
    source_row: int
    executed_at: datetime  # always timezone-aware, UTC
    ticker: str
    side: str  # "BUY" or "SELL"
    quantity: Decimal
    price: Decimal
    currency: str
    fee: Decimal
    raw: str = ""

    # Filled in by the FX conversion step.
    fx_rate: Decimal | None = None
    price_usd: Decimal | None = None
    fee_usd: Decimal | None = None
    fx_date: date | None = None

    @property
    def trade_id(self) -> str:
        return f"{self.broker}-{self.source_row}"


@dataclass(slots=True)
class Anomaly:
    """A dropped or flagged source row."""

    source_file: str
    source_row: int
    reason: str
    raw: str

    @property
    def sort_key(self) -> tuple[int, int, str]:
        return (SOURCE_ORDER.get(self.source_file, 99), self.source_row, self.reason)


@dataclass(slots=True)
class PnlRow:
    """One row of ``pnl.csv``."""

    ticker: str
    buys: int
    sells: int
    quantity_bought: Decimal
    quantity_sold: Decimal
    realized_pnl_usd: Decimal
    fees_usd: Decimal
    open_quantity: Decimal
