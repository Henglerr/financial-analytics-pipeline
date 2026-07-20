"""Deterministic, staged quality controls for the synthetic warehouse."""

from __future__ import annotations

import csv
import json
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Mapping, MutableMapping, Tuple

import duckdb

CheckResult = Dict[str, object]


def new_report(seed: int, scenario: str) -> Dict[str, object]:
    return {
        "synthetic_data": True,
        "marker": "SYNTHETIC DATA",
        "seed": seed,
        "scenario": scenario,
        "status": "running",
        "checks": [],
    }


def add_check(
    report: MutableMapping[str, object],
    check_id: str,
    stage: str,
    passed: bool,
    observed: object,
    expectation: str,
) -> None:
    checks = report["checks"]
    if not isinstance(checks, list):
        raise TypeError("report checks must be a list")
    checks.append(
        {
            "check_id": check_id,
            "stage": stage,
            "status": "pass" if passed else "fail",
            "observed": observed,
            "expectation": expectation,
        }
    )


def failed_checks(report: Mapping[str, object]) -> List[str]:
    checks = report.get("checks", [])
    return [str(check["check_id"]) for check in checks if check["status"] == "fail"]


def finish_report(report: MutableMapping[str, object]) -> None:
    report["status"] = "fail" if failed_checks(report) else "pass"


