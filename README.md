# Klarity

End-to-end retail data engineering platform designed to eliminate operational data silos and transform raw source data into governed, trusted business intelligence.

> **Pipeline:** Oracle, MySQL & PostgreSQL (EC2 Docker) → Fivetran & Python Loader → Snowflake (`BRONZE` / `SILVER` / `GOLD`) → dbt Core → Apache Airflow → Metabase Dashboard.

---

## 1. Business problem

A fictional retailer keeps its operational data in three separate systems:

| System | Host | Tables |
| --- | --- | --- |
| **Oracle XE** | EC2 Docker (`klarity-oracle`) | `orders`, `order_items`, `order_payments` |
| **MySQL 8** | EC2 Docker (`klarity-mysql`) | `customers`, `order_reviews` |
| **PostgreSQL 16** | EC2 Docker (`klarity-postgres`, `wal_level=logical`) | `products`, `sellers`, `category_translation`, `geolocation` |

Because the data is split across three databases with no cross-system foreign keys, nobody can answer cross-domain questions such as *"what is revenue by month and category?"* or *"how does delivery delay impact review scores?"*.

Klarity solves this by:
1. Copying all three systems into **Snowflake Bronze** (Fivetran log-based sync for MySQL & PostgreSQL; Python full-refresh loader for Oracle XE per [ADR 0006](docs/adr/0006-oracle-injestion-fallback.md)).
2. Cleaning, deduplicating, quarantining bad rows, and building a tested star schema + KPI marts with **dbt Core** (**Silver** & **Gold**).
3. Orchestrating the daily pipeline and failure alerts with **Apache Airflow** on EC2 ([ADR 0007](docs/adr/0007-airflow-and-metabase.md)).
4. Serving a 5-tab **Metabase** analytics and data-health dashboard reading exclusively from `GOLD.MART` via the read-only `REPORTER` role.

