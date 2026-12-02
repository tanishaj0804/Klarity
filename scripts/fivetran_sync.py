"""Ask Fivetran to sync one or more connectors and wait until each one finishes.

    python scripts/fivetran_sync.py <connector_id> [<connector_id> ...]

Settings (in .env):
    FIVETRAN_API_KEY, FIVETRAN_API_SECRET     Fivetran: your name (bottom left) > API key
Connector id: open the connector in Fivetran, the id is in the URL and on the Setup tab.
Uses only the Python standard library. Exit code 1 if a sync fails or takes too long.
"""
import base64
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone

API = "https://api.fivetran.com/v1"


def _call(method, path, key, secret, body=None):
    token = base64.b64encode(f"{key}:{secret}".encode()).decode()
    req = urllib.request.Request(
        f"{API}{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Basic {token}", "Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read() or b"{}")


def parse_time(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def sync_done(data, started):
    """True when the connector is idle and its last success is newer than the moment we asked."""
    status = data.get("status", {})
    if status.get("sync_state") == "syncing":
        return False
    ok, failed = parse_time(data.get("succeeded_at")), parse_time(data.get("failed_at"))
    if failed and failed >= started and (not ok or failed >= ok):
        raise RuntimeError(f"Fivetran sync failed at {data.get('failed_at')} (see the connector's Status tab)")
    return bool(ok and ok >= started)


def run(connector_id, key, secret, timeout=1800, poll=20, call=_call, sleep=time.sleep):
    started = datetime.now(timezone.utc)
    call("POST", f"/connectors/{connector_id}/sync", key, secret, {"force": True})
    print(f"{connector_id}: sync requested", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        sleep(poll)
        data = call("GET", f"/connectors/{connector_id}", key, secret).get("data", {})
        if sync_done(data, started):
            print(f"{connector_id}: sync finished at {data.get('succeeded_at')}", flush=True)
            return
    raise TimeoutError(f"{connector_id}: still not finished after {timeout} seconds")


def main(argv):
    key, secret = os.environ.get("FIVETRAN_API_KEY"), os.environ.get("FIVETRAN_API_SECRET")
    if not key or not secret or not argv:
        raise SystemExit("Usage: fivetran_sync.py <connector_id> ...   (needs FIVETRAN_API_KEY and FIVETRAN_API_SECRET in .env)")
    for connector in argv:
        run(connector, key, secret)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
