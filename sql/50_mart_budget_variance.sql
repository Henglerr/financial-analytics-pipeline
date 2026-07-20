CREATE OR REPLACE TABLE mart.budget_variance AS
WITH actual_by_category AS (
    SELECT
        month,
        entity_id,
        account_category AS pnl_category,
        CAST(SUM(actual_reporting) AS DECIMAL(38,8)) AS actual_reporting
    FROM core.fct_monthly_actual
    GROUP BY month, entity_id, account_category
), joined AS (
    SELECT
        COALESCE(actual.month, budget.month) AS month,
        COALESCE(actual.entity_id, budget.entity_id) AS entity_id,
        COALESCE(actual.pnl_category, budget.pnl_category) AS pnl_category,
        CAST(COALESCE(actual.actual_reporting, 0) AS DECIMAL(38,8)) AS actual_reporting,
        CAST(COALESCE(budget.budget_reporting, 0) AS DECIMAL(38,8)) AS budget_reporting
    FROM actual_by_category AS actual
    FULL OUTER JOIN stg.budget AS budget
        ON actual.month = budget.month
        AND actual.entity_id = budget.entity_id
        AND actual.pnl_category = budget.pnl_category
), variances AS (
    SELECT
        month,
        entity_id,
        pnl_category,
        actual_reporting,
        budget_reporting,
        CAST(actual_reporting - budget_reporting AS DECIMAL(38,8)) AS raw_variance
    FROM joined
)
SELECT
    month,
    entity_id,
    pnl_category,
    actual_reporting,
    budget_reporting,
    raw_variance,
    CAST(
        CASE WHEN pnl_category = 'revenue' THEN raw_variance ELSE -raw_variance END
        AS DECIMAL(38,8)
    ) AS favorable_variance,
    CASE
        WHEN (CASE WHEN pnl_category = 'revenue' THEN raw_variance ELSE -raw_variance END) > 0 THEN 'favorable'
        WHEN (CASE WHEN pnl_category = 'revenue' THEN raw_variance ELSE -raw_variance END) < 0 THEN 'unfavorable'
        ELSE 'on_budget'
    END AS favorability
FROM variances
ORDER BY month, entity_id, pnl_category;
