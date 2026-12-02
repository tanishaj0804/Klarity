"""Klarity daily pipeline.

    load_oracle ─┐
    sync_postgres ├─> dbt_build  (Bronze > Silver > Gold, with all tests)
    sync_mysql  ─┘ └> reconcile_bronze  (source vs Bronze, shown as its own result)

Oracle has no change capture here, so a Python loader replaces its three Bronze tables each run (ADR 0006).
PostgreSQL and MySQL are synced by Fivetran. dbt only starts when all three loads succeed.
The project's code is mounted at /opt/klarity. Its two Python environments are called by full path.
"""
from datetime import datetime, timedelta

from airflow.providers.standard.operators.bash import BashOperator
from airflow.sdk import DAG

from alerts import notify_failure

REPO = "/opt/klarity"
APP = "/home/airflow/venv-app/bin/python"   # loader, Fivetran trigger, reconciliation
DBT = "/home/airflow/venv-dbt/bin/python"   # dbt (run in-process by scripts/run_dbt.py)

default_args = {
    "owner": "tanisha",
    "retries": 1,
    "retry_delay": timedelta(minutes=2),
    "on_failure_callback": notify_failure,
}

with DAG(
    dag_id="klarity_daily",
    description="Load the three sources into Bronze, then build and test Silver and Gold with dbt.",
    start_date=datetime(2026, 11, 1),
    schedule="0 6 * * *",          # 06:00 every day, server time (UTC)
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["klarity"],
) as dag:

    def bash(task_id, command, **kw):
        return BashOperator(task_id=task_id, bash_command=command, cwd=REPO, **kw)

    load_oracle = bash("load_oracle", f"{APP} sources/load_oracle_to_snowflake.py",
                       execution_timeout=timedelta(minutes=20))
    sync_postgres = bash("sync_postgres", f'{APP} scripts/fivetran_sync.py "$FIVETRAN_POSTGRES_CONNECTOR_ID"',
                         execution_timeout=timedelta(minutes=40))
    sync_mysql = bash("sync_mysql", f'{APP} scripts/fivetran_sync.py "$FIVETRAN_MYSQL_CONNECTOR_ID"',
                      execution_timeout=timedelta(minutes=40))

    dbt_build = bash("dbt_build", f"{DBT} scripts/run_dbt.py build",
                     retries=0, execution_timeout=timedelta(minutes=45))
    reconcile = bash("reconcile_bronze", f"{APP} scripts/reconcile_bronze.py --skip geolocation",
                     retries=0, execution_timeout=timedelta(minutes=10))

    [load_oracle, sync_postgres, sync_mysql] >> dbt_build
    [load_oracle, sync_postgres, sync_mysql] >> reconcile
