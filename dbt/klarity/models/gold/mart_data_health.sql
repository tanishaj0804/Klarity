-- Data health in Gold, so a dashboard that may only read GOLD (role REPORTER) can show it.
-- One tidy table with three groups:
--   quarantine   rows kept out of Silver, by source table and reason (from slv_quarantine)
--   dq_flag      problems that stay in Silver but are visible (from slv_dq_flags)
--   rows_silver / rows_gold   row counts of the main tables, for the Bronze > Silver > Gold strip
select 'quarantine' as metric_group, source_table as object_name, reason_code as metric, count(*) as value,
       current_timestamp as measured_at
from {{ ref('slv_quarantine') }}
group by source_table, reason_code

union all
select 'dq_flag', source_table, flag, count(*), current_timestamp
from {{ ref('slv_dq_flags') }}
group by source_table, flag

union all select 'rows_silver', 'slv_orders', 'rows', count(*), current_timestamp from {{ ref('slv_orders') }}
union all select 'rows_silver', 'slv_order_items', 'rows', count(*), current_timestamp from {{ ref('slv_order_items') }}
union all select 'rows_silver', 'slv_order_payments', 'rows', count(*), current_timestamp from {{ ref('slv_order_payments') }}
union all select 'rows_silver', 'slv_reviews', 'rows', count(*), current_timestamp from {{ ref('slv_reviews') }}
union all select 'rows_silver', 'slv_customers', 'rows', count(*), current_timestamp from {{ ref('slv_customers') }}
union all select 'rows_silver', 'slv_products', 'rows', count(*), current_timestamp from {{ ref('slv_products') }}
union all select 'rows_silver', 'slv_sellers', 'rows', count(*), current_timestamp from {{ ref('slv_sellers') }}

union all select 'rows_gold', 'fct_orders', 'rows', count(*), current_timestamp from {{ ref('fct_orders') }}
union all select 'rows_gold', 'fct_order_items', 'rows', count(*), current_timestamp from {{ ref('fct_order_items') }}
union all select 'rows_gold', 'dim_customer', 'rows', count(*), current_timestamp from {{ ref('dim_customer') }}
union all select 'rows_gold', 'dim_product', 'rows', count(*), current_timestamp from {{ ref('dim_product') }}
union all select 'rows_gold', 'dim_seller', 'rows', count(*), current_timestamp from {{ ref('dim_seller') }}
