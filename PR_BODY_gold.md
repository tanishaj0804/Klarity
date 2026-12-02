## What and why

Gold layer in dbt (GOLD.MART), built on the Silver layer, plus the fixes found while proving it end to end.

**Gold models**
- SCD Type 2 customer history: `snap_customers` snapshot and `dim_customer`
- Point-in-time join `int_order_customer_pit`: each order gets the address the customer had when they bought. Covered by a dbt unit test.
- Incremental `fct_order_items`: merge on a composite key, reprocess window for recent and open orders, deletes handled by a post-hook
- `fct_orders` with a Jinja-pivoted payment mix, `dim_date`, `dim_product`, `dim_seller` (model contract)
- RFM scoring (NTILE), cohort retention (LAG), late-delivery impact, 7-day rolling z-score anomaly flags
- Macros `pivot_sum` and `delete_missing_rows`; generic tests `not_negative` and `valid_timeline`; four reconciliation tests

**Fixes and tooling**
- Fivetran writes MySQL data to a different Bronze schema than dbt was reading. Schema setting corrected, and `reconcile_bronze.py` no longer hard-codes the schema name.
- `check_quarantine_vs_log.py` ignores reviews that the simulator deleted later
- `run_dbt.py` runs dbt inside Python, because Windows blocks `dbt.exe`
- `cleanup_interrupted_run.py` removes customers left behind by an interrupted simulator run
- Sprint 3 issue script

**Evidence**
- `docs/evidence/s2-08-bronze-reconciliation.md`: all checks pass after the schema fix
- `docs/evidence/s2-silver-quarantine-check.md`: quarantine check against the simulator log
- `docs/evidence/s2-09-changes-reach-bronze.md`: inserts, updates and deletes reach Bronze
- `docs/evidence/s3-03-scd2-proof.md`: a customer with two address versions and their old and new orders

`dbt build` passes (112 steps).

Closes #35, closes #36, closes #37, closes #38, closes #39, closes #40, closes #42, closes #29

Left open on purpose: #41 (governance: contract and unit test are done, source freshness and the dashboard exposure are not).

## Checklist

- [x] Acceptance criteria met and demonstrated
- [x] Safe to re-run
- [x] Tests or checks pass
- [x] Docs updated
- [x] No secrets or hard-coded paths
