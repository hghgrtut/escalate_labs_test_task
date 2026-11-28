"""ECB reference rates via the Frankfurter API."""

from __future__ import annotations

import json
import urllib.request
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, DivisionByZero, InvalidOperation
from typing import Callable, Iterable

from .models import Trade

DEFAULT_BASE_URL = "https://api.frankfurter.dev/v1"
#: Enough history to cover a weekend plus a long holiday before the first trade.
LOOKBACK_DAYS = 10


class FxError(RuntimeError):
    """Raised when rates cannot be retrieved or do not cover the ledger."""


@dataclass(frozen=True, slots=True)
class FxRate:
    rate: Decimal  # USD per 1 unit of the trade currency
    rate_date: date


class FxClient:
    """Fetches one rate range per run, with a hard cap on HTTP calls."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        max_calls: int = 10,
        fetch: Callable[[str], bytes] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_calls = max_calls
        self.calls = 0
        self._fetch = fetch or self._http_fetch

    def _http_fetch(self, url: str) -> bytes:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "ledger-test-task/0.1 (+https://github.com/)"},
        )
        with urllib.request.urlopen(request, timeout=self.timeout) as response:
            return response.read()

    def _get(self, url: str) -> bytes:
        last_error: Exception | None = None
        for _attempt in range(2):  # one retry, still inside the call budget
            self.calls += 1
            if self.calls > self.max_calls:
                raise FxError(
                    f"FX HTTP call limit of {self.max_calls} exceeded"
                )
            try:
                return self._fetch(url)
            except Exception as exc:  # noqa: BLE001 - network layer
                last_error = exc
        raise FxError(f"FX request failed after retry: {last_error}") from last_error

    def get_rates(
        self, needed: Iterable[tuple[str, date]]
    ) -> dict[tuple[str, date], FxRate]:
        """Return a USD-per-unit rate for every needed (currency, UTC date).

        USD is handled by the caller and ignored here. Dates without a quote
        (weekends, holidays) fall back to the latest earlier quote.
        """
        wanted = {
            (currency.upper(), day)
            for currency, day in needed
            if currency.upper() != "USD"
        }
        if not wanted:
            return {}

        currencies = sorted({currency for currency, _ in wanted})
        first_day = min(day for _, day in wanted)
        last_day = max(day for _, day in wanted)
        start = first_day - timedelta(days=LOOKBACK_DAYS)
        url = (
            f"{self.base_url}/{start.isoformat()}..{last_day.isoformat()}"
            f"?base=USD&symbols={','.join(currencies)}"
        )
        body = self._get(url)

        try:
            document = json.loads(body, parse_float=Decimal)
            raw_rates = document["rates"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise FxError(f"unexpected FX response: {exc}") from exc
        if not isinstance(raw_rates, dict) or not raw_rates:
            raise FxError("FX response contains no rates")

        series: dict[str, list[tuple[date, Decimal]]] = {
            currency: [] for currency in currencies
        }
        for day_text, quotes in raw_rates.items():
            try:
                day = date.fromisoformat(day_text)
            except (TypeError, ValueError):
                continue
            if not isinstance(quotes, dict):
                continue
            for currency in currencies:
                quote = quotes.get(currency)
                if quote is None:
                    continue
                try:
                    per_usd = Decimal(quote)
                    if per_usd <= 0:
                        continue
                    series[currency].append((day, Decimal(1) / per_usd))
                except (InvalidOperation, DivisionByZero, ZeroDivisionError):
                    continue

        days: dict[str, list[date]] = {}
        for currency, points in series.items():
            points.sort(key=lambda item: item[0])
            if not points:
                raise FxError(f"FX response contains no rates for {currency}")
            days[currency] = [point[0] for point in points]

        result: dict[tuple[str, date], FxRate] = {}
        for currency, day in wanted:
            index = bisect_right(days[currency], day) - 1
            if index < 0:
                raise FxError(
                    f"no {currency} rate on or before {day.isoformat()}"
                )
            rate_day, rate = series[currency][index]
            result[(currency, day)] = FxRate(rate=rate, rate_date=rate_day)
        return result


def apply_rates(
    trades: Iterable[Trade], rates: dict[tuple[str, date], FxRate]
) -> None:
    """Fill USD fields on each trade. USD rows use rate 1 and their own date."""
    for trade in trades:
        if trade.currency == "USD":
            trade.fx_rate = Decimal(1)
            trade.fx_date = trade.executed_at.date()
        else:
            fx = rates[(trade.currency, trade.executed_at.date())]
            trade.fx_rate = fx.rate
            trade.fx_date = fx.rate_date
        trade.price_usd = trade.price * trade.fx_rate
        trade.fee_usd = trade.fee * trade.fx_rate
