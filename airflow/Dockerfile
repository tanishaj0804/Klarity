# Airflow for Klarity. Airflow itself stays clean. The project's two Python environments live beside it
# (dbt pins versions that clash with the loader's), and the DAG calls each one by its full path.
FROM apache/airflow:3.0.6-python3.11

COPY requirements-dbt.txt /tmp/requirements-dbt.txt

RUN python -m venv /home/airflow/venv-app \
 && /home/airflow/venv-app/bin/pip install --no-cache-dir python-dotenv pandas "sqlalchemy>=2.0" oracledb \
      mysql-connector-python psycopg2-binary "snowflake-connector-python[pandas]" cryptography \
 && python -m venv /home/airflow/venv-dbt \
 && /home/airflow/venv-dbt/bin/pip install --no-cache-dir -r /tmp/requirements-dbt.txt python-dotenv \
 && chmod -R g=u /home/airflow/venv-app /home/airflow/venv-dbt
