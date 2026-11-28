# Ledger

Merge broker A/B/C exports into one USD ledger with FIFO P&L.

Requires Python 3.11+ (standard library only).

    python -m ledger --input data/ --out output/

Writes `output/ledger.csv`, `output/pnl.csv`, `output/anomalies.csv`.
Tests: `python -m unittest discover -s tests -v`
