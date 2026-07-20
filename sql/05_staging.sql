CREATE OR REPLACE TABLE stg.entity AS
SELECT
    CAST(TRIM(entity_id) AS VARCHAR) AS entity_id,
    CAST(TRIM(entity_name) AS VARCHAR) AS entity_name,
    CAST(UPPER(TRIM(functional_currency)) AS VARCHAR) AS functional_currency
FROM raw.entity
ORDER BY entity_id;

CREATE OR REPLACE TABLE stg.account AS
SELECT
    CAST(TRIM(account_code) AS VARCHAR) AS account_code,
    CAST(TRIM(account_name) AS VARCHAR) AS account_name,
    CAST(LOWER(TRIM(account_category)) AS VARCHAR) AS account_category,
    CAST(LOWER(TRIM(normal_balance)) AS VARCHAR) AS normal_balance,
    CAST(display_order AS INTEGER) AS display_order
FROM raw.account
ORDER BY account_code;

CREATE OR REPLACE TABLE stg.product AS
SELECT
    CAST(TRIM(product_id) AS VARCHAR) AS product_id,
    CAST(TRIM(product_name) AS VARCHAR) AS product_name
FROM raw.product
ORDER BY product_id;

CREATE OR REPLACE TABLE stg.cost_center AS
SELECT
    CAST(TRIM(cost_center_id) AS VARCHAR) AS cost_center_id,
    CAST(TRIM(cost_center_name) AS VARCHAR) AS cost_center_name
FROM raw.cost_center
ORDER BY cost_center_id;

CREATE OR REPLACE TABLE stg.fx_rate AS
SELECT
    CAST(rate_date AS DATE) AS rate_date,
    CAST(UPPER(TRIM(currency_code)) AS VARCHAR) AS currency_code,
    CAST(rate_to_usd AS DECIMAL(38,8)) AS rate_to_usd
FROM raw.fx_rate
ORDER BY rate_date, currency_code;

CREATE OR REPLACE TABLE stg.gl_line AS
SELECT
    CAST(TRIM(line_id) AS VARCHAR) AS line_id,
    CAST(TRIM(journal_id) AS VARCHAR) AS journal_id,
    CAST(TRIM(event_id) AS VARCHAR) AS event_id,
    CAST(LOWER(TRIM(event_type)) AS VARCHAR) AS event_type,
    CAST(posting_date AS DATE) AS posting_date,
    CAST(TRIM(entity_id) AS VARCHAR) AS entity_id,
    CAST(TRIM(account_code) AS VARCHAR) AS account_code,
    CAST(NULLIF(TRIM(product_id), '') AS VARCHAR) AS product_id,
    CAST(NULLIF(TRIM(cost_center_id), '') AS VARCHAR) AS cost_center_id,
    CAST(UPPER(TRIM(currency_code)) AS VARCHAR) AS currency_code,
    CAST(debit_txn AS DECIMAL(38,8)) AS debit_txn,
    CAST(credit_txn AS DECIMAL(38,8)) AS credit_txn
FROM raw.gl_line
ORDER BY line_id;

CREATE OR REPLACE TABLE stg.budget AS
SELECT
    CAST(month AS DATE) AS month,
    CAST(TRIM(entity_id) AS VARCHAR) AS entity_id,
    CAST(LOWER(TRIM(pnl_category)) AS VARCHAR) AS pnl_category,
    CAST(budget_reporting AS DECIMAL(38,8)) AS budget_reporting
FROM raw.budget
ORDER BY month, entity_id, pnl_category;
