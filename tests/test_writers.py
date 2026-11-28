"""Tests for number formatting and CSV writing."""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from ledger.models import Anomaly, PnlRow, Trade
from ledger.writers import (
    format_fixed,
    format_plain,
    write_anomalies,
    write_ledger,
    write_pnl,
)


def make_trade() -> Trade:
    return Trade(
        broker="B",
        source_file="broker_b.csv",
        source_row=2,
        executed_at=datetime(2026, 4, 1, tzinfo=timezone.utc),
        ticker="ASML",
        side="BUY",
        quantity=Decimal("78.00"),
        price=Decimal("1179.46"),
        currency="EUR",
        fee=Decimal("82.80"),
        price_usd=Decimal("1368.759352"),
        fee_usd=Decimal("96.089052"),
        fx_rate=Decimal("1.1604970"),
        fx_date=date(2026, 4, 1),
    )


class FormattingTest(unittest.TestCase):
    def test_format_plain(self) -> None:
        self.assertEqual(format_plain(Decimal("80.00")), "80")
        self.assertEqual(format_plain(Decimal("231.2900")), "231.29")
        self.assertEqual(format_plain(Decimal("0.000")), "0")
        self.assertEqual(format_plain(Decimal("1E+1")), "10")
        self.assertEqual(format_plain(Decimal("-0.00")), "0")

    def test_format_fixed_rounds_half_up(self) -> None:
        self.assertEqual(format_fixed(Decimal("1.005"), 2), "1.01")
        self.assertEqual(format_fixed(Decimal("2.675"), 2), "2.68")
        self.assertEqual(format_fixed(Decimal("0.00001"), 4), "0.0000")
        self.assertEqual(format_fixed(Decimal("-0.00001"), 2), "0.00")


class WriterTest(unittest.TestCase):
    def test_ledger_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.csv"
            write_ledger(path, [make_trade()])
            lines = path.read_text(encoding="utf-8").splitlines()

        self.assertEqual(
            lines[0],
            "trade_id,broker,executed_at_utc,ticker,side,quantity,price,currency,"
            "fee,price_usd,fee_usd,fx_rate,fx_date,source_file,source_row",
        )
        self.assertEqual(
            lines[1],
            "B-2,B,2026-04-01T00:00:00Z,ASML,BUY,78,1179.46,EUR,82.8,"
            "1368.7594,96.0891,1.160497,2026-04-01,broker_b.csv,2",
        )

    def test_pnl_row(self) -> None:
        row = PnlRow(
            ticker="AAPL",
            buys=2,
            sells=1,
            quantity_bought=Decimal("10"),
            quantity_sold=Decimal("4"),
            realized_pnl_usd=Decimal("37.005"),
            fees_usd=Decimal("3"),
            open_quantity=Decimal("6"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pnl.csv"
            write_pnl(path, [row])
            lines = path.read_text(encoding="utf-8").splitlines()

        self.assertEqual(
            lines[1], "AAPL,2,1,10,4,37.01,3.00,6"
        )

    def test_anomalies_are_sorted_by_file_and_numeric_row(self) -> None:
        items = [
            Anomaly("broker_c.json", 3, "bad_side", "c3"),
            Anomaly("broker_a.csv", 10, "duplicate", 'a,10'),
            Anomaly("broker_a.csv", 9, "duplicate", "a9"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "anomalies.csv"
            write_anomalies(path, items)
            lines = path.read_text(encoding="utf-8").splitlines()

        self.assertEqual(lines[0], "source_file,source_row,reason,raw")
        self.assertEqual(lines[1], "broker_a.csv,9,duplicate,a9")
        self.assertEqual(lines[2], 'broker_a.csv,10,duplicate,"a,10"')
        self.assertEqual(lines[3], "broker_c.json,3,bad_side,c3")


if __name__ == "__main__":
    unittest.main()
