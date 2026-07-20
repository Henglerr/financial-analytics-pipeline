from datetime import date
from decimal import Decimal
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
SQL_DIR = ROOT / "sql"
ZERO = Decimal("0.00000000")


def create_empty_raw_schema(connection):
    connection.execute("CREATE SCHEMA raw")
    connection.execute(
        """
        CREATE TABLE raw.entity (
            entity_id VARCHAR,
            entity_name VARCHAR,
            functional_currency VARCHAR
        );
        CREATE TABLE raw.account (
            account_code VARCHAR,
            account_name VARCHAR,
            account_category VARCHAR,
            normal_balance VARCHAR,
            display_order INTEGER
        );
        CREATE TABLE raw.product (product_id VARCHAR, product_name VARCHAR);
        CREATE TABLE raw.cost_center (
            cost_center_id VARCHAR,
            cost_center_name VARCHAR
        );
        CREATE TABLE raw.fx_rate (
            rate_date DATE,
            currency_code VARCHAR,
            rate_to_usd DECIMAL(38,8)
        );
        CREATE TABLE raw.gl_line (
            line_id VARCHAR,
            journal_id VARCHAR,
            event_id VARCHAR,
            event_type VARCHAR,
            posting_date DATE,
            entity_id VARCHAR,
            account_code VARCHAR,
            product_id VARCHAR,
            cost_center_id VARCHAR,
            currency_code VARCHAR,
            debit_txn DECIMAL(38,8),
            credit_txn DECIMAL(38,8)
        );
        CREATE TABLE raw.budget (
            month DATE,
            entity_id VARCHAR,
            pnl_category VARCHAR,
            budget_reporting DECIMAL(38,8)
        );
        """
    )


def execute_models(connection):
    for sql_file in sorted(SQL_DIR.glob("*.sql")):
        connection.execute(sql_file.read_text(encoding="utf-8"))


def build_oracle_connection():
    connection = duckdb.connect(":memory:")
    create_empty_raw_schema(connection)

    connection.execute(
        "INSERT INTO raw.entity VALUES ('E1', 'Synthetic North', 'BRL')"
    )
    connection.executemany(
        "INSERT INTO raw.account VALUES (?, ?, ?, ?, ?)",
        [
            ("1000", "Cash", "balance_sheet", "debit", 10),
            ("1100", "Accounts receivable", "balance_sheet", "debit", 20),
            ("1200", "Inventory", "balance_sheet", "debit", 30),
            ("2000", "Accounts payable", "balance_sheet", "credit", 40),
            ("3000", "Contributed capital", "balance_sheet", "credit", 50),
            ("4000", "Revenue", "revenue", "credit", 100),
            ("5000", "Cost of goods sold", "cogs", "debit", 200),
            ("6000", "Operating expense", "opex", "debit", 300),
        ],
    )
    connection.execute("INSERT INTO raw.product VALUES ('P1', 'Synthetic Plan')")
    connection.executemany(
        "INSERT INTO raw.cost_center VALUES (?, ?)",
        [("SALES", "Sales"), ("OPS", "Operations")],
    )
    connection.executemany(
        "INSERT INTO raw.fx_rate VALUES (?, 'BRL', 2.00000000)",
        [
            (date(2024, 1, 1),),
            (date(2024, 1, 15),),
            (date(2024, 1, 20),),
            (date(2024, 1, 25),),
            (date(2024, 1, 31),),
        ],
    )
    connection.executemany(
        """
        INSERT INTO raw.gl_line VALUES (
            ?, ?, ?, ?, ?, 'E1', ?, ?, ?, 'BRL', ?, ?
        )
        """,
        [
            ("L001", "J_CAP", "EV_CAP", "capital", date(2024, 1, 1), "1000", None, None, "1000", "0"),
            ("L002", "J_CAP", "EV_CAP", "capital", date(2024, 1, 1), "3000", None, None, "0", "1000"),
            ("L003", "J_INV", "EV_INV", "invoice", date(2024, 1, 15), "1100", "P1", "SALES", "100", "0"),
            ("L004", "J_INV", "EV_INV", "invoice", date(2024, 1, 15), "4000", "P1", "SALES", "0", "100"),
            ("L005", "J_COGS", "EV_COGS", "cogs", date(2024, 1, 15), "5000", "P1", "SALES", "60", "0"),
            ("L006", "J_COGS", "EV_COGS", "cogs", date(2024, 1, 15), "1200", "P1", "SALES", "0", "60"),
            ("L007", "J_REC", "EV_REC", "cash_receipt", date(2024, 1, 20), "1000", None, None, "100", "0"),
            ("L008", "J_REC", "EV_REC", "cash_receipt", date(2024, 1, 20), "1100", None, None, "0", "100"),
            ("L009", "J_OPEX", "EV_OPEX", "opex", date(2024, 1, 25), "6000", None, "OPS", "25", "0"),
            ("L010", "J_OPEX", "EV_OPEX", "opex", date(2024, 1, 25), "2000", None, "OPS", "0", "25"),
            ("L011", "J_PAY", "EV_PAY", "payment", date(2024, 1, 31), "2000", None, None, "25", "0"),
            ("L012", "J_PAY", "EV_PAY", "payment", date(2024, 1, 31), "1000", None, None, "0", "25"),
        ],
    )
    connection.executemany(
        "INSERT INTO raw.budget VALUES ('2024-01-01', 'E1', ?, ?)",
        [("revenue", "190"), ("cogs", "110"), ("opex", "40")],
    )
    execute_models(connection)
    return connection


