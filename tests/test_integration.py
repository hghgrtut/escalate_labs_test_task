"""End-to-end run on the provided data, with frozen FX rates."""

from __future__ import annotations

import csv
import io
import tempfile
import unittest
from pathlib import Path

from ledger.cli import run
from ledger.fx import FxClient

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "fx_response.json"

EXPECTED_ANOMALIES = [
    ("broker_a.csv", 8, "duplicate"),
    ("broker_a.csv", 33, "bad_date"),
    ("broker_a.csv", 43, "duplicate"),
    ("broker_a.csv", 45, "non_positive_quantity"),
    ("broker_a.csv", 49, "duplicate"),
    ("broker_b.csv", 15, "non_positive_price"),
    ("broker_b.csv", 40, "unknown_currency"),
    ("broker_b.csv", 42, "missing_ticker"),
    ("broker_c.json", 7, "duplicate"),
    ("broker_c.json", 9, "duplicate"),
    ("broker_c.json", 10, "duplicate"),
    ("broker_c.json", 13, "sell_exceeds_holdings"),
    ("broker_c.json", 19, "unparseable_number"),
    ("broker_c.json", 24, "bad_side"),
]

EXPECTED_OPEN_QUANTITY = {
    "AAPL": "450",
    "ADS": "27",
    "ASML": "16",
    "AZN": "60",
    "CDR": "46",
    "MSFT": "274",
    "NESN": "151",
    "NVDA": "96",
    "SAP": "84",
    "TSLA": "25",
}


class IntegrationTest(unittest.TestCase):
    def test_provided_data_matches_committed_output(self) -> None:
        payload = FIXTURE.read_bytes()
        client = FxClient(fetch=lambda _url: payload)

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            summary = run(ROOT / "data", out_dir, fx_client=client, verbose=False)

            self.assertEqual(summary["kept"], 159)
            self.assertEqual(summary["anomalies"], 14)
            self.assertEqual(summary["duplicates"], 6)
            self.assertEqual(summary["sell_exceeds_holdings"], 1)
            self.assertEqual(summary["fx_calls"], 1)

            anomaly_text = (out_dir / "anomalies.csv").read_text(encoding="utf-8")
            anomaly_rows = list(csv.reader(io.StringIO(anomaly_text)))
            self.assertEqual(anomaly_rows[0], ["source_file", "source_row", "reason", "raw"])
            actual = [(row[0], int(row[1]), row[2]) for row in anomaly_rows[1:]]
            self.assertEqual(actual, EXPECTED_ANOMALIES)

            pnl_rows = {}
            for line in (out_dir / "pnl.csv").read_text(encoding="utf-8").splitlines()[1:]:
                fields = line.split(",")
                pnl_rows[fields[0]] = fields[7]
            self.assertEqual(pnl_rows, EXPECTED_OPEN_QUANTITY)

            for name in ("ledger.csv", "pnl.csv", "anomalies.csv"):
                self.assertEqual(
                    (out_dir / name).read_bytes(),
                    (ROOT / "output" / name).read_bytes(),
                    f"{name} differs from the committed snapshot",
                )

    def test_missing_input_is_fatal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty"
            empty.mkdir()
            with self.assertRaises(FileNotFoundError):
                run(empty, Path(tmp) / "out", fx_client=FxClient(fetch=lambda _url: b"{}"), verbose=False)


if __name__ == "__main__":
    unittest.main()
