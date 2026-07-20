"""Generate a fixed-horizon, deterministic, entirely synthetic finance dataset."""

from __future__ import annotations

import calendar
import csv
import hashlib
import json
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, MutableMapping, Sequence, Tuple

SYNTHETIC_MARKER = "SYNTHETIC DATA"
HORIZON_START = date(2024, 1, 1)
HORIZON_END = date(2025, 12, 31)
SCENARIOS = ("clean", "duplicate_line_key", "missing_fx", "journal_imbalance")

ENTITIES = (
    ("SYN_US", "Synthetic Entity US", "USD"),
    ("SYN_EU", "Synthetic Entity EU", "EUR"),
)
ACCOUNTS = (
    ("1000", "Cash", "balance_sheet", "debit", 10),
    ("1100", "Accounts Receivable", "balance_sheet", "debit", 20),
    ("1200", "Inventory", "balance_sheet", "debit", 30),
    ("2000", "Accounts Payable", "balance_sheet", "credit", 40),
    ("3000", "Contributed Equity", "balance_sheet", "credit", 50),
    ("4000", "Revenue", "revenue", "credit", 100),
    ("5000", "Cost of Goods Sold", "cogs", "debit", 200),
    ("6100", "Marketing Expense", "opex", "debit", 310),
    ("6200", "Operations Expense", "opex", "debit", 320),
    ("6300", "Finance Expense", "opex", "debit", 330),
)
PRODUCTS = (
    ("SYN_P1", "Synthetic Product Alpha"),
    ("SYN_P2", "Synthetic Product Beta"),
    ("SYN_P3", "Synthetic Product Gamma"),
)
COST_CENTERS = (
    ("SYN_CC_MKT", "Synthetic Marketing"),
    ("SYN_CC_OPS", "Synthetic Operations"),
    ("SYN_CC_FIN", "Synthetic Finance"),
)
OPEX_MAPPING = (
    ("6100", "SYN_CC_MKT"),
    ("6200", "SYN_CC_OPS"),
    ("6300", "SYN_CC_FIN"),
)

GL_FIELDS = (
    "line_id",
    "journal_id",
    "event_id",
    "event_type",
    "posting_date",
    "entity_id",
    "account_code",
    "product_id",
    "cost_center_id",
    "currency_code",
    "debit_txn",
    "credit_txn",
)


def _bounded_int(seed: int, low: int, high: int, *parts: object) -> int:
    """Return a stable integer without relying on Python's salted hash or RNG state."""
    payload = "|".join([str(seed)] + [str(part) for part in parts]).encode("utf-8")
    value = int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")
    return low + (value % (high - low + 1))


def _money(cents: int) -> str:
    return format(Decimal(cents) / Decimal(100), ".8f")


def _decimal(value: Decimal) -> str:
    return format(value, ".8f")


def _month_starts() -> Iterable[date]:
    current = HORIZON_START
    while current <= HORIZON_END:
        yield current
        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)


def _safe_day(month: date, day_number: int) -> date:
    final_day = calendar.monthrange(month.year, month.month)[1]
    return date(month.year, month.month, min(day_number, final_day))


