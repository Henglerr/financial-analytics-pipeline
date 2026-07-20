CREATE OR REPLACE TABLE mart.opex_mix AS
WITH cost_center_opex AS (
    SELECT
        month,
        entity_id,
        cost_center_id,
        CAST(SUM(actual_reporting) AS DECIMAL(38,8)) AS opex
    FROM core.fct_monthly_actual
    WHERE account_category = 'opex'
    GROUP BY month, entity_id, cost_center_id
), with_totals AS (
    SELECT
        month,
        entity_id,
        cost_center_id,
        opex,
        CAST(SUM(opex) OVER (PARTITION BY month, entity_id) AS DECIMAL(38,8)) AS entity_opex
    FROM cost_center_opex
)
SELECT
    month,
    entity_id,
    cost_center_id,
    opex,
    CASE
        WHEN entity_opex = 0 THEN NULL
        ELSE CAST(opex / entity_opex AS DOUBLE)
    END AS opex_share
FROM with_totals
ORDER BY month, entity_id, cost_center_id NULLS FIRST;
