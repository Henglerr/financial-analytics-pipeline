from __future__ import annotations

import csv
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import duckdb

from finance_pipeline.cli import run_demo


def test_generated_raw_rows_reconcile_to_marts_with_independent_decimal_math(
    tmp_path: Path,
) -> None:
    output = tmp_path / "independent-reconciliation"
    assert run_demo(20260719, "clean", output) == 0
    raw = output / "raw"
    scale = Decimal("0.00000001")

    with (raw / "account.csv").open(encoding="utf-8", newline="") as handle:
        accounts = {
            row["account_code"]: (row["account_category"], row["normal_balance"])
            for row in csv.DictReader(handle)
        }
    with (raw / "fx_rate.csv").open(encoding="utf-8", newline="") as handle:
        rates = {
            (row["rate_date"], row["currency_code"]): Decimal(row["rate_to_usd"])
            for row in csv.DictReader(handle)
        }

    totals = defaultdict(Decimal)
    with (raw / "gl_line.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            category, normal_balance = accounts[row["account_code"]]
            if category not in {"revenue", "cogs", "opex"}:
                continue
            rate = rates[(row["posting_date"], row["currency_code"])]
            debit = (Decimal(row["debit_txn"]) * rate).quantize(
                scale,
                rounding=ROUND_HALF_UP,
            )
            credit = (Decimal(row["credit_txn"]) * rate).quantize(
                scale,
                rounding=ROUND_HALF_UP,
            )
            totals[category] += (
                credit - debit if normal_balance == "credit" else debit - credit
            )

    connection = duckdb.connect(str(output / "warehouse.duckdb"), read_only=True)
    mart_totals = connection.execute(
        "SELECT SUM(revenue), SUM(cogs), SUM(opex) FROM mart.monthly_pnl"
    ).fetchone()
    connection.close()
    assert mart_totals == (totals["revenue"], totals["cogs"], totals["opex"])
