import json
from decimal import Decimal
from pathlib import Path

from test_finance_oracle import build_oracle_connection, execute_models

ROOT = Path(__file__).resolve().parents[1]


def test_budget_variance_polarity_and_labels():
    connection = build_oracle_connection()
    rows = connection.execute(
        """
        SELECT pnl_category, actual_reporting, budget_reporting, raw_variance,
               favorable_variance, favorability
        FROM mart.budget_variance
        ORDER BY pnl_category
        """
    ).fetchall()
    assert rows == [
        (
            "cogs",
            Decimal("120.00000000"),
            Decimal("110.00000000"),
            Decimal("10.00000000"),
            Decimal("-10.00000000"),
            "unfavorable",
        ),
        (
            "opex",
            Decimal("50.00000000"),
            Decimal("40.00000000"),
            Decimal("10.00000000"),
            Decimal("-10.00000000"),
            "unfavorable",
        ),
        (
            "revenue",
            Decimal("200.00000000"),
            Decimal("190.00000000"),
            Decimal("10.00000000"),
            Decimal("10.00000000"),
            "favorable",
        ),
    ]


def test_mix_marts_reconcile_and_shares_are_within_entity_month():
    connection = build_oracle_connection()
    revenue_mix = connection.execute(
        "SELECT product_id, revenue, revenue_share FROM mart.revenue_mix"
    ).fetchall()
    opex_mix = connection.execute(
        "SELECT cost_center_id, opex, opex_share FROM mart.opex_mix"
    ).fetchall()
    assert revenue_mix == [("P1", Decimal("200.00000000"), 1.0)]
    assert opex_mix == [("OPS", Decimal("50.00000000"), 1.0)]

    revenue_reconciliation = connection.execute(
        """
        SELECT
            (SELECT SUM(revenue) FROM mart.revenue_mix),
            (SELECT SUM(actual_reporting) FROM core.fct_monthly_actual
             WHERE account_category = 'revenue')
        """
    ).fetchone()
    opex_reconciliation = connection.execute(
        """
        SELECT
            (SELECT SUM(opex) FROM mart.opex_mix),
            (SELECT SUM(actual_reporting) FROM core.fct_monthly_actual
             WHERE account_category = 'opex')
        """
    ).fetchone()
    assert revenue_reconciliation[0] == revenue_reconciliation[1]
    assert opex_reconciliation[0] == opex_reconciliation[1]


def test_all_mart_grains_are_unique_with_null_dimensions_treated_as_values():
    connection = build_oracle_connection()
    duplicate_queries = {
        "monthly_pnl": """
            SELECT COUNT(*) FROM (
                SELECT month, entity_id FROM mart.monthly_pnl
                GROUP BY month, entity_id HAVING COUNT(*) > 1
            )
        """,
        "budget_variance": """
            SELECT COUNT(*) FROM (
                SELECT month, entity_id, pnl_category FROM mart.budget_variance
                GROUP BY month, entity_id, pnl_category HAVING COUNT(*) > 1
            )
        """,
        "revenue_mix": """
            SELECT COUNT(*) FROM (
                SELECT month, entity_id, product_id FROM mart.revenue_mix
                GROUP BY month, entity_id, product_id HAVING COUNT(*) > 1
            )
        """,
        "opex_mix": """
            SELECT COUNT(*) FROM (
                SELECT month, entity_id, cost_center_id FROM mart.opex_mix
                GROUP BY month, entity_id, cost_center_id HAVING COUNT(*) > 1
            )
        """,
        "exec_summary": """
            SELECT COUNT(*) FROM (
                SELECT month FROM mart.exec_summary
                GROUP BY month HAVING COUNT(*) > 1
            )
        """,
    }
    for table_name, query in duplicate_queries.items():
        assert connection.execute(query).fetchone()[0] == 0, table_name


def test_zero_revenue_produces_null_margins_without_losing_opex():
    connection = build_oracle_connection()
    connection.execute("INSERT INTO raw.entity VALUES ('E2', 'Synthetic Zero', 'USD')")
    connection.execute("INSERT INTO raw.fx_rate VALUES ('2024-01-25', 'USD', 1)")
    connection.executemany(
        """
        INSERT INTO raw.gl_line VALUES (
            ?, 'J_ZERO', 'EV_ZERO', 'opex', '2024-01-25', 'E2', ?, NULL,
            'OPS', 'USD', ?, ?
        )
        """,
        [
            ("Z1", "6000", "10", "0"),
            ("Z2", "2000", "0", "10"),
        ],
    )
    execute_models(connection)
    row = connection.execute(
        """
        SELECT revenue, cogs, gross_profit, gross_margin, opex,
               operating_profit, operating_margin
        FROM mart.monthly_pnl
        WHERE month = '2024-01-01' AND entity_id = 'E2'
        """
    ).fetchone()
    assert row == (
        Decimal("0E-8"),
        Decimal("0E-8"),
        Decimal("0E-8"),
        None,
        Decimal("10.00000000"),
        Decimal("-10.00000000"),
        None,
    )


def test_monthly_pnl_reconciles_to_monthly_actual_categories():
    connection = build_oracle_connection()
    rows = connection.execute(
        """
        SELECT
            pnl.month,
            pnl.entity_id,
            pnl.revenue,
            SUM(CASE WHEN actual.account_category = 'revenue'
                     THEN actual.actual_reporting ELSE 0 END) AS source_revenue,
            pnl.cogs,
            SUM(CASE WHEN actual.account_category = 'cogs'
                     THEN actual.actual_reporting ELSE 0 END) AS source_cogs,
            pnl.opex,
            SUM(CASE WHEN actual.account_category = 'opex'
                     THEN actual.actual_reporting ELSE 0 END) AS source_opex
        FROM mart.monthly_pnl AS pnl
        JOIN core.fct_monthly_actual AS actual
          ON pnl.month = actual.month AND pnl.entity_id = actual.entity_id
        GROUP BY pnl.month, pnl.entity_id, pnl.revenue, pnl.cogs, pnl.opex
        """
    ).fetchall()
    assert len(rows) == 1
    _, _, revenue, source_revenue, cogs, source_cogs, opex, source_opex = rows[0]
    assert revenue == source_revenue
    assert cogs == source_cogs
    assert opex == source_opex


def test_transformed_table_columns_and_types_match_contract():
    connection = build_oracle_connection()
    contract = json.loads((ROOT / "contracts" / "tables.json").read_text())
    for table_name, table_contract in contract["tables"].items():
        if table_name.startswith("raw."):
            continue
        schema_name, relation_name = table_name.split(".")
        actual_columns = connection.execute(
            """
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = ? AND table_name = ?
            ORDER BY ordinal_position
            """,
            [schema_name, relation_name],
        ).fetchall()
        expected_columns = [
            (column["name"], column["type"])
            for column in table_contract["columns"]
        ]
        assert actual_columns == expected_columns, table_name
