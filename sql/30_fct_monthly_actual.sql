CREATE OR REPLACE TABLE core.fct_monthly_actual AS
SELECT
    month,
    entity_id,
    account_code,
    account_category,
    product_id,
    cost_center_id,
    CAST(SUM(natural_amount) AS DECIMAL(38,8)) AS actual_reporting
FROM core.fct_journal_line
WHERE account_category IN ('revenue', 'cogs', 'opex')
GROUP BY month, entity_id, account_code, account_category, product_id, cost_center_id
ORDER BY month, entity_id, account_code, product_id NULLS FIRST, cost_center_id NULLS FIRST;