def write_report(report: Mapping[str, object], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _contract_tables(contract_path: Path) -> Mapping[str, object]:
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    tables = contract.get("tables")
    if not isinstance(tables, dict):
        raise ValueError("tables.json must contain a tables object")
    return tables


def validate_raw_files(
    raw_dir: Path,
    contract_path: Path,
    report: MutableMapping[str, object],
) -> bool:
    tables = _contract_tables(contract_path)
    for qualified_name in sorted(name for name in tables if name.startswith("raw.")):
        spec = tables[qualified_name]
        csv_path = raw_dir / str(spec["file"])
        expected_fields = [column["name"] for column in spec["columns"]]
        with csv_path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            actual_fields = reader.fieldnames or []
            rows = list(reader)
        table_token = qualified_name.replace(".", "_").upper()
        add_check(
            report,
            f"{table_token}_HEADER",
            "structural",
            actual_fields == expected_fields,
            actual_fields,
            "exact contracted column order",
        )
        nullable = {column["name"]: bool(column.get("nullable", False)) for column in spec["columns"]}
        null_violations = sum(
            1
            for row in rows
            for field in expected_fields
            if not nullable[field] and row.get(field, "") == ""
        )
        add_check(
            report,
            f"{table_token}_NOT_NULL",
            "structural",
            null_violations == 0,
            null_violations,
            "0 required-field blanks",
        )
        primary_key = list(spec.get("primary_key", []))
        keys: List[Tuple[str, ...]] = [tuple(row.get(field, "") for field in primary_key) for row in rows]
        duplicate_count = len(keys) - len(set(keys))
        add_check(
            report,
            f"{table_token}_KEY_UNIQUE",
            "structural",
            duplicate_count == 0,
            duplicate_count,
            "0 duplicate primary keys",
        )
    return not failed_checks(report)


def _scalar(connection: duckdb.DuckDBPyConnection, query: str) -> object:
    row = connection.execute(query).fetchone()
    if row is None:
        raise RuntimeError("quality query returned no row")
    return row[0]


def validate_references_and_fx(
    connection: duckdb.DuckDBPyConnection,
    report: MutableMapping[str, object],
) -> bool:
    checks = (
        (
            "RAW_FOREIGN_KEYS",
            """
            SELECT COUNT(*) FROM stg.gl_line g
            LEFT JOIN stg.entity e USING (entity_id)
            LEFT JOIN stg.account a USING (account_code)
            LEFT JOIN stg.product p USING (product_id)
            LEFT JOIN stg.cost_center c USING (cost_center_id)
            WHERE e.entity_id IS NULL OR a.account_code IS NULL
               OR (g.product_id IS NOT NULL AND p.product_id IS NULL)
               OR (g.cost_center_id IS NOT NULL AND c.cost_center_id IS NULL)
            """,
            "0 unresolved dimension references",
        ),
        (
            "FX_KEY_UNIQUE",
            """
            SELECT COUNT(*) FROM (
              SELECT rate_date, currency_code FROM stg.fx_rate
              GROUP BY 1, 2 HAVING COUNT(*) <> 1
            )
            """,
            "0 duplicate FX keys",
        ),
        (
            "FX_POSITIVE",
            "SELECT COUNT(*) FROM stg.fx_rate WHERE rate_to_usd <= 0",
            "0 nonpositive rates",
        ),
        (
            "FX_COVERAGE",
            """
            SELECT COUNT(*) FROM (
              SELECT DISTINCT g.posting_date, g.currency_code
              FROM stg.gl_line g
              LEFT JOIN stg.fx_rate f
                ON f.rate_date = g.posting_date AND f.currency_code = g.currency_code
              WHERE f.currency_code IS NULL
            )
            """,
            "0 uncovered posting-date/currency pairs",
        ),
        (
            "FUNCTIONAL_CURRENCY_MATCH",
            """
            SELECT COUNT(*) FROM stg.gl_line g
            JOIN stg.entity e USING (entity_id)
            WHERE g.currency_code <> e.functional_currency
            """,
            "0 non-functional-currency journal lines",
        ),
    )
    for check_id, query, expectation in checks:
        observed = int(_scalar(connection, query))
        add_check(report, check_id, "reference_fx", observed == 0, observed, expectation)
    return not failed_checks(report)


def validate_journals(
    connection: duckdb.DuckDBPyConnection,
    report: MutableMapping[str, object],
) -> bool:
    checks = (
        (
            "DEBIT_XOR_CREDIT",
            """
            SELECT COUNT(*) FROM stg.gl_line
            WHERE NOT ((debit_txn > 0 AND credit_txn = 0)
                    OR (credit_txn > 0 AND debit_txn = 0))
            """,
            "0 invalid debit/credit pairs",
        ),
        (
            "JOURNAL_ONE_CONTEXT",
            """
            SELECT COUNT(*) FROM (
              SELECT journal_id FROM stg.gl_line
              GROUP BY journal_id
              HAVING COUNT(DISTINCT entity_id) <> 1
                 OR COUNT(DISTINCT posting_date) <> 1
                 OR COUNT(DISTINCT currency_code) <> 1
                 OR COUNT(*) < 2
            )
            """,
            "0 journals with mixed context or fewer than two lines",
        ),
        (
            "JOURNAL_BALANCED",
            """
            SELECT COUNT(*) FROM (
              SELECT g.journal_id
              FROM stg.gl_line g
              JOIN stg.fx_rate f
                ON f.rate_date = g.posting_date AND f.currency_code = g.currency_code
              GROUP BY g.journal_id
              HAVING SUM(g.debit_txn * f.rate_to_usd)
                  <> SUM(g.credit_txn * f.rate_to_usd)
            )
            """,
            "0 unbalanced translated journals",
        ),
        (
            "INVENTORY_NONNEGATIVE",
            """
            SELECT COUNT(*) FROM (
              SELECT
                entity_id,
                SUM(debit_txn - credit_txn) OVER (
                  PARTITION BY entity_id
                  ORDER BY posting_date, journal_id, line_id
                  ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
                ) AS running_inventory
              FROM stg.gl_line
              WHERE account_code = '1200'
            )
            WHERE running_inventory < 0
            """,
            "0 negative running inventory balances",
        ),
    )
    prior_failures = set(failed_checks(report))
    for check_id, query, expectation in checks:
        observed = int(_scalar(connection, query))
        stage = "journal_domain" if check_id == "INVENTORY_NONNEGATIVE" else "journal"
        add_check(report, check_id, stage, observed == 0, observed, expectation)
    return set(failed_checks(report)) == prior_failures


def validate_marts(
    connection: duckdb.DuckDBPyConnection,
    report: MutableMapping[str, object],
) -> bool:
    query_checks = (
        (
            "MONTHLY_PNL_CROSSFOOT",
            """
            SELECT COUNT(*) FROM mart.monthly_pnl
            WHERE gross_profit <> revenue - cogs
               OR operating_profit <> revenue - cogs - opex
               OR (revenue = 0 AND (gross_margin IS NOT NULL OR operating_margin IS NOT NULL))
            """,
            "0 cross-foot or zero-denominator errors",
        ),
        (
            "MONTHLY_ACTUAL_RECONCILIATION",
            """
            SELECT CASE WHEN
              (SELECT COALESCE(SUM(natural_amount), 0) FROM core.fct_journal_line
               WHERE account_category IN ('revenue', 'cogs', 'opex'))
              =
              (SELECT COALESCE(SUM(actual_reporting), 0) FROM core.fct_monthly_actual)
            THEN 0 ELSE 1 END
            """,
            "0 source-to-monthly reconciliation errors",
        ),
        (
            "BUDGET_VARIANCE_KEY_UNIQUE",
            """
            SELECT COUNT(*) FROM (
              SELECT month, entity_id, pnl_category FROM mart.budget_variance
              GROUP BY 1, 2, 3 HAVING COUNT(*) <> 1
            )
            """,
            "0 duplicate budget-variance grains",
        ),
        (
            "EXEC_SUMMARY_NONEMPTY",
            "SELECT CASE WHEN COUNT(*) = 24 THEN 0 ELSE 1 END FROM mart.exec_summary",
            "24 fixed-horizon monthly rows",
        ),
    )
    prior_failures = set(failed_checks(report))
    for check_id, query, expectation in query_checks:
        observed = int(_scalar(connection, query))
        add_check(report, check_id, "semantic", observed == 0, observed, expectation)
    return set(failed_checks(report)) == prior_failures


def decimal_string(value: object, places: int = 2) -> str:
    quantizer = Decimal(1).scaleb(-places)
    return format(Decimal(str(value)).quantize(quantizer), f".{places}f")
