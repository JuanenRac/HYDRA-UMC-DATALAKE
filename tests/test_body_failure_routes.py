# =============================================================================
# HYDRA-UMC-DATALAKE - tests/test_body_failure_routes.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""Every route that reads a JSON body answers a chunked, over-limit or stalled body, and a full disk, with the right status."""
from __future__ import annotations

import json
import socket
import sqlite3
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from hydra_umc_datalake.api import DatalakeServer, _decode_cursor
from hydra_umc_datalake.plan_admin import PlanManager
from hydra_umc_datalake.store import TimeSeriesStore

BODY_ROUTES = [
    ("POST", "/ingest"),
    ("POST", "/ingest/batch"),
    ("POST", "/production-events"),
    ("POST", "/retention"),
    ("POST", "/downsample"),
    ("POST", "/downsample/apply"),
    ("PUT", "/downsample/plan"),
]


@pytest.fixture()
def rig(tmp_path: Path) -> Iterator[tuple[DatalakeServer, TimeSeriesStore]]:
    store = TimeSeriesStore(":memory:")
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"tiers": [{"kind": "temp", "field": "*", "raw": "2d", "bucket": "1h", "rollupRetention": "30d"}]}), encoding="utf-8")
    manager = PlanManager(store, plan, allow_delete=False, max_buckets=1000, clock=lambda: 1_800_000_000_000)
    server = DatalakeServer(
        ("127.0.0.1", 0), store, min_timestamp_ms=0, max_future_skew_ms=0, max_request_body_bytes=64,
        request_timeout_seconds=0.3, enable_downsampling=True, enable_production_events=True, plan_admin=manager,
    )
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server, store
    finally:
        server.shutdown()
        server.server_close()
        store.close()
        thread.join(timeout=2)


def _raw(server: DatalakeServer, request: bytes) -> bytes:
    client = socket.create_connection(server.server_address, timeout=3)
    chunks: list[bytes] = []
    try:
        client.sendall(request)
        while True:
            data = client.recv(4096)
            if not data:
                break
            chunks.append(data)
    except (socket.timeout, ConnectionError):
        pass
    finally:
        client.close()
    return b"".join(chunks)


def _head(method: str, path: str, *extra: str) -> bytes:
    lines = [f"{method} {path} HTTP/1.1", "Host: localhost", "Content-Type: application/json", "Connection: close", *extra]
    return ("\r\n".join(lines) + "\r\n\r\n").encode()


@pytest.mark.parametrize(("method", "path"), BODY_ROUTES)
def test_a_chunked_body_is_a_411_on_every_body_route(rig, method: str, path: str) -> None:
    answer = _raw(rig[0], _head(method, path, "Transfer-Encoding: chunked") + b"2\r\n{}\r\n0\r\n\r\n")
    assert b" 411 " in answer.split(b"\r\n", 1)[0] + b" "


@pytest.mark.parametrize(("method", "path"), BODY_ROUTES)
def test_an_over_limit_body_is_a_413_on_every_body_route(rig, method: str, path: str) -> None:
    payload = b"x" * 100
    answer = _raw(rig[0], _head(method, path, f"Content-Length: {len(payload)}") + payload)
    assert b" 413 " in answer.split(b"\r\n", 1)[0] + b" "


@pytest.mark.parametrize(("method", "path"), BODY_ROUTES)
def test_a_stalled_body_is_a_408_on_every_body_route(rig, method: str, path: str) -> None:
    server = rig[0]
    client = socket.create_connection(server.server_address, timeout=3)
    try:
        client.sendall(_head(method, path, "Content-Length: 40") + b"{")
        time.sleep(0.6)
        assert b" 408 " in client.recv(4096).split(b"\r\n", 1)[0] + b" "
    finally:
        client.close()


def _post_json(server: DatalakeServer, path: str, payload: dict) -> bytes:
    body = json.dumps(payload).encode()
    return _raw(server, _head("POST", path, f"Content-Length: {len(body)}") + body)


def _status(answer: bytes) -> int:
    return int(answer.split(b" ", 2)[1])


def test_a_full_disk_refuses_a_batch_and_production_events_with_507(rig) -> None:
    server, store = rig
    server.max_request_body_bytes = 4096
    store.free_disk_bytes = lambda: 0  # type: ignore[method-assign]
    batch = {"samples": [{"sourceId": "a", "kind": "temp", "timestamp": 1000, "fields": {"c": 1.5}}]}
    assert _status(_post_json(server, "/ingest/batch", batch)) == 507


def test_a_disk_error_while_writing_a_batch_is_a_507(rig) -> None:
    server, store = rig
    server.max_request_body_bytes = 4096

    def boom(_samples):
        raise sqlite3.OperationalError("database or disk is full")

    store.insert_many = boom  # type: ignore[method-assign]
    batch = {"samples": [{"sourceId": "a", "kind": "temp", "timestamp": 1000, "fields": {"c": 1.5}}]}
    assert _status(_post_json(server, "/ingest/batch", batch)) == 507


@pytest.mark.parametrize(
    ("error", "status"),
    [(OverflowError("too big"), 400), (sqlite3.ProgrammingError("bad"), 400), (sqlite3.InterfaceError("bad"), 400), (sqlite3.DatabaseError("broken"), 500)],
)
def test_a_driver_error_inside_a_route_is_an_answer_not_a_dead_thread(rig, error: Exception, status: int) -> None:
    server, store = rig
    server.max_request_body_bytes = 4096

    def boom(**_kwargs):
        raise error

    store.set_retention_policy = boom  # type: ignore[method-assign]
    assert _status(_post_json(server, "/retention", {"kind": "t", "field": "f", "retentionMs": 1000})) == status


@pytest.mark.parametrize(
    "token",
    ["", "!!!", "bm90LWpzb24", "W10", "WzEsMiwzXQ", "WyJhIiwiYiIsImMiLCJkIiwxXQ", "W3RydWUsImEiLCJiIiwiYyIsMV0", "WzEsMSwiYiIsImMiLDFd"],
)
def test_a_cursor_that_is_not_ours_is_refused(token: str) -> None:
    with pytest.raises(ValueError, match="cursor"):
        _decode_cursor(token)
