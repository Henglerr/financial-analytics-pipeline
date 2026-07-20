CREATE OR REPLACE TABLE core.dim_entity AS
SELECT entity_id, entity_name, functional_currency
FROM stg.entity
ORDER BY entity_id;

CREATE OR REPLACE TABLE core.dim_account AS
SELECT account_code, account_name, account_category, normal_balance, display_order
FROM stg.account
ORDER BY account_code;

CREATE OR REPLACE TABLE core.dim_product AS
SELECT product_id, product_name
FROM stg.product
ORDER BY product_id;

CREATE OR REPLACE TABLE core.dim_cost_center AS
SELECT cost_center_id, cost_center_name
FROM stg.cost_center
ORDER BY cost_center_id;
