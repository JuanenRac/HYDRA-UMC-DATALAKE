# =============================================================================
# HYDRA-UMC-DATALAKE - tests/test_service_resilience.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""One token must not open the other routes to a web page; a wrong clock must not
cost data; what the operator removes must stop; the service keeps answering while
it reads or purges; a copy can be put back."""
from __future__ import annotations

import http.client
import json
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import pytest

from hydra_umc_datalake import export as export_module
from hydra_umc_datalake import main as main_module
from hydra_umc_datalake import store as store_module
from hydra_umc_datalake.api import DatalakeServer
from hydra_umc_datalake.plan import apply_plan, parse_plan
from hydra_umc_datalake.store import Sample, TimeSeriesStore, now_ms

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

DAY = 86_400_000
TOKEN = "t" * 24


@contextmanager
def running(store: TimeSeriesStore, **options) -> Iterator[tuple[DatalakeServer, int]]:
    server = DatalakeServer(("127.0.0.1", 0), store, **options)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def ask(port: int, method: str, path: str, payload: object | None = None, **headers: str) -> tuple[int, str]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        body = None if payload is None else json.dumps(payload)
        connection.request(method, path, body=body, headers={"Content-Type": "application/json", **headers})
        response = connection.getresponse()
        return response.status, response.read().decode()
    finally:
        connection.close()


def sample(ts: int, value: float = 1.0, sequence: int = 0, kind: str = "temp") -> Sample:
    return Sample(source_id="a", kind=kind, timestamp=ts, fields={"v": value}, sequence=sequence)


def body(ts: int) -> dict:
    return {"sourceId": "a", "kind": "temp", "timestamp": ts, "fields": {"v": 1}}


# ------------------------------------------------------------------ a token of one role
def test_a_token_of_one_role_does_not_open_the_others_to_a_web_page() -> None:
    store = TimeSeriesStore(":memory:")
    page = {"Origin": "http://evil.example"}
    with running(store, tokens={"admin": TOKEN}) as (_, port):
        assert ask(port, "POST", "/ingest", body(now_ms()), **page)[0] == 421
        assert ask(port, "GET", "/query?kind=temp&field=v", Host="evil.example")[0] == 421
        # the route the token does protect asks for it, whatever the name
        assert ask(port, "POST", "/retention/apply", Host="cell.example")[0] == 401
        # and a local client is served as before
        assert ask(port, "POST", "/ingest", body(now_ms()))[0] == 202
    assert store.sample_count() == 1


def test_a_route_with_its_token_is_served_under_any_name() -> None:
    with running(TimeSeriesStore(":memory:"), tokens={"ingest": TOKEN}) as (_, port):
        auth = {"Authorization": f"Bearer {TOKEN}", "Host": "cell.example"}
        assert ask(port, "POST", "/ingest", body(now_ms()), **auth)[0] == 202


# ------------------------------------------------------------------ clocks
def test_a_clock_a_year_ahead_does_not_take_the_history(monkeypatch: pytest.MonkeyPatch) -> None:
    store = TimeSeriesStore(":memory:")
    real = now_ms()
    store.insert_many([sample(real - i * 1000) for i in range(100)])
    store.set_retention_policy(kind="temp", field="v", retention_ms=30 * DAY)
    monkeypatch.setattr(store_module, "now_ms", lambda: real + 365 * DAY)
    assert store.apply_retention() == 0
    assert store.sample_count() == 100


def test_old_data_still_expires_when_the_store_is_being_fed() -> None:
    store = TimeSeriesStore(":memory:")
    real = now_ms()
    store.insert_many([sample(real - 40 * DAY), sample(real)])
    store.set_retention_policy(kind="temp", field="v", retention_ms=30 * DAY)
    assert store.apply_retention() == 1


def test_a_store_whose_clock_is_behind_asks_to_send_again_instead_of_refusing() -> None:
    store = TimeSeriesStore(":memory:")
    ahead = now_ms() + 10 * 60_000
    with running(store) as (_, port):
        # nothing stored says the clock is wrong: the sample is the odd one
        assert ask(port, "POST", "/ingest", body(ahead))[0] == 400
        store.insert(sample(ahead))
        for path, payload in (("/ingest", body(ahead)), ("/ingest/batch", {"samples": [body(ahead)]})):
            status, text = ask(port, "POST", path, payload)
            assert status == 503 and json.loads(text)["reason"] == "clock", (path, status, text)
        metrics = ask(port, "GET", "/metrics")[1]
    assert 'hydra_umc_datalake_rejected_total{reason="clock"} 2' in metrics
    assert 'hydra_umc_datalake_rejected_total{reason="invalid"} 1' in metrics


# ------------------------------------------------------------------ what was removed stops
def test_a_tier_taken_out_of_the_plan_stops() -> None:
    store = TimeSeriesStore(":memory:")
    two = parse_plan({"tiers": [{"kind": "temp", "field": "v", "raw": "1d", "bucket": "1h"},
                                {"kind": "other", "field": "v", "raw": "1d", "bucket": "1h"}]})
    apply_plan(store, two, dry_run=True, fine_rollups=False, max_buckets=10)
    store.set_downsample_policy(kind="by-hand", field="v", raw_ms=DAY, bucket_ms=3_600_000)
    apply_plan(store, two[:1], dry_run=True, fine_rollups=False, max_buckets=10)
    assert {p["kind"] for p in store.list_downsample_policies()} == {"temp", "by-hand"}


def test_a_retention_policy_can_be_removed() -> None:
    store = TimeSeriesStore(":memory:")
    store.set_retention_policy(kind="temp", field="v", retention_ms=DAY)
    with running(store) as (_, port):
        status, text = ask(port, "POST", "/retention", {"kind": "temp", "field": "v", "remove": True})
        assert status == 200 and json.loads(text)["removed"] is True
    assert store.list_retention_policies() == []


def test_dropping_the_default_retention_option_drops_its_policy() -> None:
    store = TimeSeriesStore(":memory:")
    store.default_retention_from_option(DAY)
    assert store.get_retention_policy(kind="*", field="*") == DAY
    assert "removed" in (store.default_retention_from_option(0) or "")
    assert store.get_retention_policy(kind="*", field="*") is None
    # one set over the API is not the option's to remove
    store.set_retention_policy(kind="*", field="*", retention_ms=2 * DAY)
    assert "still in force" in (store.default_retention_from_option(0) or "")
    assert store.get_retention_policy(kind="*", field="*") == 2 * DAY


# ------------------------------------------------------------------ late rows reach the export
def test_rows_that_arrive_after_the_export_are_added_to_the_day(tmp_path: Path) -> None:
    pq = pytest.importorskip("pyarrow.parquet")
    store = TimeSeriesStore(":memory:")
    day = datetime(2027, 1, 15, tzinfo=timezone.utc)
    start = int(day.timestamp() * 1000)
    store.insert_many([sample(start + 1000, 1.0, 1), sample(start + 2000, 2.0, 2)])
    path = export_module.export_day(store, day.date(), tmp_path)
    assert path is not None and pq.read_table(str(path)).num_rows == 2
    assert export_module.export_day(store, day.date(), tmp_path) is None  # nothing new
    # the raw rows are gone, then a late one and a corrected one arrive
    store.set_retention_policy(kind="temp", field="v", retention_ms=1)
    store.apply_retention(at_ms=start + DAY)
    store.insert_many([sample(start + 3000, 3.0, 3), sample(start + 2000, 9.0, 2)])
    assert export_module.export_day(store, day.date(), tmp_path) == path
    rows = {r["timestamp_ms"] - start: r["value"] for r in pq.read_table(str(path)).to_pylist()}
    assert rows == {1000: 1.0, 2000: 9.0, 3000: 3.0}


# ------------------------------------------------------------------ the disk is said before it is full
def test_metrics_say_how_full_the_disk_is(tmp_path: Path) -> None:
    with TimeSeriesStore(tmp_path / "d.sqlite3") as store:
        with running(store) as (server, port):
            text = ask(port, "GET", "/metrics")[1]
            assert "hydra_umc_datalake_free_disk_bytes " in text and "hydra_umc_datalake_db_bytes " in text
            free = store.free_disk_bytes()
            assert free is not None
            server.min_free_disk_bytes = free // 2  # writing goes on, but there is not four times the floor
            assert 'check="disk"} 0' in ask(port, "GET", "/metrics")[1]
            server.min_free_disk_bytes = free * 2
            assert ask(port, "POST", "/ingest", body(now_ms()))[0] == 507
            assert 'rejected_total{reason="disk"} 1' in ask(port, "GET", "/metrics")[1]


# ------------------------------------------------------------------ nobody waits for a long read or purge
def test_a_long_read_does_not_hold_up_the_ingest(tmp_path: Path) -> None:
    with TimeSeriesStore(tmp_path / "d.sqlite3") as store:
        store.insert(sample(1))
        inside, release = threading.Event(), threading.Event()

        def slow() -> None:
            with store._read_lock:  # what any query holds while it runs
                inside.set()
                release.wait(10)

        reader = threading.Thread(target=slow)
        reader.start()
        assert inside.wait(5)
        try:
            began = time.monotonic()
            writer = threading.Thread(target=store.insert, args=(sample(2),))
            writer.start()
            writer.join(timeout=5)
            assert not writer.is_alive() and time.monotonic() - began < 2
        finally:
            release.set()
            reader.join()
        assert store.sample_count() == 2


def test_a_purge_goes_in_short_transactions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(store_module, "DELETE_BATCH_ROWS", 10)
    with TimeSeriesStore(tmp_path / "d.sqlite3") as store:
        store.insert_many([sample(i) for i in range(35)])
        store.set_retention_policy(kind="temp", field="v", retention_ms=1)
        statements: list[str] = []
        store._conn.set_trace_callback(statements.append)
        assert store.apply_retention(at_ms=DAY) == 35
        assert sum(s.startswith("DELETE FROM samples") for s in statements) == 4


# ------------------------------------------------------------------ backup and restore
def test_a_backup_can_be_put_back(tmp_path: Path) -> None:
    db, copies, plan = tmp_path / "d.sqlite3", tmp_path / "copies", tmp_path / "plan.json"
    plan.write_text('{"tiers": []}', encoding="utf-8")
    with TimeSeriesStore(db) as store:
        store.insert(sample(1))
    assert main_module.main(["backup", "--db", str(db), "--dest", str(copies), "--plan", str(plan)]) == 0
    copy = next(copies.glob("*.sqlite3"))
    assert (copies / "downsample-plan.json").exists()
    with TimeSeriesStore(db) as store:
        store.insert(sample(2))
    assert main_module.main(["restore", "--db", str(db), "--from", str(copy)]) == 0
    with TimeSeriesStore(db) as store:
        assert store.sample_count() == 1
    assert (tmp_path / "d.sqlite3.before-restore").exists()


def test_a_damaged_copy_is_not_restored(tmp_path: Path) -> None:
    db, bad = tmp_path / "d.sqlite3", tmp_path / "bad.sqlite3"
    with TimeSeriesStore(db) as store:
        store.insert(sample(1))
    bad.write_bytes(b"not a database" * 100)
    assert main_module.main(["restore", "--db", str(db), "--from", str(bad)]) == 1
    with TimeSeriesStore(db) as store:
        assert store.sample_count() == 1


def test_the_backup_has_a_unit_and_a_timer() -> None:
    unit = (ROOT / "systemd/hydra-umc-datalake-backup.service").read_text(encoding="utf-8")
    assert "main backup" in unit and "ReadWritePaths=/opt/hydra-umc/datalake/data" in unit
    assert "OnCalendar=" in (ROOT / "systemd/hydra-umc-datalake-backup.timer").read_text(encoding="utf-8")


# ------------------------------------------------------------------ the compose stack starts
def test_the_compose_stack_gives_every_service_what_it_asks_for() -> None:
    import verify_compose

    blocks = verify_compose.service_blocks((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    assert verify_compose.start_conditions(blocks) == []
    dockerfile = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "golang:1.26-alpine" in dockerfile
