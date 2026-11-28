"""Tests for the Frankfurter FX client and rate application."""

from __future__ import annotations

import json
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal

from ledger.fx import FxClient, FxError, FxRate, apply_rates
from ledger.models import Trade

PAYLOAD = {
    "amount": 1.0,
    "base": "USD",
    "start_date": "2026-03-22",
    "end_date": "2026-04-10",
    "rates": {
        "2026-04-01": {"CHF": 0.8, "EUR": 0.9, "PLN": 4.0},
        "2026-04-10": {"CHF": 0.9, "EUR": 1.0, "PLN": 5.0},
    },
}


class FakeFetch:
    def __init__(self, payload: dict | None = None, error: Exception | None = None) -> None:
        self.payload = payload if payload is not None else PAYLOAD
        self.error = error
        self.urls: list[str] = []

    def __call__(self, url: str) -> bytes:
        self.urls.append(url)
        if self.error is not None:
            raise self.error
        return json.dumps(self.payload).encode("utf-8")


class FxClientTest(unittest.TestCase):
    def test_inverts_rate_and_falls_back_to_latest_earlier_date(self) -> None:
        fetch = FakeFetch()
        client = FxClient(fetch=fetch)

        rates = client.get_rates(
            [
                ("EUR", date(2026, 4, 1)),
                ("EUR", date(2026, 4, 6)),  # holiday: uses 2026-04-01
                ("PLN", date(2026, 4, 10)),
            ]
        )

        self.assertEqual(client.calls, 1)
        self.assertEqual(rates[("EUR", date(2026, 4, 1))].rate, Decimal(1) / Decimal("0.9"))
        self.assertEqual(rates[("EUR", date(2026, 4, 6))].rate_date, date(2026, 4, 1))
        self.assertEqual(rates[("PLN", date(2026, 4, 10))].rate, Decimal(1) / Decimal("5.0"))

        # One request covers the whole min..max range with a 10-day lookback.
        self.assertEqual(len(fetch.urls), 1)
        self.assertIn("/2026-03-22..2026-04-10?", fetch.urls[0])
        self.assertIn("base=USD", fetch.urls[0])
        self.assertIn("symbols=EUR,PLN", fetch.urls[0])

    def test_usd_only_makes_no_request(self) -> None:
        fetch = FakeFetch()
        client = FxClient(fetch=fetch)
        self.assertEqual(client.get_rates([("USD", date(2026, 4, 1))]), {})
        self.assertEqual(client.calls, 0)
        self.assertEqual(fetch.urls, [])

    def test_missing_coverage_raises(self) -> None:
        client = FxClient(fetch=FakeFetch())
        with self.assertRaises(FxError):
            client.get_rates([("EUR", date(2026, 3, 1))])

    def test_network_failure_is_retried_then_raises(self) -> None:
        fetch = FakeFetch(error=OSError("boom"))
        client = FxClient(fetch=fetch)
        with self.assertRaises(FxError):
            client.get_rates([("EUR", date(2026, 4, 1))])
        self.assertEqual(client.calls, 2)

    def test_call_limit(self) -> None:
        client = FxClient(fetch=FakeFetch(error=OSError("boom")), max_calls=1)
        with self.assertRaises(FxError):
            client.get_rates([("EUR", date(2026, 4, 1))])


def make_trade(currency: str, price: str = "10", fee: str = "1") -> Trade:
    return Trade(
        broker="B",
        source_file="broker_b.csv",
        source_row=2,
        executed_at=datetime(2026, 4, 1, tzinfo=timezone.utc),
        ticker="AAA",
        side="BUY",
        quantity=Decimal("1"),
        price=Decimal(price),
        currency=currency,
        fee=Decimal(fee),
    )


class ApplyRatesTest(unittest.TestCase):
    def test_usd_passthrough_and_converted_trade(self) -> None:
        usd = make_trade("USD")
        eur = make_trade("EUR", price="100", fee="2")

        rates = {
            ("EUR", date(2026, 4, 1)): FxRate(
                rate=Decimal("1.25"), rate_date=date(2026, 4, 1)
            )
        }
        apply_rates([usd, eur], rates)

        self.assertEqual(usd.fx_rate, Decimal(1))
        self.assertEqual(usd.fx_date, date(2026, 4, 1))
        self.assertEqual(usd.price_usd, Decimal("10"))
        self.assertEqual(usd.fee_usd, Decimal("1"))

        self.assertEqual(eur.fx_rate, Decimal("1.25"))
        self.assertEqual(eur.price_usd, Decimal("125.00"))
        self.assertEqual(eur.fee_usd, Decimal("2.50"))


if __name__ == "__main__":
    unittest.main()
