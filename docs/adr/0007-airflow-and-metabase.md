# 0007. Airflow and Metabase run on the EC2 host

Status: accepted

## Context
The architecture needs an orchestrator and a dashboard. The first dashboard was a Streamlit page, then a Node.js
app. Both meant maintaining a small web application for a project whose point is the data pipeline.

## Decision
- Airflow runs in Docker on the same EC2 host as the three databases. One DAG, `klarity_daily`, loads Oracle
  (Python loader), syncs PostgreSQL and MySQL (Fivetran API), then runs `dbt build` and the Bronze reconciliation.
- Metabase runs in Docker next to it and reads only the Gold schema (`GOLD.MART`) with the read-only REPORTER role.
  Questions are plain SQL, stored in `scripts/setup_metabase.py`, so the dashboard can be rebuilt with one command.

## Why
- Docker is already in use on the host, and the databases are reachable on the host gateway.
- Metabase connects to Snowflake with key-pair login and needs no custom frontend code.
- The dashboard stays a view of Gold. The business logic stays in dbt.

## Consequences
- Needs about 3 GB of free memory beside the databases. The bootstrap script already adds swap.
- Ports 8080 (Airflow) and 3000 (Metabase) must be limited to the developer's IP in the security group.
- Metabase keeps its own settings in a Docker volume. Back up or recreate it with `setup_metabase.py --replace`.
