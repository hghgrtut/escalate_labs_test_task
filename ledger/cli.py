"""Command line interface: ``python -m ledger --input data/ --out output/``."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .fx import DEFAULT_BASE_URL, FxClient, apply_rates
from .models import Anomaly, Trade
from .parsers import broker_a, broker_b, broker_c
from .pnl import compute
from .validate import dedupe, sort_trades
from .writers import write_anomalies, write_ledger, write_pnl

PARSERS = (
    (broker_a.FILE_NAME, broker_a.parse),
    (broker_b.FILE_NAME, broker_b.parse),
    (broker_c.FILE_NAME, broker_c.parse),
)


def run(
    input_dir: Path,
    out_dir: Path,
    *,
    fx_client: FxClient | None = None,
    verbose: bool = True,
) -> dict[str, object]:
    """Parse, validate, convert and write the three outputs."""
    trades: list[Trade] = []
    anomalies: list[Anomaly] = []

    for file_name, parse in PARSERS:
        path = input_dir / file_name
        if not path.is_file():
            raise FileNotFoundError(f"missing input file: {path}")
        for item in parse(path):
            if isinstance(item, Trade):
                trades.append(item)
            else:
                anomalies.append(item)

    parsed_count = len(trades) + len(anomalies)

    kept, duplicate_anomalies = dedupe(trades)
    anomalies.extend(duplicate_anomalies)
    kept = sort_trades(kept)

    client = fx_client or FxClient()
    needed = {
        (trade.currency, trade.executed_at.date())
        for trade in kept
        if trade.currency != "USD"
    }
    rates = client.get_rates(needed)
    apply_rates(kept, rates)

    pnl_rows, excess_anomalies = compute(kept)
    anomalies.extend(excess_anomalies)

    out_dir.mkdir(parents=True, exist_ok=True)
    write_ledger(out_dir / "ledger.csv", kept)
    write_pnl(out_dir / "pnl.csv", pnl_rows)
    write_anomalies(out_dir / "anomalies.csv", anomalies)

    summary: dict[str, object] = {
        "parsed": parsed_count,
        "kept": len(kept),
        "anomalies": len(anomalies),
        "duplicates": len(duplicate_anomalies),
        "sell_exceeds_holdings": len(excess_anomalies),
        "pnl_rows": len(pnl_rows),
        "fx_calls": getattr(client, "calls", 0),
        "out_dir": out_dir,
    }

    if verbose:
        print(
            f"parsed {summary['parsed']} rows: kept {summary['kept']}, "
            f"anomalies {summary['anomalies']} "
            f"(duplicates {summary['duplicates']}, "
            f"sell_exceeds_holdings {summary['sell_exceeds_holdings']})",
            file=sys.stderr,
        )
        print(
            f"FX requests: {summary['fx_calls']}; "
            f"wrote ledger.csv, pnl.csv, anomalies.csv to {out_dir}",
            file=sys.stderr,
        )
    return summary


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m ledger",
        description="Merge broker A/B/C exports into one USD ledger with FIFO P&L.",
    )
    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="directory containing broker_a.csv, broker_b.csv and broker_c.json",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("output"),
        help="output directory (default: output/)",
    )
    parser.add_argument(
        "--fx-base-url",
        default=DEFAULT_BASE_URL,
        help="Frankfurter API base URL",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="FX request timeout in seconds (default: 30)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="do not print the run summary to stderr",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    client = FxClient(base_url=args.fx_base_url, timeout=args.timeout)
    try:
        run(args.input, args.out, fx_client=client, verbose=not args.quiet)
    except (ValueError, OSError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
