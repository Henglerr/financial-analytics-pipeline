from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Dict, Tuple

from finance_pipeline.generate import ENTITIES, generate_dataset
from finance_pipeline.load import build_staging, open_warehouse
from finance_pipeline.quality import failed_checks, new_report, validate_journals

ROOT = Path(__file__).resolve().parents[1]
ZERO = Decimal("0.00000000")


def _staged_connection(tmp_path: Path):
    raw_dir = tmp_path / "raw"
    generate_dataset(raw_dir, 20260719, "clean")
    connection = open_warehouse(tmp_path / "warehouse.duckdb")
    build_staging(
        connection,
        raw_dir,
        ROOT / "contracts" / "tables.json",
        ROOT / "sql",
    )
    return connection


def _independent_inventory_profile(connection) -> Dict[str, Tuple[Decimal, Decimal, Decimal, Decimal]]:
    rows = connection.execute(
        """
        SELECT entity_id, debit_txn, credit_txn
        FROM stg.gl_line
        WHERE account_code = '1200'
        ORDER BY entity_id, posting_date, journal_id, line_id
        """
    ).fetchall()
    running = {entity_id: ZERO for entity_id, _name, _currency in ENTITIES}
    minimum = {entity_id: ZERO for entity_id, _name, _currency in ENTITIES}
    debits = {entity_id: ZERO for entity_id, _name, _currency in ENTITIES}
    credits = {entity_id: ZERO for entity_id, _name, _currency in ENTITIES}
    for entity_id, debit_txn, credit_txn in rows:
        debit = Decimal(debit_txn)
        credit = Decimal(credit_txn)
        debits[entity_id] += debit
        credits[entity_id] += credit
        running[entity_id] += debit - credit
        minimum[entity_id] = min(minimum[entity_id], running[entity_id])
    return {
        entity_id: (debits[entity_id], credits[entity_id], minimum[entity_id], running[entity_id])
        for entity_id, _name, _currency in ENTITIES
    }


def test_generated_inventory_has_activity_and_never_becomes_negative(tmp_path: Path) -> None:
    connection = _staged_connection(tmp_path)
    try:
        profile = _independent_inventory_profile(connection)
        assert set(profile) == {"SYN_US", "SYN_EU"}
        for debit, credit, minimum, ending in profile.values():
            assert debit > ZERO
            assert credit > ZERO
            assert minimum >= ZERO
            assert ending > ZERO
    finally:
        connection.close()


def test_removing_complete_purchase_journals_isolates_inventory_control(tmp_path: Path) -> None:
    connection = _staged_connection(tmp_path)
    try:
        purchase_lines = connection.execute(
            "SELECT COUNT(*) FROM stg.gl_line WHERE event_type = 'inventory_purchase'"
        ).fetchone()[0]
        assert purchase_lines == 96
        connection.execute("DELETE FROM stg.gl_line WHERE event_type = 'inventory_purchase'")

        unbalanced_journals = connection.execute(
            """
            SELECT COUNT(*) FROM (
              SELECT journal_id
              FROM stg.gl_line
              GROUP BY journal_id
              HAVING SUM(debit_txn) <> SUM(credit_txn)
            )
            """
        ).fetchone()[0]
        assert unbalanced_journals == 0

        profile = _independent_inventory_profile(connection)
        assert all(minimum < ZERO for _debit, _credit, minimum, _ending in profile.values())

        report = new_report(20260719, "clean")
        assert validate_journals(connection, report) is False
        assert failed_checks(report) == ["INVENTORY_NONNEGATIVE"]
    finally:
        connection.close()
