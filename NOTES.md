# Notes

## What this is

A zero-dependency Python 3.11+ CLI that merges three messy broker exports
(`data/broker_a.csv`, `data/broker_b.csv`, `data/broker_c.json`) into one USD
ledger, computes FIFO realized P&L per ticker and reports every data problem.

```bash
python -m ledger --input data/ --out output/
python -m unittest discover -s tests -v
```

Outputs: `output/ledger.csv`, `output/pnl.csv`, `output/anomalies.csv`.

## What the provided data forced

- `broker_a.csv` has a UTF-8 BOM, CRLF-free but with two completely blank lines
  (36–37) that still matter for `source_row`, a `13/45/2026` date, a zero
  quantity and three exact duplicate rows.
- `broker_b.csv` is semicolon separated, uses `DD.MM.YYYY`, decimal commas,
  non-breaking-friendly space thousands (`1 179,46`), exchange suffixes
  (`.NL/.DE/.CH/.PL/.US`), a ticker padded with spaces (` sap.de `), one
  negative price, one unknown currency (`XYZ`) and one missing ticker.
- `broker_c.json` stores orders with nested fills: quantities are strings,
  `fill_id` values repeat, sides are `BUY/buy/B/S/Sell`, one timestamp has a
  `+02:00` offset (which changes its UTC date), one quantity is `"1O"`, one side
  is `"hold"`, and one TSLA sell (50) exceeds the 30 shares held at that point.
- ECB has no quote for 2026-04-03 / 04-06 / 05-01 and none on weekends, so the
  FX fallback to the latest earlier business day is exercised by the real data
  (e.g. a 06.04 trade uses the 02.04 rate).

## Deliberate interpretations

These are the places where the task allows more than one reading. The choice is
documented here so it can be reviewed rather than guessed at.

1. **Duplicates.** Rows are inspected in source order (A lines, B lines, C fills)
   and only already kept rows participate. A row is a duplicate when broker,
   ticker, side, quantity and price are equal and `|Δt| ≤ 1 s` (inclusive).
   This keeps C fills 6, 9 and 10 out: 9 and 10 are 1 s after the kept fill 6.
   A later copy 2 s after the first is *not* a duplicate under this reading.
2. **Validation precedence** (only relevant if one row has several problems):
   `bad_date → missing_ticker → bad_side → unknown_currency →
   unparseable_number → non_positive_quantity → non_positive_price`.
3. **Blank CSV lines** are skipped silently (the task defines no `blank_line`
   reason) but are included in physical line numbering.
4. **Ticker suffix**: everything from the last dot is removed (`AAPL.US → AAPL`).
   This would also shorten tickers such as `BRK.B`; there are none in the data.
5. **Missing fee** means absent/empty/null and becomes `0`. A non-empty but
   unparseable fee is `unparseable_number`.
6. **Dates and times.** A is `MM/DD/YYYY`, B is `DD.MM.YYYY`, both at
   `T00:00:00Z`. C timestamps are ISO 8601; naive values are treated as UTC and
   fractional seconds are truncated to whole seconds.
7. **`raw` for JSON** is the fill re-serialised as compact JSON (the original
   bytes of a single fill are not addressable after parsing).
8. **Anomaly order** is file A → B → C, then numeric `source_row`.
9. **Rounding** happens only when writing, with `Decimal` and `ROUND_HALF_UP`:
   `fx_rate` 6 decimals, `price_usd`/`fee_usd` 4, money in `pnl.csv` 2.
   Original quantity/price/fee are written as normalised decimals without
   trailing zeros (`80`, `231.29`, `1`).
10. **P&L fees** include every kept ledger row of the ticker, including a sell
    whose unmatched part was excluded from the FIFO match.
11. **Ledger sorting** is `(executed_at_utc, trade_id)` with `trade_id` compared
    as a plain string, so same-second `A-10` sorts before `A-9`.
12. **USD rows** never hit the network: `fx_rate = 1` and `fx_date` is their own
    UTC date.

## FX details

- One range request per run:
  `GET /v1/{min_date - 10 days}..{max_date}?base=USD&symbols=...`.
  Only currencies actually present in the ledger are requested.
- Frankfurter returns currency units per 1 USD, so `fx_rate = 1 / quote`.
- Missing dates fall back to the latest earlier quote inside the same response;
  `fx_date` is the date of the quote actually used.
- Hard cap of 10 HTTP calls (one retry allowed); the real run uses exactly one.
- No runtime cache (a deliberate choice for this task). Tests replay a frozen
  snapshot in `tests/fixtures/fx_response.json`; that file is test data, not a
  runtime cache.

## Result on the provided data

- 172 source rows parsed (A 63 non-blank data lines, B 54, C 55 fills).
- **159 kept trades**, 14 anomalies: 6 duplicates, 7 invalid rows and
  1 `sell_exceeds_holdings` (C fill 13: TSLA SELL 50, 20 unmatched).
- 10 tickers; open quantities: AAPL 450, ADS 27, ASML 16, AZN 60, CDR 46,
  MSFT 274, NESN 151, NVDA 96, SAP 84, TSLA 25.
- `python -m unittest discover -s tests -v` → 39 tests, no network.

## What I would do next

1. Add CI (GitHub Actions) running the tests on Python 3.11/3.12 plus `ruff`.
2. Add `ruff`/`mypy`/pre-commit to catch regressions before review.
3. Optional `--offline`/FX snapshot mode (explicitly left out of this run).
4. Atomic output writes (temp file + rename) so a crash never leaves half a CSV.
5. Support quoted CSV fields that contain real newlines; also stream large files.
6. Make broker/currency/exchange-suffix configuration data-driven.
7. Add property-based tests (hypothesis) for FIFO and dedupe edge cases.
8. Richer anomaly context without changing the required CSV schema (e.g. a
   sidecar report or `--summary-json`).
9. Retry/backoff with jitter and a descriptive User-Agent.
10. Dockerfile + LICENSE for easier review.

## Time spent

Approximately **1.5–2 hours of agent-assisted implementation**, including:

| Stage | Rough time |
|---|---|
| Reading data + writing the plan | 20 min |
| Installing Python 3.12 and scaffolding | 10 min |
| Parsers + validation + dedupe | 30 min |
| FX + FIFO + writers + CLI | 25 min |
| Tests, fixture and output snapshot | 20 min |
| Docs and review | 10 min |

The initial plan is kept outside the repo (in the agent's plan folder); this
file is the deliverable summary.
