"""Create the typed DuckDB warehouse and execute ordered SQL models."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Iterable, Mapping

import duckdb


def read_contract(contract_path: Path) -> Dict[str, object]:
    return json.loads(contract_path.read_text(encoding="utf-8"))


def _quote_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _quote_path(path: Path) -> str:
    return "'" + path.resolve().as_posix().replace("'", "''") + "'"


def _raw_contracts(contract: Mapping[str, object]) -> Iterable[tuple]:
    tables = contract["tables"]
    if not isinstance(tables, dict):
        raise ValueError("contract tables must be an object")
    for table_name in sorted(tables):
        if table_name.startswith("raw."):
            yield table_name, tables[table_name]


def create_raw_tables(
    connection: duckdb.DuckDBPyConnection,
    raw_dir: Path,
    contract: Mapping[str, object],
) -> None:
    connection.execute("CREATE SCHEMA IF NOT EXISTS raw")
    for qualified_name, table_spec in _raw_contracts(contract):
        if not isinstance(table_spec, dict):
            raise ValueError(f"invalid contract for {qualified_name}")
        schema_name, table_name = qualified_name.split(".", 1)
        columns = table_spec["columns"]
        definitions = []
        for column in columns:
            nullable = "" if column.get("nullable", False) else " NOT NULL"
            definitions.append(
                f"{_quote_identifier(column['name'])} {column['type']}{nullable}"
            )
        qualified = f"{_quote_identifier(schema_name)}.{_quote_identifier(table_name)}"
        connection.execute(f"DROP TABLE IF EXISTS {qualified}")
        connection.execute(f"CREATE TABLE {qualified} ({', '.join(definitions)})")
        csv_path = raw_dir / str(table_spec["file"])
        connection.execute(
            f"COPY {qualified} FROM {_quote_path(csv_path)} "
            "(FORMAT CSV, HEADER TRUE, DELIMITER ',', NULL '')"
        )


def sql_files(sql_dir: Path, minimum_prefix: int, maximum_prefix: int) -> Iterable[Path]:
    for path in sorted(sql_dir.glob("*.sql")):
        try:
            prefix = int(path.name.split("_", 1)[0])
        except ValueError as exc:
            raise ValueError(f"SQL filename needs numeric prefix: {path.name}") from exc
        if minimum_prefix <= prefix <= maximum_prefix:
            yield path


def execute_sql_range(
    connection: duckdb.DuckDBPyConnection,
    sql_dir: Path,
    minimum_prefix: int,
    maximum_prefix: int,
) -> None:
    connection.execute("BEGIN TRANSACTION")
    try:
        for path in sql_files(sql_dir, minimum_prefix, maximum_prefix):
            connection.execute(path.read_text(encoding="utf-8"))
    except Exception:
        connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")


def open_warehouse(database_path: Path) -> duckdb.DuckDBPyConnection:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(database_path))


def build_staging(
    connection: duckdb.DuckDBPyConnection,
    raw_dir: Path,
    contract_path: Path,
    sql_dir: Path,
) -> None:
    contract = read_contract(contract_path)
    execute_sql_range(connection, sql_dir, 0, 0)
    create_raw_tables(connection, raw_dir, contract)
    execute_sql_range(connection, sql_dir, 1, 19)


def build_core_and_marts(connection: duckdb.DuckDBPyConnection, sql_dir: Path) -> None:
    execute_sql_range(connection, sql_dir, 20, 99)
