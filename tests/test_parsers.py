"""Tests for the three broker parsers."""

from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from ledger.models import Anomaly, Trade
from ledger.parsers import broker_a, broker_b, broker_c


def write_text(tmp: str, name: str, text: str, encoding: str = "utf-8") -> Path:
    path = Path(tmp) / name
    path.write_text(text, encoding=encoding)
    return path


class BrokerATest(unittest.TestCase):
    HEADER = "Date,Symbol,Side,Quantity,Price,Commission\n"

    def test_parses_valid_row_and_bom(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(
                tmp,
                "broker_a.csv",
                self.HEADER + "04/01/2026,AAPL,BUY,80,231.29,1.00\n",
                encoding="utf-8-sig",
            )
            rows = broker_a.parse(path)

        self.assertEqual(len(rows), 1)
        trade = rows[0]
        self.assertIsInstance(trade, Trade)
        assert isinstance(trade, Trade)
        self.assertEqual(trade.trade_id, "A-2")
        self.assertEqual(trade.executed_at, datetime(2026, 4, 1, tzinfo=timezone.utc))
        self.assertEqual(trade.ticker, "AAPL")
        self.assertEqual(trade.side, "BUY")
        self.assertEqual(trade.quantity, Decimal("80"))
        self.assertEqual(trade.price, Decimal("231.29"))
        self.assertEqual(trade.currency, "USD")
        self.assertEqual(trade.fee, Decimal("1.00"))

    def test_blank_lines_are_counted_in_source_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(
                tmp,
                "broker_a.csv",
                self.HEADER
                + "04/01/2026,AAPL,BUY,80,231.29,1.00\n"
                + "\n"
                + "\n"
                + "04/02/2026,AAPL,SELL,28,236.37,1.00\n",
            )
            rows = broker_a.parse(path)

        self.assertEqual([row.source_row for row in rows], [2, 5])

    def test_bad_date(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(tmp, "broker_a.csv", self.HEADER + "13/45/2026,NVDA,BUY,12,148.24,1.00\n")
            rows = broker_a.parse(path)
        self.assertIsInstance(rows[0], Anomaly)
        assert isinstance(rows[0], Anomaly)
        self.assertEqual(rows[0].reason, "bad_date")

    def test_non_positive_quantity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(tmp, "broker_a.csv", self.HEADER + "05/12/2026,AAPL,BUY,0,249.38,1.00\n")
            rows = broker_a.parse(path)
        self.assertIsInstance(rows[0], Anomaly)
        assert isinstance(rows[0], Anomaly)
        self.assertEqual(rows[0].reason, "non_positive_quantity")

    def test_non_positive_price_and_bad_side(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(
                tmp,
                "broker_a.csv",
                self.HEADER
                + "05/12/2026,AAPL,BUY,10,-1,1.00\n"
                + "05/12/2026,AAPL,HOLD,10,1,1.00\n",
            )
            rows = broker_a.parse(path)
        self.assertEqual([row.reason for row in rows], ["non_positive_price", "bad_side"])

    def test_missing_fee_is_zero_and_short_row_is_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(
                tmp,
                "broker_a.csv",
                self.HEADER
                + "05/12/2026,AAPL,BUY,10,10,\n"
                + "05/12/2026,AAPL,SELL,10,10\n",
            )
            rows = broker_a.parse(path)

        trade, bad = rows
        self.assertIsInstance(trade, Trade)
        assert isinstance(trade, Trade)
        self.assertEqual(trade.fee, Decimal("0"))
        self.assertIsInstance(bad, Anomaly)
        self.assertEqual(bad.reason, "unparseable_number")


class BrokerBTest(unittest.TestCase):
    HEADER = "Trade Date;Instrument;Direction;Quantity;Price;Currency;Fee\n"

    def test_parses_eu_style_row(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(
                tmp,
                "broker_b.csv",
                self.HEADER + "01.04.2026;ASML.NL;Buy;78;1 179,46;EUR;82,80\n",
            )
            rows = broker_b.parse(path)

        trade = rows[0]
        self.assertIsInstance(trade, Trade)
        assert isinstance(trade, Trade)
        self.assertEqual(trade.executed_at, datetime(2026, 4, 1, tzinfo=timezone.utc))
        self.assertEqual(trade.ticker, "ASML")
        self.assertEqual(trade.side, "BUY")
        self.assertEqual(trade.quantity, Decimal("78"))
        self.assertEqual(trade.price, Decimal("1179.46"))
        self.assertEqual(trade.fee, Decimal("82.80"))
        self.assertEqual(trade.currency, "EUR")

    def test_ticker_spaces_and_empty_fee(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(
                tmp,
                "broker_b.csv",
                self.HEADER + "14.04.2026; sap.de ;Sell;23;239,50;EUR;\n",
            )
            rows = broker_b.parse(path)

        trade = rows[0]
        assert isinstance(trade, Trade)
        self.assertEqual(trade.ticker, "SAP")
        self.assertEqual(trade.side, "SELL")
        self.assertEqual(trade.fee, Decimal("0"))

    def test_dot_thousands_and_comma_decimal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(
                tmp,
                "broker_b.csv",
                self.HEADER + "01.04.2026;X.NL;Buy;1;1.179,46;EUR;0,5\n",
            )
            rows = broker_b.parse(path)
        trade = rows[0]
        assert isinstance(trade, Trade)
        self.assertEqual(trade.price, Decimal("1179.46"))
        self.assertEqual(trade.fee, Decimal("0.5"))

    def test_invalid_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(
                tmp,
                "broker_b.csv",
                self.HEADER
                + "16.04.2026;ASML.NL;Buy;3;-5;EUR;2,50\n"
                + "11.05.2026;SAP.DE;Buy;7;277,83;XYZ;2,50\n"
                + "12.05.2026;;Sell;10;279,58;EUR;2,50\n"
                + "01.04.2026;SAP.DE;Buy;1;10,00;EUR;1,00\n",
            )
            rows = broker_b.parse(path)

        self.assertEqual(
            [row.reason for row in rows if isinstance(row, Anomaly)],
            ["non_positive_price", "unknown_currency", "missing_ticker"],
        )
        self.assertEqual(len([row for row in rows if isinstance(row, Trade)]), 1)


class BrokerCTest(unittest.TestCase):
    def _document(self) -> dict:
        return {
            "orders": [
                {
                    "order_id": "C-1",
                    "symbol": "MSFT",
                    "side": "BUY",
                    "currency": "USD",
                    "fills": [
                        {
                            "fill_id": "C-1-1",
                            "executed_at": "2026-04-13T12:49:02+02:00",
                            "quantity": "10",
                            "price": 411.57,
                            "fee": 5.6,
                        },
                        {
                            "fill_id": "C-1-2",
                            "executed_at": "2026-04-13T12:49:03Z",
                            "quantity": 5,
                            "price": "411.57",
                        },
                    ],
                },
                {
                    "order_id": "C-2",
                    "symbol": "azn.uk",
                    "side": "S",
                    "currency": "GBP",
                    "fills": [
                        {
                            "fill_id": "C-2-1",
                            "executed_at": "2026-04-13T10:49:02Z",
                            "quantity": "1O",
                            "price": 100.12,
                            "fee": 0.1,
                        }
                    ],
                },
            ]
        }

    def test_fill_numbering_offsets_and_missing_fee(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(tmp, "broker_c.json", json.dumps(self._document()))
            rows = broker_c.parse(path)

        first, second, third = rows
        assert isinstance(first, Trade)
        self.assertEqual(first.source_row, 1)
        self.assertEqual(first.executed_at, datetime(2026, 4, 13, 10, 49, 2, tzinfo=timezone.utc))
        self.assertEqual(first.fee, Decimal("5.6"))
        self.assertIn('"fill_id":"C-1-1"', first.raw)

        assert isinstance(second, Trade)
        self.assertEqual(second.source_row, 2)
        self.assertEqual(second.quantity, Decimal("5"))
        self.assertEqual(second.fee, Decimal("0"))
        self.assertEqual(second.executed_at, datetime(2026, 4, 13, 12, 49, 3, tzinfo=timezone.utc))

        assert isinstance(third, Anomaly)
        self.assertEqual(third.source_row, 3)
        self.assertEqual(third.reason, "unparseable_number")

    def test_bad_side_and_missing_ticker(self) -> None:
        document = self._document()
        document["orders"][0]["side"] = "hold"
        document["orders"][1]["symbol"] = ""
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(tmp, "broker_c.json", json.dumps(document))
            rows = broker_c.parse(path)

        reasons = [row.reason for row in rows if isinstance(row, Anomaly)]
        self.assertEqual(reasons, ["bad_side", "bad_side", "missing_ticker"])

    def test_bad_date_and_unknown_currency(self) -> None:
        document = self._document()
        document["orders"][0]["fills"][0]["executed_at"] = "not-a-date"
        document["orders"][1]["currency"] = "XYZ"
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(tmp, "broker_c.json", json.dumps(document))
            rows = broker_c.parse(path)

        reasons = [row.reason for row in rows if isinstance(row, Anomaly)]
        self.assertEqual(reasons, ["bad_date", "unknown_currency"])

    def test_invalid_json_is_fatal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = write_text(tmp, "broker_c.json", "{not json")
            with self.assertRaises(ValueError):
                broker_c.parse(path)


if __name__ == "__main__":
    unittest.main()
