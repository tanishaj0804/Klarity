# Airflow and the Metabase dashboard: setup

Both run in Docker on the EC2 host, next to the three databases. Do the steps in order.

## 1. Put the files in the repo (your laptop, PowerShell)
Unzip `klarity-platform.zip` over the repo folder (it adds files, it replaces none). Then:

```powershell
git checkout main; git pull
git checkout -b feature/s3-airflow-dashboard
# merge dbt/klarity/models/gold/schema_additions_data_health.yml into schema.yml (copy its model block under "models:")
python scripts/run_dbt.py build --select mart_data_health
python -m pytest -q tests/test_fivetran_sync.py
git add -A
git commit --no-verify -m "Airflow DAG, Metabase dashboard, Fivetran trigger, data health mart"
git push -u origin feature/s3-airflow-dashboard
```
Open the pull request, write `Closes #<issue>` for the Airflow and dashboard issues, and merge it when CI is green.

## 2. Snowflake (Snowsight, as ACCOUNTADMIN)
```sql
GRANT ROLE REPORTER TO USER DBT_USER;
```
Metabase will read Gold as REPORTER. It cannot change anything.

## 3. Fivetran
- Your name (bottom left) > API key > generate. Copy the key and the secret.
- Open the PostgreSQL connector and the MySQL connector. The connector id is on the Setup tab (and in the address bar).

## 4. The EC2 host
Connect with your usual SSH or EC2 Instance Connect, then:

```bash
cd ~/klarity && git pull          # get the merged branch (or: git checkout feature/s3-airflow-dashboard)
free -h                           # you want at least 3 GB under "available". If not, stop the Oracle simulator tests first.
nano .env                         # add the lines from .env.additions.example and fill them in
mkdir -p ~/.snowflake_keys        # then copy your private key into it, named dbt_user.p8
echo "AIRFLOW_UID=$(id -u)" >> .env
```
From your laptop, copy the key (PowerShell; replace the paths and address):
```powershell
scp -i <your-ec2-key>.pem "C:\Users\Tanisha.Jain\.snowflake_keys\<your-key-file>" ec2-user@<ec2-ip>:~/.snowflake_keys/dbt_user.p8
```
In the AWS console, security group of the instance: add inbound TCP 8080 and 3000, source **My IP** only.

Start everything (the first build takes about 10 minutes):
```bash
docker compose -f infra/aws/docker-compose.platform.yml up -d --build
docker compose -f infra/aws/docker-compose.platform.yml logs -f airflow     # Ctrl+C when you see the scheduler running
```

## 5. Airflow
Open `http://<ec2-ip>:8080`. You will see the DAG `klarity_daily`.
1. Switch it on (the toggle at the left of its name).
2. Press the play button, then Trigger. Open the run and watch the Graph.
3. Order of work: `load_oracle`, `sync_postgres` and `sync_mysql` run first. Then `dbt_build` and `reconcile_bronze`.
4. A failed task turns red. Click it, then Logs. The log is the same text you see when you run the command by hand.

It also runs by itself at 06:00 UTC each day.

## 6. Metabase
Open `http://<ec2-ip>:3000`.
1. Create your admin account (this is only for Metabase).
2. Add your data > Snowflake, with these values:
   - Display name: **Klarity Gold** (exactly, the script looks for this name)
   - Account: your account (for example `VVEYVMF-LN90377`)
   - Warehouse: `TRANSFORM_WH`   Database: `GOLD`   Role: `REPORTER`   Username: `DBT_USER`
   - Authentication: key pair. Enter the key file path `/keys/dbt_user.p8` (or upload the file).
   - Schemas: only include `MART`.
3. Save. Metabase scans the tables.

Then build the dashboard from your laptop (or the EC2 host):
```powershell
$env:METABASE_PASSWORD = "<your Metabase password>"
python scripts/setup_metabase.py --url http://<ec2-ip>:3000 --user <your Metabase email>
```
It prints each question it creates and the dashboard link. The dashboard has five tabs: Overview, Revenue and products, Customers, Delivery and reviews, Data health. To rebuild it, add `--replace`.

## 7. Demo flow
1. Show the Metabase dashboard (the numbers).
2. Run the simulator on EC2 (`python sources/daily_changes.py`).
3. In Airflow, trigger `klarity_daily` and show the graph going green.
4. Refresh Metabase. Orders go up, the Data health tab shows new quarantined rows, and Customers shows new moves.

If Metabase shows old numbers, open the question and press the refresh icon, or Admin > Performance and turn caching off.

## If something fails
| Symptom | Cause and fix |
|---|---|
| `load_oracle` fails with a connection error | Oracle is still starting. `docker logs klarity-oracle`, wait until it says ready, then Clear the task in Airflow. |
| `sync_*` says `Usage:` | The connector id or API key is missing in `.env`. Edit it and run `docker compose ... up -d` again. |
| `dbt_build` says Missing in your .env file | The Snowflake lines are not in `.env` on EC2. |
| `dbt_build` cannot open the key | The file is not at `~/.snowflake_keys/dbt_user.p8`. |
| Permission denied writing `dbt/klarity/target` | `AIRFLOW_UID` is missing in `.env`. Add it, then `docker compose ... up -d --force-recreate`. |
| Metabase cannot connect | `GRANT ROLE REPORTER TO USER DBT_USER;` was not run, or the key is not registered for that user. |
| Data health tab is empty | `mart_data_health` was not built. Run step 1 again. |
| Pages do not open | The security group does not allow 8080 or 3000 from your current IP. Your IP changes between networks. |

Stop everything after the demo: `docker compose -f infra/aws/docker-compose.platform.yml down`.
