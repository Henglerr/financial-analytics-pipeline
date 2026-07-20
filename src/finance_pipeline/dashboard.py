"""Render a compact deterministic offline HTML dashboard with inline SVG."""

from __future__ import annotations

import html
import json
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Mapping, Sequence, Tuple

import duckdb

from .quality import decimal_string

CHART_WIDTH = 760
CHART_HEIGHT = 250
PLOT_LEFT = 70
PLOT_TOP = 24
PLOT_WIDTH = 650
PLOT_HEIGHT = 170


def _query_rows(connection: duckdb.DuckDBPyConnection, query: str) -> List[Dict[str, object]]:
    result = connection.execute(query)
    columns = [item[0] for item in result.description]
    return [dict(zip(columns, row)) for row in result.fetchall()]


def _date_string(value: object) -> str:
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def build_summary(
    connection: duckdb.DuckDBPyConnection,
    manifest: Mapping[str, object],
    quality_report: Mapping[str, object],
) -> Dict[str, object]:
    latest = _query_rows(
        connection,
        "SELECT * FROM mart.exec_summary ORDER BY month DESC LIMIT 1",
    )[0]
    checks = quality_report.get("checks", [])
    return {
        "synthetic_data": True,
        "marker": "SYNTHETIC DATA",
        "seed": manifest["seed"],
        "scenario": manifest["scenario"],
        "horizon_start": manifest["horizon_start"],
        "horizon_end": manifest["horizon_end"],
        "reporting_currency": "USD",
        "latest_month": _date_string(latest["month"]),
        "latest_kpis": {
            "revenue": decimal_string(latest["revenue"]),
            "gross_margin": decimal_string(Decimal(str(latest["gross_margin"])) * 100),
            "operating_profit": decimal_string(latest["operating_profit"]),
            "operating_margin": decimal_string(Decimal(str(latest["operating_margin"])) * 100),
            "budget_operating_profit": decimal_string(latest["budget_operating_profit"]),
            "operating_profit_variance": decimal_string(latest["operating_profit_variance"]),
            "operating_profit_variance_label": str(latest["operating_profit_variance_label"]),
        },
        "quality": {
            "status": quality_report["status"],
            "checks_passed": sum(1 for check in checks if check["status"] == "pass"),
            "checks_failed": sum(1 for check in checks if check["status"] == "fail"),
        },
        "raw_files": manifest["files"],
    }


def write_summary(summary: Mapping[str, object], path: Path) -> None:
    path.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _money_label(value: Decimal) -> str:
    sign = "-" if value < 0 else ""
    absolute = abs(value)
    if absolute >= Decimal("1000000"):
        return f"{sign}${absolute / Decimal('1000000'):.1f}m"
    if absolute >= Decimal("1000"):
        return f"{sign}${absolute / Decimal('1000'):.0f}k"
    return f"{sign}${absolute:.0f}"


