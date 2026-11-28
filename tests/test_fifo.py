"""Tests for FIFO realized P&L."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from ledger.models import Trade
from ledger.pnl import compute

START = datetime(2026, 4, 1, tzinfo=timezone.utc)


def make_trade(
    *,
    side: str,
    quantity: str,
    price_usd: str,
    fee_usd: str = "0",
    ticker: str = "AAPL",
    row: int = 2,
    minutes: int = 0,
    source_file: str = "broker_a.csv",
) -> Trade:
    return Trade(
        broker="A",
        source_file=source_file,
        source_row=row,
        executed_at=START + timedelta(minutes=minutes),
        ticker=ticker,
        side=side,
        quantity=Decimal(quantity),
        price=Decimal("0"),
        currency="USD",
        fee=Decimal("0"),
        price_usd=Decimal(price_usd),
        fee_usd=Decimal(fee_usd),
        fx_rate=Decimal(1),
        fx_date=START.date(),
    )


class FifoTest(unittest.TestCase):
    def test_simple_buy_and_sell(self) -> None:
        rows, anomalies = compute(
            [
                make_trade(side="BUY", quantity="10", price_usd="100", fee_usd="1", minutes=0),
                make_trade(side="SELL", quantity="4", price_usd="110", fee_usd="2", minutes=1),
            ]
        )

        self.assertEqual(anomalies, [])
        row = rows[0]
        self.assertEqual(row.buys, 1)
        self.assertEqual(row.sells, 1)
        self.assertEqual(row.quantity_bought, Decimal("10"))
        self.assertEqual(row.quantity_sold, Decimal("4"))
        self.assertEqual(row.realized_pnl_usd, Decimal("37"))  # 4 * 10 - 1 - 2
        self.assertEqual(row.fees_usd, Decimal("3"))
        self.assertEqual(row.open_quantity, Decimal("6"))

    def test_fifo_consumes_oldest_lots_first(self) -> None:
        rows, _ = compute(
            [
                make_trade(side="BUY", quantity="5", price_usd="10", minutes=0),
                make_trade(side="BUY", quantity="5", price_usd="20", minutes=1),
                make_trade(side="SELL", quantity="8", price_usd="30", minutes=2),
            ]
        )

        row = rows[0]
        # 5 * (30-10) + 3 * (30-20) = 130
        self.assertEqual(row.realized_pnl_usd, Decimal("130"))
        self.assertEqual(row.open_quantity, Decimal("2"))
        self.assertEqual(row.quantity_sold, Decimal("8"))

    def test_sell_exceeds_holdings_is_kept_but_unmatched_is_excluded(self) -> None:
        rows, anomalies = compute(
            [
                make_trade(side="BUY", quantity="2", price_usd="10", minutes=0),
                make_trade(side="SELL", quantity="5", price_usd="20", fee_usd="1", minutes=1),
            ]
        )

        row = rows[0]
        self.assertEqual(row.realized_pnl_usd, Decimal("19"))  # 2 * 10 - 1
        self.assertEqual(row.quantity_sold, Decimal("5"))
        self.assertEqual(row.open_quantity, Decimal("0"))
        self.assertEqual(len(anomalies), 1)
        self.assertEqual(anomalies[0].reason, "sell_exceeds_holdings")

    def test_sell_without_any_holding(self) -> None:
        rows, anomalies = compute(
            [make_trade(side="SELL", quantity="5", price_usd="10", fee_usd="1")]
        )

        row = rows[0]
        self.assertEqual(row.buys, 0)
        self.assertEqual(row.sells, 1)
        self.assertEqual(row.quantity_bought, Decimal("0"))
        self.assertEqual(row.realized_pnl_usd, Decimal("-1"))
        self.assertEqual(row.open_quantity, Decimal("0"))
        self.assertEqual([item.reason for item in anomalies], ["sell_exceeds_holdings"])

    def test_fees_include_every_ledger_row_of_the_ticker(self) -> None:
        rows, _ = compute(
            [
                make_trade(side="BUY", quantity="1", price_usd="100", fee_usd="1.5", minutes=0),
                make_trade(side="SELL", quantity="1", price_usd="110", fee_usd="2.5", minutes=1),
            ]
        )
        row = rows[0]
        self.assertEqual(row.fees_usd, Decimal("4"))
        self.assertEqual(row.realized_pnl_usd, Decimal("6"))  # 10 - 4

    def test_rows_are_sorted_by_ticker_and_kept_separate(self) -> None:
        rows, _ = compute(
            [
                make_trade(side="BUY", quantity="1", price_usd="10", ticker="MSFT", row=2),
                make_trade(side="BUY", quantity="1", price_usd="10", ticker="AAPL", row=3),
            ]
        )
        self.assertEqual([row.ticker for row in rows], ["AAPL", "MSFT"])


if __name__ == "__main__":
    unittest.main()
