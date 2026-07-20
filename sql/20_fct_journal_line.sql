CREATE OR REPLACE TABLE core.fct_journal_line AS
SELECT
    gl.line_id,
    gl.journal_id,
    gl.event_id,
    gl.event_type,
    gl.posting_date,
    CAST(DATE_TRUNC('month', gl.posting_date) AS DATE) AS month,
    gl.entity_id,
    gl.account_code,
    account.account_category,
    account.normal_balance,
    account.display_order,
    gl.product_id,
    gl.cost_center_id,
    gl.currency_code,
    gl.debit_txn,
    gl.credit_txn,
    fx.rate_to_usd,
    CAST(gl.debit_txn * fx.rate_to_usd AS DECIMAL(38,8)) AS debit_reporting,
    CAST(gl.credit_txn * fx.rate_to_usd AS DECIMAL(38,8)) AS credit_reporting,
    CAST(
        CASE account.normal_balance
            WHEN 'credit' THEN (gl.credit_txn * fx.rate_to_usd) - (gl.debit_txn * fx.rate_to_usd)
            ELSE (gl.debit_txn * fx.rate_to_usd) - (gl.credit_txn * fx.rate_to_usd)
        END
        AS DECIMAL(38,8)
    ) AS natural_amount
FROM stg.gl_line AS gl
INNER JOIN core.dim_entity AS entity
    ON gl.entity_id = entity.entity_id
    AND gl.currency_code = entity.functional_currency
INNER JOIN core.dim_account AS account
    ON gl.account_code = account.account_code
INNER JOIN stg.fx_rate AS fx
    ON gl.posting_date = fx.rate_date
    AND gl.currency_code = fx.currency_code
ORDER BY gl.line_id;