def _write_csv(path: Path, fields: Sequence[str], rows: Iterable[Mapping[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _dimension_rows(values: Sequence[Sequence[object]], fields: Sequence[str]) -> List[Dict[str, object]]:
    return [dict(zip(fields, row)) for row in values]


def _fx_rows(seed: int) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    current = HORIZON_START
    while current <= HORIZON_END:
        rows.append(
            {
                "rate_date": current.isoformat(),
                "currency_code": "USD",
                "rate_to_usd": "1.00000000",
            }
        )
        micro_rate = _bounded_int(seed, 102_000_000, 114_000_000, "fx", current.isoformat())
        rows.append(
            {
                "rate_date": current.isoformat(),
                "currency_code": "EUR",
                "rate_to_usd": _decimal(Decimal(micro_rate) / Decimal(100_000_000)),
            }
        )
        current += timedelta(days=1)
    return rows


def _gl_rows(seed: int) -> List[MutableMapping[str, object]]:
    rows: List[MutableMapping[str, object]] = []
    journal_counter = 0
    event_counter = 0
    line_counter = 0

    def add_journal(
        event_type: str,
        posting_date: date,
        entity_id: str,
        currency: str,
        debit_account: str,
        credit_account: str,
        amount: str,
        debit_product: str = "",
        credit_product: str = "",
        debit_cost_center: str = "",
        credit_cost_center: str = "",
    ) -> None:
        nonlocal event_counter, journal_counter, line_counter
        event_counter += 1
        journal_counter += 1
        event_id = f"E{event_counter:07d}"
        journal_id = f"J{journal_counter:07d}"
        line_specs = (
            (debit_account, debit_product, debit_cost_center, amount, "0.00000000"),
            (credit_account, credit_product, credit_cost_center, "0.00000000", amount),
        )
        for account, product, cost_center, debit, credit in line_specs:
            line_counter += 1
            rows.append(
                {
                    "line_id": f"L{line_counter:07d}",
                    "journal_id": journal_id,
                    "event_id": event_id,
                    "event_type": event_type,
                    "posting_date": posting_date.isoformat(),
                    "entity_id": entity_id,
                    "account_code": account,
                    "product_id": product,
                    "cost_center_id": cost_center,
                    "currency_code": currency,
                    "debit_txn": debit,
                    "credit_txn": credit,
                }
            )

    for entity_id, _name, currency in ENTITIES:
        add_journal(
            "capital",
            HORIZON_START,
            entity_id,
            currency,
            "1000",
            "3000",
            _money(_bounded_int(seed, 4_000_000, 6_000_000, entity_id, "capital")),
        )

    for month in _month_starts():
        month_key = month.strftime("%Y-%m")
        for entity_id, _name, currency in ENTITIES:
            sales_plan: List[Tuple[str, date, int, int]] = []
            for product_index, (product_id, _product_name) in enumerate(PRODUCTS):
                for sale_index in range(4):
                    sale_day = 2 + product_index * 7 + sale_index
                    posting_date = _safe_day(month, sale_day)
                    sale_cents = _bounded_int(
                        seed, 120_000, 520_000, entity_id, month_key, product_id, sale_index, "sale"
                    )
                    cogs_ratio = _bounded_int(
                        seed, 38, 62, entity_id, month_key, product_id, sale_index, "cogs_ratio"
                    )
                    cogs_cents = (sale_cents * cogs_ratio) // 100
                    sales_plan.append((product_id, posting_date, sale_cents, cogs_cents))

            monthly_cogs_cents = sum(plan[3] for plan in sales_plan)
            buffer_percent = _bounded_int(
                seed, 2, 8, entity_id, month_key, "inventory_buffer_percent"
            )
            buffer_cents = (monthly_cogs_cents * buffer_percent + 99) // 100
            add_journal(
                "inventory_purchase",
                month,
                entity_id,
                currency,
                "1200",
                "2000",
                _money(monthly_cogs_cents + buffer_cents),
            )

            for product_id, posting_date, sale_cents, cogs_cents in sales_plan:
                add_journal(
                    "invoice",
                    posting_date,
                    entity_id,
                    currency,
                    "1100",
                    "4000",
                    _money(sale_cents),
                    credit_product=product_id,
                )
                add_journal(
                    "cogs",
                    posting_date,
                    entity_id,
                    currency,
                    "5000",
                    "1200",
                    _money(cogs_cents),
                    debit_product=product_id,
                )
                receipt_date = min(posting_date + timedelta(days=5), _safe_day(month, 28))
                add_journal(
                    "cash_receipt",
                    receipt_date,
                    entity_id,
                    currency,
                    "1000",
                    "1100",
                    _money(sale_cents),
                )

            for account_index, (account_code, cost_center_id) in enumerate(OPEX_MAPPING):
                for expense_index in range(3):
                    expense_date = _safe_day(month, 7 + account_index * 7 + expense_index)
                    expense_cents = _bounded_int(
                        seed,
                        35_000,
                        125_000,
                        entity_id,
                        month_key,
                        cost_center_id,
                        expense_index,
                        "opex",
                    )
                    add_journal(
                        "opex",
                        expense_date,
                        entity_id,
                        currency,
                        account_code,
                        "2000",
                        _money(expense_cents),
                        debit_cost_center=cost_center_id,
                    )
                    payment_date = min(expense_date + timedelta(days=4), _safe_day(month, 28))
                    add_journal(
                        "cash_payment",
                        payment_date,
                        entity_id,
                        currency,
                        "2000",
                        "1000",
                        _money(expense_cents),
                    )
    return rows


def _budget_rows(seed: int) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []
    for month_index, month in enumerate(_month_starts()):
        month_key = month.strftime("%Y-%m")
        seasonal_bps = (9_200, 9_400, 9_800, 10_000, 10_100, 10_300, 10_000, 10_200, 10_500, 10_800, 11_300, 12_000)[
            month.month - 1
        ]
        for entity_index, (entity_id, _name, _currency) in enumerate(ENTITIES):
            base_revenue_cents = 4_000_000 + entity_index * 450_000 + month_index * 40_000
            jitter_bps = _bounded_int(seed, -250, 250, "budget", entity_id, month_key)
            revenue_cents = base_revenue_cents * (seasonal_bps + jitter_bps) // 10_000
            cogs_cents = revenue_cents * 51 // 100
            opex_cents = 1_800_000 + entity_index * 150_000 + month_index * 12_000
            for category, amount_cents in (
                ("revenue", revenue_cents),
                ("cogs", cogs_cents),
                ("opex", opex_cents),
            ):
                rows.append(
                    {
                        "month": month.isoformat(),
                        "entity_id": entity_id,
                        "pnl_category": category,
                        "budget_reporting": _money(amount_cents),
                    }
                )
    return rows


def _inject_scenario(
    scenario: str,
    gl_rows: List[MutableMapping[str, object]],
    fx_rows: List[Dict[str, object]],
) -> None:
    if scenario == "clean":
        return
    if scenario == "duplicate_line_key":
        duplicate = dict(gl_rows[0])
        gl_rows.append(duplicate)
        return
    if scenario == "missing_fx":
        first_eur_date = next(
            str(row["posting_date"]) for row in gl_rows if row["currency_code"] == "EUR"
        )
        fx_rows[:] = [
            row
            for row in fx_rows
            if not (row["currency_code"] == "EUR" and row["rate_date"] == first_eur_date)
        ]
        return
    if scenario == "journal_imbalance":
        target = next(row for row in gl_rows if row["event_type"] == "invoice" and row["credit_txn"] != "0.00000000")
        target["credit_txn"] = _decimal(Decimal(str(target["credit_txn"])) + Decimal("1"))
        return
    raise ValueError(f"unsupported scenario: {scenario}")


def generate_dataset(raw_dir: Path, seed: int, scenario: str) -> Dict[str, object]:
    """Generate all raw inputs and return a deterministic run manifest."""
    if scenario not in SCENARIOS:
        raise ValueError(f"scenario must be one of {', '.join(SCENARIOS)}")
    raw_dir.mkdir(parents=True, exist_ok=False)

    files: Dict[str, tuple] = {
        "entity.csv": (
            ("entity_id", "entity_name", "functional_currency"),
            _dimension_rows(ENTITIES, ("entity_id", "entity_name", "functional_currency")),
        ),
        "account.csv": (
            ("account_code", "account_name", "account_category", "normal_balance", "display_order"),
            _dimension_rows(
                ACCOUNTS,
                ("account_code", "account_name", "account_category", "normal_balance", "display_order"),
            ),
        ),
        "product.csv": (
            ("product_id", "product_name"),
            _dimension_rows(PRODUCTS, ("product_id", "product_name")),
        ),
        "cost_center.csv": (
            ("cost_center_id", "cost_center_name"),
            _dimension_rows(COST_CENTERS, ("cost_center_id", "cost_center_name")),
        ),
    }
    fx_rows = _fx_rows(seed)
    gl_rows = _gl_rows(seed)
    _inject_scenario(scenario, gl_rows, fx_rows)
    files["fx_rate.csv"] = (("rate_date", "currency_code", "rate_to_usd"), fx_rows)
    files["gl_line.csv"] = (GL_FIELDS, gl_rows)
    files["budget.csv"] = (
        ("month", "entity_id", "pnl_category", "budget_reporting"),
        _budget_rows(seed),
    )

    file_metadata: Dict[str, Dict[str, object]] = {}
    for filename in sorted(files):
        fields, rows = files[filename]
        path = raw_dir / filename
        _write_csv(path, fields, rows)
        file_metadata[filename] = {"rows": len(rows), "sha256": _sha256(path)}

    manifest: Dict[str, object] = {
        "synthetic_data": True,
        "marker": SYNTHETIC_MARKER,
        "seed": seed,
        "scenario": scenario,
        "horizon_start": HORIZON_START.isoformat(),
        "horizon_end": HORIZON_END.isoformat(),
        "reporting_currency": "USD",
        "files": file_metadata,
    }
    metadata_path = raw_dir / "metadata.json"
    metadata_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest
