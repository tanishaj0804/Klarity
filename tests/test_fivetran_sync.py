import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fivetran_sync as fs  # noqa: E402


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def test_still_syncing_is_not_done():
    now = datetime.now(timezone.utc)
    assert not fs.sync_done({"status": {"sync_state": "syncing"}, "succeeded_at": iso(now)}, now - timedelta(minutes=1))


def test_old_success_does_not_count():
    now = datetime.now(timezone.utc)
    assert not fs.sync_done({"status": {"sync_state": "scheduled"}, "succeeded_at": iso(now - timedelta(hours=3))}, now)


def test_new_success_counts():
    now = datetime.now(timezone.utc)
    assert fs.sync_done({"status": {"sync_state": "scheduled"}, "succeeded_at": iso(now + timedelta(minutes=2))}, now)


def test_new_failure_raises():
    now = datetime.now(timezone.utc)
    with pytest.raises(RuntimeError):
        fs.sync_done({"status": {"sync_state": "rescheduled"}, "failed_at": iso(now + timedelta(minutes=1)),
                      "succeeded_at": iso(now - timedelta(days=1))}, now)


def test_run_waits_then_returns():
    start = datetime.now(timezone.utc)
    answers = iter([{"data": {"status": {"sync_state": "syncing"}}},
                    {"data": {"status": {"sync_state": "scheduled"}, "succeeded_at": iso(start + timedelta(minutes=5))}}])
    calls = []

    def fake(method, path, key, secret, body=None):
        calls.append((method, path))
        return {} if method == "POST" else next(answers)

    fs.run("abc", "k", "s", timeout=60, poll=0, call=fake, sleep=lambda s: None)
    assert calls[0] == ("POST", "/connectors/abc/sync")
    assert len(calls) == 3
