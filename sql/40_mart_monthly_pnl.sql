CREATE OR REPLACE TABLE mart.monthly_pnl AS
WITH category_totals AS (
    SELECT
        month,
        entity_id,
        CAST(SUM(CASE WHEN account_category = 'revenue' THEN actual_reporting ELSE 0 END) AS DECIMAL(38,8)) AS revenue,
        CAST(SUM(CASE WHEN account_category = 'cogs' THEN actual_reporting ELSE 0 END) AS DECIMAL(38,8)) AS cogs,
        CAST(SUM(CASE WHEN account_category = 'opex' THEN actual_reporting ELSE 0 END) AS DECIMAL(38,8)) AS opex
    FROM core.fct_monthly_actual
    GROUP BY month, entity_id
), calculated AS (
    SELECT
        month,
        entity_id,
        revenue,
        cogs,
        opex,
        CAST(revenue - cogs AS DECIMAL(38,8)) AS gross_profit,
        CAST(revenue - cogs - opex AS DECIMAL(38,8)) AS operating_profit
    FROM category_totals
)
SELECT
    month,
    entity_id,
    revenue,
    cogs,
    gross_profit,
    CASE WHEN revenue = 0 THEN NULL ELSE CAST(gross_profit / revenue AS DOUBLE) END AS gross_margin,
    opex,
    operating_profit,
    CASE WHEN revenue = 0 THEN NULL ELSE CAST(operating_profit / revenue AS DOUBLE) END AS operating_margin
FROM calculated
ORDER BY month, entity_id;