**Data:** The public [Olist Brazilian e-commerce dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (~100k orders, 9 CSV files, licensed CC BY-NC-SA 4.0; CSVs are not stored in Git). A simulator (`sources/daily_changes.py`) generates ongoing orders, status transitions, address moves, and deliberate data-quality issues (duplicates, mixed-case text, negative prices, impossible timelines, orphan orders) to verify the pipeline end to end.

---

## 2. Architecture

```mermaid
flowchart LR
  subgraph SRC[Source systems on EC2 Docker]
    O[(Oracle XE<br/>orders, items, payments)]
    M[(MySQL 8<br/>customers, reviews)]
    P[(PostgreSQL 16<br/>products, sellers, categories)]
  end

  M & P -->|SSH tunnel / CDC| F[Fivetran]
  O -->|Python loader<br/>ADR 0006| B
  F --> B

  subgraph SF[Snowflake]
    B[BRONZE<br/>raw copy] -->|dbt staging + silver| S[SILVER.CORE<br/>clean + quarantine]
    S -->|dbt snapshot + gold| G[GOLD.MART<br/>star schema + marts]
  end

  G -->|REPORTER role| MB[Metabase<br/>5-tab dashboard]
  AF[Airflow on EC2<br/>klarity_daily DAG] -. triggers .-> F
  AF -. runs loader, dbt build & reconcile .-> SF
```

| Layer | Built by | Rule |
| --- | --- | --- |
| **Bronze** (`BRONZE`) | Fivetran + `load_oracle_to_snowflake.py` | Exact copy of sources. Never edited by hand. |
| **Silver** (`SILVER.CORE`) | dbt (`stg_*`, `slv_*`, `rej_*`) | Typed, deduplicated, standardised. Bad rows routed to `slv_quarantine` with reason codes; non-fatal warnings logged in `slv_dq_flags`. |
| **Gold** (`GOLD.MART`) | dbt (`dim_*`, `fct_*`, `mart_*`, `snap_customers`) | Star schema (with SCD Type 2 customer history & point-in-time joins), incremental facts, and KPI marts. Only layer read by Metabase. |

Architecture Decision Records are documented in [`docs/adr/`](docs/adr/).

---

## 3. Requirements & KPIs

Full specification: [`docs/01-requirements.md`](docs/01-requirements.md).

### Business questions
1. What is revenue by month and category, and how fast is it growing (MoM, YoY, 3-month moving average)?
2. Which categories and products drive the most revenue, and how concentrated is revenue (Pareto)?
3. Which sellers deliver late, how late, and where in the journey is the delay?
4. How does delivery delay affect review scores, by category and seller?
5. How many new customers per month, where are they, and do they come back?
6. Do customers return? Cohort retention by first-order month.
7. What is customer lifetime value by cohort, and who are the top segments (RFM)?
8. Which sellers should be rewarded or put on watch?
9. How do payment method and instalments affect order value and cancellations?
10. Is the platform data healthy right now (quarantined rows, DQ flags, row counts across layers)?

### KPIs & Gold models

| Tier | KPIs / Models |
| --- | --- |
| **1. Business** | GMV, Net Revenue, Average Order Value, Payment Mix (`paid_credit_card`, `paid_boleto`, `paid_voucher`, `paid_debit_card`), Cancellation Rate (`fct_orders`, `fct_order_items`, `dim_product`, `dim_date`) |
| **2. Customer** | New & Repeat Customers, SCD Type 2 Address History (`dim_customer`, `snap_customers`), Cohort Retention (`mart_cohort_retention`), RFM Segments (`mart_customer_rfm`) |
| **3. Operations & Sellers** | On-Time Delivery Rate, Lead-Time Breakdown (`hours_to_approval`, `hours_to_carrier`, `hours_in_transit`), Delay vs Review Score (`mart_late_delivery_impact`), Daily Order Anomaly Z-Scores (`mart_daily_orders_anomaly`), Seller Dimension (`dim_seller`) |
| **4. Pipeline Health** | Quarantined rows by reason, DQ warning flags, Silver & Gold row counts (`mart_data_health`), plus `scripts/reconcile_bronze.py` |

### Metabase Dashboard (5 Tabs)
Built programmatically via `scripts/setup_metabase.py` (reads `GOLD.MART` using the `REPORTER` role):
1. **Overview** — Revenue, Orders, AOV, On-Time %, Avg Review, Repeat Customers %, Monthly Orders & Revenue
2. **Revenue and products** — Top 10 Categories, Payment Methods, Revenue by Purchase State vs Current State
3. **Customers** — RFM Segments, Segment Metrics, Cohort Return %, Customers Who Moved (SCD2 proof & history)
4. **Delivery and reviews** — Review Score & 1-Star Share by Lateness Bucket, Daily Orders & 7-Day Rolling Average, Anomaly Days (`|z| > 3`), Stage Hours Breakdown
5. **Data health** — Quarantined Rows by Reason, DQ Flags, Silver & Gold Row Counts

---

## 4. Tech stack

Oracle XE · MySQL 8 · PostgreSQL 16 · Docker & Docker Compose · Fivetran · Snowflake · dbt Core · Apache Airflow 3.0 · Metabase · Python 3.11+ · GitHub Actions (CI) · AWS EC2 · DBeaver

---

## 5. Repository structure

```text
Klarity/
├── README.md
├── CONTRIBUTING.md                     <- branching, commits, PR rules, Definition of Done
├── .github/workflows/ci.yml            <- pre-commit + pytest CI on pull requests
├── .env.snowflake.example              <- Snowflake env var template
├── .env.additions.example              <- EC2 Airflow & Fivetran env var template
├── requirements.txt                    <- Python dependencies (sources, scripts, tests)
├── requirements-dbt.txt                <- Isolated dbt-snowflake dependencies
├── airflow/
│   ├── Dockerfile                      <- Airflow 3.0.6 with isolated venv-app & venv-dbt
│   ├── dags/klarity_daily.py           <- Daily DAG (06:00 UTC): load/sync -> dbt build & reconcile
│   └── include/alerts.py               <- Slack/log failure alert callback
├── dbt/klarity/
│   ├── dbt_project.yml                 <- Materializations, Bronze schema vars, Gold config
│   ├── profiles.yml                    <- Env-var driven Snowflake key-pair profile
│   ├── macros/                         <- pivot_sum, delete_missing_rows, generate_schema_name
│   ├── snapshots/snap_customers.sql    <- SCD Type 2 customer snapshot
│   ├── models/
│   │   ├── staging/                    <- stg_* views & _sources.yml
│   │   ├── silver/                     <- slv_* tables, rej_* views, slv_quarantine, slv_dq_flags
│   │   └── gold/                       <- dim_*, fct_*, mart_*, intermediate/int_order_customer_pit
│   └── tests/                          <- Singular & generic data quality / reconciliation tests
├── docs/                               <- Charter, requirements, runbooks, ADRs (0001-0007), evidence/
├── infra/
│   ├── aws/                            <- EC2 source compose, platform compose (Airflow + Metabase), prep SQL
│   ├── local/                          <- Local Docker Compose for source DBs
│   └── snowflake/                      <- Warehouse, roles (LOADER/TRANSFORMER/REPORTER), resource monitor SQL
├── scripts/                            <- EC2 host manager, key gen, Fivetran trigger, dbt runner, Metabase setup, reconciliation
├── sources/                            <- Source DB DDL, Olist loader, Oracle->Snowflake loader, daily simulator, profiling
└── tests/                              <- pytest suite (SQLite end-to-end, moto AWS, Bronze/Fivetran unit tests)
```

---

## 6. Getting started & daily operations

Prerequisites: Git, Python 3.11+, Docker Desktop, AWS CLI v2.

### Local Python environments
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Separate venv for dbt Core (avoids dependency conflicts)
python -m venv .venv-dbt
.\.venv-dbt\Scripts\Activate.ps1
pip install -r requirements-dbt.txt python-dotenv
```

### Common commands
```powershell
# Run automated Python test suite
python -m pytest tests -q

# Start / stop the EC2 host & update .env.aws + firewall
python scripts/aws_host.py start --env-file .env.aws
python scripts/aws_host.py allow-my-ip --label home
python scripts/aws_host.py status
python scripts/aws_host.py stop

# Run dbt (loads .env automatically)
python scripts/run_dbt.py debug
python scripts/run_dbt.py build

# Verify Snowflake Bronze & Quarantine
python scripts/check_snowflake.py
python scripts/reconcile_bronze.py --skip geolocation
python scripts/check_quarantine_vs_log.py --log logs/change_log_aws.jsonl
```

For full setup of Airflow and Metabase on EC2, see [`docs/airflow-and-dashboard.md`](docs/airflow-and-dashboard.md).
For Bronze and Silver setup details, see [`docs/Klarity-Bronze-Silver-Instructions.md`](docs/Klarity-Bronze-Silver-Instructions.md).

---

## 7. Security & cost rules

- Root AWS account protected with MFA; daily work via IAM user; all AWS resources tagged `project=Klarity`.
- **No secrets in Git:** `.env*` (except `*.example`) and `*.p8` private keys are gitignored. Snowflake service users (`FIVETRAN_USER`, `DBT_USER`, `APP_USER`) authenticate via RSA key pairs (`scripts/make_snowflake_keys.py`).
- **Least privilege in Snowflake:** `LOADER` writes `BRONZE` only; `TRANSFORMER` reads `BRONZE` and owns `SILVER` & `GOLD`; `REPORTER` reads `GOLD.MART` only.
- **Network security:** No database or platform port open to `0.0.0.0/0` (`scripts/aws_host.py` restricts rules to your IP and Fivetran CIDRs).
- **Cost controls:** Snowflake `KLARITY_MONITOR` resource monitor (`XSMALL` warehouses with 60s auto-suspend), Fivetran `geolocation` (1M rows) excluded to stay within the 500k MAR free tier, and EC2 stopped when idle.

---

## 8. Deliverables & acceptance status

| # | Deliverable | Status |
| --- | --- | --- |
| 1 | Three populated source databases on EC2 with daily change simulator (`daily_changes.py`) | ✅ |
| 2 | Automated ingestion into Snowflake Bronze (Fivetran + Oracle loader), reconciled (`reconcile_bronze.py`) | ✅ |
| 3 | Tested and documented Silver and Gold layers (`dbt build` with SCD2, incremental merge, quarantine & marts) | ✅ |
| 4 | Daily orchestrated pipeline with Slack/log alerting (`klarity_daily` Airflow DAG) | ✅ |
| 5 | CI/CD on GitHub Actions (`pre-commit` + `pytest`), key-pair auth & least-privilege roles | ✅ |
| 6 | 5-tab Metabase dashboard (`setup_metabase.py`, reading `GOLD.MART` via `REPORTER`) | ✅ |
| 7 | Handover pack: runbook, data dictionary, architecture/ADRs, cost report | 🔄 In progress |

### Acceptance criteria
- [x] Insert/update/delete rows at the source, run the pipeline, see changes reflected on the dashboard
- [x] Row counts and totals reconcile source to Bronze (`21 passed, 0 failed`) and Silver to Gold
- [x] `dbt build` and `dbt test` pass green
- [x] Daily Airflow DAG runs and alerts on failure
- [x] No secrets in the repo
- [ ] Security group verified free of `0.0.0.0/0` rules (`S2-07` final proof)
- [ ] Final handover runbook & cost report signed off