def independent_actuals_from_raw(connection):
    accounts = {
        account_code: (account_category, normal_balance)
        for account_code, account_category, normal_balance in connection.execute(
            "SELECT account_code, account_category, normal_balance FROM raw.account"
        ).fetchall()
    }
    fx_rates = {
        (rate_date, currency_code): rate
        for rate_date, currency_code, rate in connection.execute(
            "SELECT rate_date, currency_code, rate_to_usd FROM raw.fx_rate"
        ).fetchall()
    }
    totals = {"revenue": ZERO, "cogs": ZERO, "opex": ZERO}
    rows = connection.execute(
        """
        SELECT posting_date, account_code, currency_code, debit_txn, credit_txn
        FROM raw.gl_line
        ORDER BY line_id
        """
    ).fetchall()
    for posting_date, account_code, currency_code, debit_txn, credit_txn in rows:
        account_category, normal_balance = accounts[account_code]
        if account_category not in totals:
            continue
        rate = fx_rates[(posting_date, currency_code)]
        debit_reporting = Decimal(debit_txn) * Decimal(rate)
        credit_reporting = Decimal(credit_txn) * Decimal(rate)
        if normal_balance == "credit":
            natural_amount = credit_reporting - debit_reporting
        else:
            natural_amount = debit_reporting - credit_reporting
        totals[account_category] += natural_amount
    return totals


def test_independent_decimal_oracle_matches_all_reporting_layers():
    connection = build_oracle_connection()
    actual = independent_actuals_from_raw(connection)

    assert actual == {
        "revenue": Decimal("200.00000000"),
        "cogs": Decimal("120.00000000"),
        "opex": Decimal("50.00000000"),
    }
    gross_profit = actual["revenue"] - actual["cogs"]
    operating_profit = gross_profit - actual["opex"]
    assert gross_profit == Decimal("80.00000000")
    assert gross_profit / actual["revenue"] == Decimal("0.4")
    assert operating_profit == Decimal("30.00000000")

    pnl = connection.execute(
        """
        SELECT revenue, cogs, gross_profit, gross_margin, opex, operating_profit,
               operating_margin
        FROM mart.monthly_pnl
        WHERE month = '2024-01-01' AND entity_id = 'E1'
        """
    ).fetchone()
    assert pnl[:3] == (
        Decimal("200.00000000"),
        Decimal("120.00000000"),
        Decimal("80.00000000"),
    )
    assert Decimal(str(pnl[3])) == Decimal("0.4")
    assert pnl[4:6] == (Decimal("50.00000000"), Decimal("30.00000000"))
    assert Decimal(str(pnl[6])) == Decimal("0.15")

    summary = connection.execute(
        """
        SELECT budget_revenue, budget_cogs, budget_opex,
               budget_operating_profit, operating_profit_variance,
               operating_profit_variance_label
        FROM mart.exec_summary
        WHERE month = '2024-01-01'
        """
    ).fetchone()
    assert summary == (
        Decimal("190.00000000"),
        Decimal("110.00000000"),
        Decimal("40.00000000"),
        Decimal("40.00000000"),
        Decimal("-10.00000000"),
        "unfavorable",
    )


def test_journals_balance_before_and_after_translation():
    connection = build_oracle_connection()
    source_imbalances = connection.execute(
        """
        SELECT journal_id
        FROM raw.gl_line
        GROUP BY journal_id
        HAVING SUM(debit_txn) <> SUM(credit_txn)
        """
    ).fetchall()
    reporting_imbalances = connection.execute(
        """
        SELECT journal_id
        FROM core.fct_journal_line
        GROUP BY journal_id
        HAVING SUM(debit_reporting) <> SUM(credit_reporting)
        """
    ).fetchall()
    assert source_imbalances == []
    assert reporting_imbalances == []


def test_non_pnl_events_do_not_change_monthly_actuals():
    connection = build_oracle_connection()
    included_events = {
        row[0]
        for row in connection.execute(
            """
            SELECT DISTINCT event_type
            FROM core.fct_journal_line
            WHERE account_category IN ('revenue', 'cogs', 'opex')
            """
        ).fetchall()
    }
    assert included_events == {"invoice", "cogs", "opex"}
    excluded_count = connection.execute(
        """
        SELECT COUNT(*)
        FROM core.fct_journal_line
        WHERE event_type IN ('capital', 'cash_receipt', 'payment')
          AND account_category IN ('revenue', 'cogs', 'opex')
        """
    ).fetchone()[0]
    assert excluded_count == 0


def test_source_core_and_monthly_actual_reconcile_without_join_multiplication():
    connection = build_oracle_connection()
    raw_count = connection.execute("SELECT COUNT(*) FROM raw.gl_line").fetchone()[0]
    core_count = connection.execute(
        "SELECT COUNT(*) FROM core.fct_journal_line"
    ).fetchone()[0]
    distinct_core_lines = connection.execute(
        "SELECT COUNT(DISTINCT line_id) FROM core.fct_journal_line"
    ).fetchone()[0]
    source_pnl = sum(independent_actuals_from_raw(connection).values(), ZERO)
    monthly_actual = connection.execute(
        "SELECT SUM(actual_reporting) FROM core.fct_monthly_actual"
    ).fetchone()[0]

    assert raw_count == core_count == distinct_core_lines == 12
    assert source_pnl == monthly_actual == Decimal("370.00000000")