def _line_chart(
    labels: Sequence[str],
    series: Sequence[Tuple[str, Sequence[Decimal], str]],
    title: str,
) -> str:
    values = [value for _name, points, _color in series for value in points]
    minimum = min(Decimal(0), min(values))
    maximum = max(values)
    span = maximum - minimum or Decimal(1)

    def x_position(index: int) -> Decimal:
        if len(labels) == 1:
            return Decimal(PLOT_LEFT + PLOT_WIDTH // 2)
        return Decimal(PLOT_LEFT) + Decimal(index * PLOT_WIDTH) / Decimal(len(labels) - 1)

    def y_position(value: Decimal) -> Decimal:
        return Decimal(PLOT_TOP + PLOT_HEIGHT) - (value - minimum) * Decimal(PLOT_HEIGHT) / span

    parts = [
        f'<svg class="chart" viewBox="0 0 {CHART_WIDTH} {CHART_HEIGHT}" role="img" '
        f'aria-label="{html.escape(title)}">',
        f'<text class="chart-title" x="{PLOT_LEFT}" y="17">{html.escape(title)}</text>',
    ]
    for grid_index in range(5):
        y = PLOT_TOP + grid_index * PLOT_HEIGHT / 4
        value = maximum - span * Decimal(grid_index) / Decimal(4)
        parts.append(f'<line class="grid" x1="{PLOT_LEFT}" y1="{y:.2f}" x2="{PLOT_LEFT + PLOT_WIDTH}" y2="{y:.2f}"/>')
        parts.append(f'<text class="axis" x="{PLOT_LEFT - 8}" y="{y + 4:.2f}" text-anchor="end">{_money_label(value)}</text>')
    for series_index, (name, points, color) in enumerate(series):
        coordinates = " ".join(
            f"{x_position(index):.2f},{y_position(value):.2f}" for index, value in enumerate(points)
        )
        parts.append(f'<polyline points="{coordinates}" fill="none" stroke="{color}" stroke-width="3"/>')
        for index, value in enumerate(points):
            parts.append(f'<circle cx="{x_position(index):.2f}" cy="{y_position(value):.2f}" r="2.5" fill="{color}"/>')
        legend_x = PLOT_LEFT + series_index * 230
        parts.append(
            f'<line x1="{legend_x}" y1="235" x2="{legend_x + 22}" y2="235" '
            f'stroke="{color}" stroke-width="3"/>'
        )
        parts.append(
            f'<text class="legend" x="{legend_x + 30}" y="239" '
            f'fill="{color}">{html.escape(name)}</text>'
        )
    for index in range(0, len(labels), 3):
        parts.append(f'<text class="axis" x="{x_position(index):.2f}" y="216" text-anchor="middle">{html.escape(labels[index])}</text>')
    parts.append("</svg>")
    return "".join(parts)


def _bar_chart(items: Sequence[Tuple[str, Decimal]], title: str, color: str) -> str:
    maximum = max((value for _label, value in items), default=Decimal(1)) or Decimal(1)
    bar_height = Decimal(28)
    gap = Decimal(14)
    plot_width = Decimal(450)
    height = Decimal(50) + Decimal(len(items)) * (bar_height + gap)
    parts = [
        f'<svg class="chart" viewBox="0 0 760 {height}" role="img" aria-label="{html.escape(title)}">',
        f'<text class="chart-title" x="20" y="22">{html.escape(title)}</text>',
    ]
    for index, (label, value) in enumerate(items):
        y = Decimal(40) + Decimal(index) * (bar_height + gap)
        width = value / maximum * plot_width
        parts.extend(
            [
                f'<text class="axis" x="20" y="{y + 19}" width="160">{html.escape(label)}</text>',
                f'<rect x="210" y="{y}" width="{width:.2f}" height="{bar_height}" rx="4" fill="{color}"/>',
                f'<text class="bar-value" x="{220 + width:.2f}" y="{y + 19}">{_money_label(value)}</text>',
            ]
        )
    parts.append("</svg>")
    return "".join(parts)


def _kpi_card(label: str, value: str, detail: str = "") -> str:
    return (
        '<section class="kpi">'
        f'<span>{html.escape(label)}</span><strong>{html.escape(value)}</strong>'
        f'<small>{html.escape(detail)}</small></section>'
    )


def render_dashboard(
    connection: duckdb.DuckDBPyConnection,
    summary: Mapping[str, object],
    quality_report: Mapping[str, object],
    output_path: Path,
) -> None:
    monthly = _query_rows(connection, "SELECT * FROM mart.exec_summary ORDER BY month")
    labels = [_date_string(row["month"])[:7] for row in monthly]
    revenue = [Decimal(str(row["revenue"])) for row in monthly]
    budget_revenue = [Decimal(str(row["budget_revenue"])) for row in monthly]
    operating_profit = [Decimal(str(row["operating_profit"])) for row in monthly]
    budget_operating_profit = [Decimal(str(row["budget_operating_profit"])) for row in monthly]
    latest_month = summary["latest_month"]
    revenue_mix_rows = _query_rows(
        connection,
        """
        SELECT entity_id || ' / ' || product_id AS label, revenue
        FROM mart.revenue_mix
        WHERE month = (SELECT MAX(month) FROM mart.revenue_mix)
        ORDER BY revenue DESC, label
        """,
    )
    opex_rows = _query_rows(
        connection,
        """
        SELECT entity_id || ' / ' || cost_center_id AS label, opex
        FROM mart.opex_mix
        WHERE month = (SELECT MAX(month) FROM mart.opex_mix)
        ORDER BY opex DESC, label
        """,
    )
    kpis = summary["latest_kpis"]
    quality = summary["quality"]
    summary_payload = json.dumps(summary, sort_keys=True, separators=(",", ":"))
    checks_rows = "".join(
        "<tr>"
        f"<td>{html.escape(str(check['check_id']))}</td>"
        f"<td>{html.escape(str(check['stage']))}</td>"
        f"<td class=\"status-pass\">{html.escape(str(check['status']).upper())}</td>"
        f"<td>{html.escape(str(check['observed']))}</td>"
        "</tr>"
        for check in quality_report["checks"]
    )
    document = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Synthetic Finance Analytics Dashboard</title>
<style>
:root{{--ink:#17202a;--muted:#65717e;--paper:#f4f7fa;--panel:#fff;--blue:#2764d8;--teal:#099b8c;--gold:#d89016;--line:#dbe3eb}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--paper);color:var(--ink);font:14px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}}
main{{max-width:1180px;margin:auto;padding:32px}}header{{display:flex;justify-content:space-between;align-items:start;gap:20px;margin-bottom:24px}}
h1{{font-size:30px;margin:0 0 6px}}h2{{font-size:18px;margin:0 0 14px}}p{{margin:0;color:var(--muted)}}
.badge{{background:#132a44;color:#fff;font-weight:800;letter-spacing:.08em;padding:9px 13px;border-radius:8px;white-space:nowrap}}
.meta{{margin-top:8px;font-size:12px}}.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:18px}}
.kpi,.panel{{background:var(--panel);border:1px solid var(--line);border-radius:12px;box-shadow:0 3px 10px #24313d0b}}
.kpi{{padding:18px}}.kpi span,.kpi small{{display:block;color:var(--muted)}}.kpi strong{{display:block;font-size:25px;margin:5px 0}}
.grid-two{{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-bottom:18px}}.panel{{padding:18px;overflow:hidden}}
.chart{{display:block;width:100%;height:auto}}.chart-title{{font-size:14px;font-weight:700;fill:var(--ink)}}.grid{{stroke:var(--line);stroke-width:1}}
.axis{{font-size:10px;fill:var(--muted)}}.legend,.bar-value{{font-size:11px;font-weight:700}}table{{width:100%;border-collapse:collapse}}
th,td{{text-align:left;border-bottom:1px solid var(--line);padding:8px;font-size:12px}}th{{color:var(--muted)}}.status-pass{{color:#087a54;font-weight:800}}
footer{{margin:24px 0 8px;color:var(--muted);font-size:12px}}@media(max-width:800px){{.kpis,.grid-two{{grid-template-columns:1fr}}header{{display:block}}.badge{{display:inline-block;margin-top:12px}}}}
</style>
</head>
<body><main>
<header><div><h1>Finance Analytics Pipeline</h1><p>Management P&amp;L, budget variance, and data-quality controls</p>
<p class="meta">Fixed horizon {html.escape(str(summary['horizon_start']))} to {html.escape(str(summary['horizon_end']))} · Seed {summary['seed']} · Reporting currency USD</p></div>
<div class="badge">SYNTHETIC DATA</div></header>
<section class="kpis">
{_kpi_card('Revenue', '$' + str(kpis['revenue']), str(latest_month))}
{_kpi_card('Gross margin', str(kpis['gross_margin']) + '%', str(latest_month))}
{_kpi_card('Operating profit', '$' + str(kpis['operating_profit']), str(latest_month))}
{_kpi_card('Operating-profit variance', '$' + str(kpis['operating_profit_variance']), str(kpis['operating_profit_variance_label']))}
</section>
<section class="panel" style="margin-bottom:18px">{_line_chart(labels, [('Actual revenue', revenue, '#2764d8'), ('Budget revenue', budget_revenue, '#099b8c')], 'Monthly revenue versus budget')}</section>
<section class="panel" style="margin-bottom:18px">{_line_chart(labels, [('Actual operating profit', operating_profit, '#d89016'), ('Budget operating profit', budget_operating_profit, '#65717e')], 'Monthly operating profit versus budget')}</section>
<section class="grid-two"><div class="panel">{_bar_chart([(str(row['label']), Decimal(str(row['revenue']))) for row in revenue_mix_rows], 'Latest-month revenue mix', '#2764d8')}</div>
<div class="panel">{_bar_chart([(str(row['label']), Decimal(str(row['opex']))) for row in opex_rows], 'Latest-month Opex mix', '#099b8c')}</div></section>
<section class="panel"><h2>Pipeline controls</h2><p style="margin-bottom:12px">{quality['checks_passed']} passed · {quality['checks_failed']} failed</p>
<table><thead><tr><th>Control</th><th>Stage</th><th>Status</th><th>Observed</th></tr></thead><tbody>{checks_rows}</tbody></table></section>
<script id="summary-data" type="application/json">{html.escape(summary_payload)}</script>
<footer>All entities, transactions, budgets, exchange rates, and results are deterministic synthetic data. This is management reporting, not statutory reporting or market data.</footer>
</main></body></html>
"""
    output_path.write_text(document, encoding="utf-8")
