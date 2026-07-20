import json
from pathlib import Path

import duckdb
from test_finance_oracle import create_empty_raw_schema

ROOT = Path(__file__).resolve().parents[1]

DUPLICATE_LINE_KEY = """
SELECT COUNT(*)
FROM (
    SELECT line_id
    FROM raw.gl_line
    GROUP BY line_id
    HAVING COUNT(*) > 1
)
"""

MISSING_FX = """
SELECT COUNT(DISTINCT gl.journal_id)
FROM raw.gl_line AS gl
LEFT JOIN raw.fx_rate AS fx
    ON gl.posting_date = fx.rate_date
    AND gl.currency_code = fx.currency_code
WHERE fx.rate_date IS NULL
"""

JOURNAL_IMBALANCE = """
SELECT COUNT(*)
FROM (
    SELECT journal_id
    FROM raw.gl_line
    GROUP BY journal_id
    HAVING SUM(debit_txn) <> SUM(credit_txn)
)
"""

JOURNAL_SHAPE = """
SELECT COUNT(*)
FROM (
    SELECT journal_id
    FROM raw.gl_line
    GROUP BY journal_id
    HAVING COUNT(DISTINCT entity_id) <> 1
        OR COUNT(DISTINCT posting_date) <> 1
        OR COUNT(DISTINCT currency_code) <> 1
)
"""

FUNCTIONAL_CURRENCY = """
SELECT COUNT(*)
FROM raw.gl_line AS gl
JOIN raw.entity AS entity ON gl.entity_id = entity.entity_id
WHERE gl.currency_code <> entity.functional_currency
"""


def control_connection(include_fx=True):
    connection = duckdb.connect(":memory:")
    create_empty_raw_schema(connection)
    connection.execute("INSERT INTO raw.entity VALUES ('E1', 'Synthetic', 'BRL')")
    connection.executemany(
        "INSERT INTO raw.account VALUES (?, ?, ?, ?, ?)",
        [
            ("1100", "Receivable", "balance_sheet", "debit", 10),
            ("4000", "Revenue", "revenue", "credit", 20),
        ],
    )
    if include_fx:
        connection.execute(
            "INSERT INTO raw.fx_rate VALUES ('2024-01-15', 'BRL', 2.00000000)"
        )
    return connection


def failed_root_controls(connection):
    controls = {
        "duplicate_line_key": DUPLICATE_LINE_KEY,
        "missing_fx": MISSING_FX,
        "journal_imbalance": JOURNAL_IMBALANCE,
    }
    return {
        control_id
        for control_id, query in controls.items()
        if connection.execute(query).fetchone()[0] > 0
    }


def test_duplicate_line_key_isolated_from_balance_and_fx_controls():
    connection = control_connection()
    connection.executemany(
        """
        INSERT INTO raw.gl_line VALUES (
            'COLLISION', 'J1', 'EV1', 'invoice', '2024-01-15', 'E1', ?,
            NULL, NULL, 'BRL', ?, ?
        )
        """,
        [("1100", "100", "0"), ("4000", "0", "100")],
    )
    assert failed_root_controls(connection) == {"duplicate_line_key"}


def test_missing_fx_isolated_from_key_and_balance_controls():
    connection = control_connection(include_fx=False)
    connection.executemany(
        """
        INSERT INTO raw.gl_line VALUES (
            ?, 'J1', 'EV1', 'invoice', '2024-01-15', 'E1', ?,
            NULL, NULL, 'BRL', ?, ?
        )
        """,
        [
            ("L1", "1100", "100", "0"),
            ("L2", "4000", "0", "100"),
        ],
    )
    assert failed_root_controls(connection) == {"missing_fx"}


def test_journal_imbalance_isolated_from_key_and_fx_controls():
    connection = control_connection()
    connection.executemany(
        """
        INSERT INTO raw.gl_line VALUES (
            ?, 'J1', 'EV1', 'invoice', '2024-01-15', 'E1', ?,
            NULL, NULL, 'BRL', ?, ?
        )
        """,
        [
            ("L1", "1100", "100", "0"),
            ("L2", "4000", "0", "90"),
        ],
    )
    assert failed_root_controls(connection) == {"journal_imbalance"}


def test_journal_shape_and_functional_currency_controls_detect_mixed_values():
    connection = control_connection()
    connection.execute("INSERT INTO raw.fx_rate VALUES ('2024-01-15', 'USD', 1)")
    connection.executemany(
        """
        INSERT INTO raw.gl_line VALUES (
            ?, 'J1', 'EV1', 'invoice', '2024-01-15', 'E1', ?,
            NULL, NULL, ?, ?, ?
        )
        """,
        [
            ("L1", "1100", "BRL", "100", "0"),
            ("L2", "4000", "USD", "0", "100"),
        ],
    )
    assert connection.execute(JOURNAL_SHAPE).fetchone()[0] == 1
    assert connection.execute(FUNCTIONAL_CURRENCY).fetchone()[0] == 1


def test_contract_declares_files_columns_grains_and_checks_for_every_table():
    contract = json.loads((ROOT / "contracts" / "tables.json").read_text())
    tables = contract["tables"]
    expected_raw = {
        "raw.entity": "entity.csv",
        "raw.account": "account.csv",
        "raw.product": "product.csv",
        "raw.cost_center": "cost_center.csv",
        "raw.fx_rate": "fx_rate.csv",
        "raw.gl_line": "gl_line.csv",
        "raw.budget": "budget.csv",
    }
    assert contract["version"] == 1
    assert {name: tables[name]["file"] for name in expected_raw} == expected_raw
    for table_name, table in tables.items():
        assert table["grain"], table_name
        assert table["primary_key"], table_name
        assert table["columns"], table_name
        assert table["checks"], table_name
        for column in table["columns"]:
            assert set(column) == {"name", "type", "nullable"}, (table_name, column)

    gl_columns = {column["name"]: column for column in tables["raw.gl_line"]["columns"]}
    assert gl_columns["product_id"]["nullable"] is True
    assert gl_columns["cost_center_id"]["nullable"] is True
    assert gl_columns["debit_txn"]["type"] == "DECIMAL(38,8)"
    assert gl_columns["credit_txn"]["type"] == "DECIMAL(38,8)"
