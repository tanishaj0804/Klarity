"""Failure alert for the Klarity DAG: always logs, and posts to Slack when SLACK_WEBHOOK_URL is set."""
import json
import os
import urllib.request


def notify_failure(context):
    ti = context["task_instance"]
    text = f"Klarity pipeline: task '{ti.task_id}' in DAG '{ti.dag_id}' failed (try {ti.try_number}). Open Airflow for the log."
    print(f"ALERT: {text}")
    url = os.environ.get("SLACK_WEBHOOK_URL")
    if not url:
        return
    try:
        req = urllib.request.Request(url, data=json.dumps({"text": text}).encode(), headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as exc:  # an alert problem must never hide the real failure
        print(f"ALERT could not be sent: {exc}")
