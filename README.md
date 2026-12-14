# Synthetic Financial Analytics Pipeline

Reproducible management-accounting pipeline with controlled KPIs, traceable reconciliations, and deterministic release artifacts.

![Synthetic financial analytics dashboard](docs/preview.png)

## What this demonstrates

This project shows how finance judgment, accounting controls, and analytics engineering can work together in a reproducible reporting process. It converts synthetic double-entry journal activity into management P&L, budget-variance, and mix-analysis outputs while preserving traceability from contracted source files to executive-level reporting.

The implementation was created in a clean-room environment from a blank directory. Every entity, product, cost center, journal event, budget, and FX rate is fictional and generated inside the repository. Synthetic FX rates are mathematical inputs, not market observations.

The fixed demonstration release uses:

- Seed `20260719`
- Horizon `2024-01-01` through `2025-12-31`
- USD management-reporting currency
- `SYN_US` with USD functional currency
- `SYN_EU` with EUR functional currency

## Pipeline architecture

```text
Deterministic Python generator
        ↓
Contracted CSV files
        ↓
DuckDB: raw → stg → core → mart
        ↓
Quality gates
        ↓
dashboard.html + quality_report.json + summary.json
```

The generator creates double-entry events for capital, inventory purchases, invoices, cost of goods sold, cash receipts, operating expenses, and cash payments. Monthly inventory purchases cover planned COGS plus a deterministic synthetic buffer. A running-inventory control prevents the pipeline from accepting negative inventory.

A JSON data contract defines every raw file’s columns, types, nullability, grain, primary key, and required checks. Journal-line values translated into the management-reporting currency use `DECIMAL(38,8)` before aggregation.

The final dashboard is static, local, and offline HTML/SVG. The release has no external data path, URL, credential, account, API, network dependency, or extension-loading surface.

## KPI and accounting scope

The management P&L covers:

- Revenue
- COGS
- Gross profit and gross margin
- Opex
- Operating profit and operating margin

Planning analysis covers budget revenue, budget COGS, budget Opex, budget operating profit, operating-profit variance, and favorable, unfavorable, or on-budget interpretation.

Mix views provide revenue by product and Opex by cost center. These outputs are designed to make both operating performance and composition visible without disconnecting summary KPIs from their accounting sources.

The committed clean release records 34 passing controls and zero failed controls. Coverage includes structural contracts, uniqueness, foreign keys, positive and complete FX, functional-currency matching, debit/credit shape, journal context and balance, nonnegative inventory, P&L cross-footing, source-to-mart reconciliation, budget-variance grain, and executive-summary completeness.

## Quickstart and demo

Supported Python versions are 3.9 through 3.12.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python -m pip install --no-deps -e .
make ci PYTHON=.venv/bin/python
```

`make ci` runs lint, tests, a clean demo build, and byte-for-byte verification against the committed release artifacts.

To generate a separate clean demonstration:

```bash
.venv/bin/python -m finance_pipeline.cli demo --seed 20260719 --scenario clean --out build/demo
```

Open `build/demo/artifacts/dashboard.html` in your browser. The release also contains `build/demo/artifacts/quality_report.json` and `build/demo/artifacts/summary.json`. Outputs display `SYNTHETIC DATA`, the seed, and the reporting horizon.

## Negative scenarios

The pipeline includes isolated negative scenarios to demonstrate that critical control failures stop delivery:

```bash
.venv/bin/python -m finance_pipeline.cli demo --seed 20260719 --scenario missing_fx --out build/demo-missing-fx
```

The only accepted negative values are:

- `duplicate_line_key` → `RAW_GL_LINE_KEY_UNIQUE`
- `missing_fx` → `FX_COVERAGE`
- `journal_imbalance` → `JOURNAL_BALANCED`

The example exits with status 2 and writes its report to `build/demo-missing-fx/quality_report.json` without delivering a release. Give each negative scenario its own output directory. The CLI replaces the output directory on both successful and failed runs, so reusing `build/demo` would replace your clean demonstration.

This fail-closed behavior prevents a structurally invalid, incompletely translated, or unbalanced dataset from reaching the reporting layer.

## Data quality and reproducibility

Two fresh runs using the fixed seed produce byte-identical release hashes. This verifies deterministic generation and stable delivery, not merely equivalent totals.

A separate test independently recomputes eight-decimal FX-translated revenue, COGS, and Opex directly from generated CSV rows using Decimal arithmetic. It then reconciles those calculations to the marts without using production reporting helpers.

Together, the contract, accounting controls, independent recomputation, and artifact-hash checks provide evidence across four distinct concerns: input structure, ledger integrity, reporting accuracy, and reproducible packaging.

Automated leakage checks reduce the risk of unintended reuse but cannot alone prove non-reuse. The documented provenance process therefore also requires human clean-room review.

## Limitations

This is a deliberately bounded synthetic management-accounting demonstration. It is not a production system and is not evidence of real financial scale, operating performance, or business impact. Every monetary value and result shown in the dashboard is synthetic.

The accounting scope excludes statutory reporting, transaction-currency accounting, realized FX, tax, consolidation, cash-flow reporting, and employer-specific rules.

## Stack

Python, DuckDB 1.4.3, SQL, HTML/SVG, Pytest, Ruff, Make, and GitHub Actions. A pinned workflow is included for repeatable automation.
## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for verification and issue reports. See [security notes](docs/SECURITY.md) for the supported test commands.
