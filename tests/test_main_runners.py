# =============================================================================
# HYDRA-UMC-DATALAKE - tests/test_main_runners.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The start with a tier plan: the periodic rounds it schedules, what it tells the operator, and a switch set to a value that is not one."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from hydra_umc_datalake import main as m


class _Runner:
    """Stands in for the thread that repeats a job: records what was asked and never starts a thread."""

    created: list[_Runner] = []

    def __init__(self, name: str, interval: float, job: Any, **kwargs: Any) -> None:
        self.name, self.interval, self.job, self.kwargs = name, interval, job, kwargs
        self.started = self.stopped = False
        _Runner.created.append(self)

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True


@pytest.fixture(autouse=True)
def _rig(monkeypatch: pytest.MonkeyPatch) -> None:
    class Stop:
        def __init__(self, address, store, **options) -> None:
            self.options = options

        def serve_forever(self) -> None:
            for runner in _Runner.created:  # one round of each job, while the store is still open
                runner.job()
            raise KeyboardInterrupt

        def server_close(self) -> None:
            pass

    monkeypatch.setattr(m, "DatalakeServer", Stop)
    monkeypatch.setattr(m, "PeriodicRunner", _Runner)
    _Runner.created = []
    for name in ("HYDRA_UMC_DATALAKE_TOKEN", m.FINE_ROLLUPS_ENV, m.MAX_FINE_PER_COARSE_ENV, m.ADMIN_ENV, m.ALLOW_DELETE_ENV):
        monkeypatch.delenv(name, raising=False)


def _plan(tmp_path: Path, raw: str = "2d", delete: bool | None = None) -> Path:
    document: dict[str, Any] = {"tiers": [{"kind": "temp", "field": "*", "raw": raw, "bucket": "1h", "rollupRetention": "30d"}]}
    if delete is not None:
        document["delete"] = delete
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_a_switch_set_to_something_that_is_not_a_switch_stops_the_start(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys) -> None:
    monkeypatch.setenv(m.ADMIN_ENV, "perhaps")
    code = m.main(["--db", ":memory:", "--enable-downsampling", "--downsample-plan", str(_plan(tmp_path))])
    assert code == 2
    assert capsys.readouterr().err.startswith("[datalake]")


def test_a_plan_with_the_admin_switch_reports_the_routes_and_runs_the_live_plan(tmp_path: Path, capsys) -> None:
    code = m.main([
        "--db", ":memory:", "--enable-downsampling", "--downsample-plan", str(_plan(tmp_path, delete=True)), "--downsample-admin",
        "--downsample-auto-interval-seconds", "60",
    ])
    assert code == 0
    out = capsys.readouterr().out
    assert "tier plan loaded: 1 tier(s)" in out
    assert "GET and PUT /downsample/plan are on" in out
    assert "the plan asks to delete but --downsample-allow-delete is not given" in out
    assert "downsample runs every 60 s (dry run)" in out
    (runner,) = _Runner.created
    assert runner.started and runner.stopped


def test_a_plan_with_a_short_raw_tier_warns_when_the_daily_export_is_on(tmp_path: Path, capsys, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(m, "parquet_available", lambda: True)
    exported: list[Any] = []
    monkeypatch.setattr(m, "export_closed_days", lambda store, dest, **kw: exported.append((dest, kw)) or [])
    code = m.main([
        "--db", ":memory:", "--enable-downsampling", "--downsample-plan", str(_plan(tmp_path, raw="1d")),
        "--enable-parquet-export", "--parquet-export-dir", str(tmp_path / "out"),
    ])
    assert code == 0
    assert "warning: a tier keeps raw points for less than two days" in capsys.readouterr().out
    (runner,) = _Runner.created
    assert runner.name == "parquet-export" and runner.kwargs == {"immediate": True}
    assert exported and exported[0][0] == str(tmp_path / "out")


def test_the_automatic_round_without_a_plan_uses_the_store_directly(capsys) -> None:
    code = m.main(["--db", ":memory:", "--enable-downsampling", "--downsample-auto-interval-seconds", "60"])
    assert code == 0
    (runner,) = _Runner.created
    assert "downsample runs every 60 s (dry run)" in capsys.readouterr().out


def test_fine_rollups_are_announced_with_their_limit(capsys) -> None:
    assert m.main(["--db", ":memory:", "--enable-downsampling", "--enable-fine-rollups", "--max-fine-per-coarse", "7"]) == 0
    assert "fine rollups are on (at most 7 per coarse bucket)" in capsys.readouterr().out
