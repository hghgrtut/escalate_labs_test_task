"""Tests for duplicate detection and ledger ordering."""

from __future__ import annotations

import unittest
from datetime import datetime
from decimal import Decimal

from ledger.models import Trade
from ledger.validate import dedupe, sort_trades


def make_trade(
    *,
    source_row: int = 2,
    executed_at: str = "2026-04-01T00:00:00+00:00",
    broker: str = "A",
    ticker: str = "AAPL",
    side: str = "BUY",
    quantity: str = "10",
    price: str = "100",
) -> Trade:
    return Trade(
        broker=broker,
        source_file=f"broker_{broker.lower()}.csv",
        source_row=source_row,
        executed_at=datetime.fromisoformat(executed_at),
        ticker=ticker,
        side=side,
        quantity=Decimal(quantity),
        price=Decimal(price),
        currency="USD",
        fee=Decimal("0"),
        raw=f"row-{source_row}",
    )


class DedupeTest(unittest.TestCase):
    def test_exact_copy_is_dropped(self) -> None:
        kept, anomalies = dedupe([make_trade(source_row=2), make_trade(source_row=3)])
        self.assertEqual([trade.source_row for trade in kept], [2])
        self.assertEqual(len(anomalies), 1)
        self.assertEqual(anomalies[0].reason, "duplicate")
        self.assertEqual(anomalies[0].raw, "row-3")

    def test_within_one_second_is_duplicate(self) -> None:
        kept, anomalies = dedupe(
            [
                make_trade(source_row=2, executed_at="2026-04-13T10:49:02+00:00"),
                make_trade(source_row=3, executed_at="2026-04-13T10:49:03+00:00"),
            ]
        )
        self.assertEqual(len(kept), 1)
        self.assertEqual(len(anomalies), 1)

    def test_two_seconds_apart_is_not_duplicate(self) -> None:
        kept, anomalies = dedupe(
            [
                make_trade(source_row=2, executed_at="2026-04-13T10:49:02+00:00"),
                make_trade(source_row=3, executed_at="2026-04-13T10:49:04+00:00"),
            ]
        )
        self.assertEqual(len(kept), 2)
        self.assertEqual(anomalies, [])

    def test_different_quantity_or_broker_is_not_duplicate(self) -> None:
        kept, anomalies = dedupe(
            [
                make_trade(source_row=2, quantity="10"),
                make_trade(source_row=3, quantity="11"),
                make_trade(source_row=4, broker="B"),
                make_trade(source_row=5, ticker="MSFT"),
                make_trade(source_row=6, side="SELL"),
            ]
        )
        self.assertEqual(len(kept), 5)
        self.assertEqual(anomalies, [])

    def test_chain_collapses_only_within_one_second_of_kept_row(self) -> None:
        kept, anomalies = dedupe(
            [
                make_trade(source_row=2, executed_at="2026-04-13T10:49:02+00:00"),
                make_trade(source_row=3, executed_at="2026-04-13T10:49:03+00:00"),
                make_trade(source_row=4, executed_at="2026-04-13T10:49:04+00:00"),
            ]
        )
        self.assertEqual([trade.source_row for trade in kept], [2, 4])
        self.assertEqual([item.source_row for item in anomalies], [3])


class SortTest(unittest.TestCase):
    def test_timestamp_then_plain_string_trade_id(self) -> None:
        trades = [
            make_trade(source_row=2, executed_at="2026-04-02T00:00:00+00:00"),
            make_trade(source_row=10, executed_at="2026-04-01T00:00:00+00:00"),
            make_trade(source_row=9, executed_at="2026-04-01T00:00:00+00:00"),
        ]
        ordered = sort_trades(trades)
        self.assertEqual([trade.trade_id for trade in ordered], ["A-10", "A-9", "A-2"])


if __name__ == "__main__":
    unittest.main()
