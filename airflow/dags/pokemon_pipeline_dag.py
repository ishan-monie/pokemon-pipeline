"""Pokemon pipeline: Fivetran sync -> dbt run -> dbt test.

Runs weekly (the source rarely changes). Set the DAG param run_fivetran_sync to false to
re-run only the dbt steps, e.g. for a quick demo, since a Fivetran sync takes about 8 minutes.

Secrets come from environment variables, never from the repo:
  FIVETRAN_API_KEY (base64 key:secret), FIVETRAN_CONNECTION_ID,
  SNOWFLAKE_USER, SNOWFLAKE_PRIVATE_KEY_PATH (used by dbt/profiles.yml).
"""
import os
import time
from datetime import datetime, timedelta, timezone

import requests
from airflow import DAG
from airflow.providers.standard.operators.bash import BashOperator
from airflow.providers.standard.operators.python import PythonOperator

DBT_DIR = "/usr/local/airflow/dbt"
FIVETRAN_API = "https://api.fivetran.com/v1/connections"

default_args = {"owner": "ishan", "retries": 1, "retry_delay": timedelta(minutes=2)}


def _parse(ts):
    return datetime.fromisoformat(ts.replace("Z", "+00:00")) if ts else None


def sync_fivetran(**context):
    """Start a Fivetran sync for the connector and wait until it finishes."""
    if not context["params"]["run_fivetran_sync"]:
        print("run_fivetran_sync is false: skipping the Fivetran sync.")
        return
    conn_id = os.environ["FIVETRAN_CONNECTION_ID"]
    headers = {"Authorization": f"Basic {os.environ['FIVETRAN_API_KEY']}"}
    started = datetime.now(timezone.utc)

    requests.post(f"{FIVETRAN_API}/{conn_id}/sync", headers=headers, timeout=30).raise_for_status()
    print(f"Sync requested for connection {conn_id}")

    for _ in range(90):  # up to ~30 minutes
        time.sleep(20)
        r = requests.get(f"{FIVETRAN_API}/{conn_id}", headers=headers, timeout=30)
        r.raise_for_status()
        data = r.json()["data"]
        succeeded, failed = _parse(data.get("succeeded_at")), _parse(data.get("failed_at"))
        state = data["status"]["sync_state"]
        print(f"sync_state={state} succeeded_at={succeeded} failed_at={failed}")
        if failed and failed > started:
            raise RuntimeError("Fivetran sync failed")
        if succeeded and succeeded > started and state != "syncing":
            print("Fivetran sync finished")
            return
    raise TimeoutError("Fivetran sync did not finish in time")


with DAG(
    "pokemon_pipeline",
    description="Fivetran sync, then dbt run and dbt test on Snowflake",
    schedule="@weekly",
    start_date=datetime(2026, 12, 1),
    catchup=False,
    default_args=default_args,
    params={"run_fivetran_sync": True},
    tags=["pokemon", "fivetran", "dbt"],
) as dag:

    extract_load = PythonOperator(task_id="fivetran_sync", python_callable=sync_fivetran)

    dbt_run = BashOperator(
        task_id="dbt_run",
        # dbt packages are already installed in dbt/dbt_packages (run `dbt deps` once locally)
        bash_command=f"cd {DBT_DIR} && dbt run --profiles-dir .",
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=f"cd {DBT_DIR} && dbt test --profiles-dir .",
    )

    extract_load >> dbt_run >> dbt_test
