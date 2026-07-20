from __future__ import annotations

import json
from pathlib import Path


def test_contract_declares_exact_raw_inputs(repo_root: Path) -> None:
    contract = json.loads((repo_root / "contracts" / "tables.json").read_text(encoding="utf-8"))
    raw_tables = {name for name in contract["tables"] if name.startswith("raw.")}
    assert raw_tables == {
        "raw.account",
        "raw.budget",
        "raw.cost_center",
        "raw.entity",
        "raw.fx_rate",
        "raw.gl_line",
        "raw.product",
    }
    for table_name in raw_tables:
        specification = contract["tables"][table_name]
        assert specification["file"].endswith(".csv")
        assert specification["primary_key"]
        assert specification["grain"]
        assert all({"name", "type", "nullable"} <= set(column) for column in specification["columns"])


def test_contract_preserves_decimal_precision(repo_root: Path) -> None:
    contract = json.loads((repo_root / "contracts" / "tables.json").read_text(encoding="utf-8"))
    decimal_columns = [
        column
        for table in contract["tables"].values()
        for column in table["columns"]
        if column["name"] in {"debit_txn", "credit_txn", "rate_to_usd", "budget_reporting"}
    ]
    assert decimal_columns
    assert all(column["type"] == "DECIMAL(38,8)" for column in decimal_columns)

