CREATE OR REPLACE TABLE mart.revenue_mix AS
WITH product_revenue AS (
    SELECT
        month,
        entity_id,
        product_id,
        CAST(SUM(actual_reporting) AS DECIMAL(38,8)) AS revenue
    FROM core.fct_monthly_actual
    WHERE account_category = 'revenue'
    GROUP BY month, entity_id, product_id
), with_totals AS (
    SELECT
        month,
        entity_id,
        product_id,
        revenue,
        CAST(SUM(revenue) OVER (PARTITION BY month, entity_id) AS DECIMAL(38,8)) AS entity_revenue
    FROM product_revenue
)
SELECT
    month,
    entity_id,
    product_id,
    revenue,
    CASE
        WHEN entity_revenue = 0 THEN NULL
        ELSE CAST(revenue / entity_revenue AS DOUBLE)
    END AS revenue_share
FROM with_totals
ORDER BY month, entity_id, product_id NULLS FIRST;
