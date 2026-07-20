CREATE OR REPLACE TABLE mart.exec_summary AS
WITH months AS (
    SELECT month FROM mart.monthly_pnl
    UNION
    SELECT month FROM stg.budget
), actual AS (
    SELECT
        month,
        CAST(SUM(revenue) AS DECIMAL(38,8)) AS revenue,
        CAST(SUM(cogs) AS DECIMAL(38,8)) AS cogs,
        CAST(SUM(opex) AS DECIMAL(38,8)) AS opex
    FROM mart.monthly_pnl
    GROUP BY month
), budget AS (
    SELECT
        month,
        CAST(SUM(CASE WHEN pnl_category = 'revenue' THEN budget_reporting ELSE 0 END) AS DECIMAL(38,8)) AS budget_revenue,
        CAST(SUM(CASE WHEN pnl_category = 'cogs' THEN budget_reporting ELSE 0 END) AS DECIMAL(38,8)) AS budget_cogs,
        CAST(SUM(CASE WHEN pnl_category = 'opex' THEN budget_reporting ELSE 0 END) AS DECIMAL(38,8)) AS budget_opex
    FROM stg.budget
    GROUP BY month
), combined AS (
    SELECT
        months.month,
        CAST(COALESCE(actual.revenue, 0) AS DECIMAL(38,8)) AS revenue,
        CAST(COALESCE(actual.cogs, 0) AS DECIMAL(38,8)) AS cogs,
        CAST(COALESCE(actual.opex, 0) AS DECIMAL(38,8)) AS opex,
        CAST(COALESCE(budget.budget_revenue, 0) AS DECIMAL(38,8)) AS budget_revenue,
        CAST(COALESCE(budget.budget_cogs, 0) AS DECIMAL(38,8)) AS budget_cogs,
        CAST(COALESCE(budget.budget_opex, 0) AS DECIMAL(38,8)) AS budget_opex
    FROM months
    LEFT JOIN actual ON months.month = actual.month
    LEFT JOIN budget ON months.month = budget.month
), calculated AS (
    SELECT
        month,
        revenue,
        cogs,
        opex,
        CAST(revenue - cogs AS DECIMAL(38,8)) AS gross_profit,
        CAST(revenue - cogs - opex AS DECIMAL(38,8)) AS operating_profit,
        budget_revenue,
        budget_cogs,
        budget_opex,
        CAST(budget_revenue - budget_cogs AS DECIMAL(38,8)) AS budget_gross_profit,
        CAST(budget_revenue - budget_cogs - budget_opex AS DECIMAL(38,8)) AS budget_operating_profit
    FROM combined
), with_variance AS (
    SELECT
        *,
        CAST(operating_profit - budget_operating_profit AS DECIMAL(38,8)) AS operating_profit_variance
    FROM calculated
)
SELECT
    month,
    revenue,
    cogs,
    gross_profit,
    CASE WHEN revenue = 0 THEN NULL ELSE CAST(gross_profit / revenue AS DOUBLE) END AS gross_margin,
    opex,
    operating_profit,
    CASE WHEN revenue = 0 THEN NULL ELSE CAST(operating_profit / revenue AS DOUBLE) END AS operating_margin,
    budget_revenue,
    budget_cogs,
    budget_opex,
    budget_operating_profit,
    operating_profit_variance,
    CASE
        WHEN operating_profit_variance > 0 THEN 'favorable'
        WHEN operating_profit_variance < 0 THEN 'unfavorable'
        ELSE 'on_budget'
    END AS operating_profit_variance_label
FROM with_variance
ORDER BY month;
