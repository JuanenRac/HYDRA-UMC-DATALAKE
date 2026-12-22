# =============================================================================
# HYDRA-UMC-DATALAKE - tests/test_plan_admin_edges.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
# =============================================================================
"""The live plan at its failure edges: a damaged or oversized file, a disk that refuses the write, a backup or an audit line that cannot be kept."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

import pytest

from hydra_umc_datalake import plan_admin as pa
from hydra_umc_datalake.plan import PlanError
from hydra_umc_datalake.plan_admin import PlanAdminError, PlanManager
from hydra_umc_datalake.store import Sample, TimeSeriesStore

NOW = 1_800_000_000_000


def _tier(**over: Any) -> dict[str, Any]:
    return {"kind": "temp", "field": "*", "raw": "2d", "bucket": "1h", "rollupRetention": "30d", **over}


def _write(path: Path, document: Any) -> Path:
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


@pytest.fixture()
def store() -> Any:
    s = TimeSeriesStore(":memory:")
    s.insert(Sample(source_id="s", kind="temp", timestamp=NOW - 86_400_000, fields={"a": 1.0}))
    yield s
    s.close()


def _manager(store: TimeSeriesStore, tmp_path: Path, document: Any = None, **options: Any) -> PlanManager:
    path = _write(tmp_path / "plan.json", document or {"tiers": [_tier()]})
    return PlanManager(store, path, max_buckets=1000, clock=lambda: NOW, **options)


# -------------------------------------------------------------------- the file
def test_a_plan_file_that_is_missing_is_not_read(store: TimeSeriesStore, tmp_path: Path) -> None:
    with pytest.raises(PlanError, match="cannot read the plan file"):
        PlanManager(store, tmp_path / "none.json", max_buckets=10)


def test_a_plan_file_that_is_larger_than_the_limit_is_not_read(store: TimeSeriesStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = _write(tmp_path / "plan.json", {"tiers": [_tier()]})
    monkeypatch.setattr(pa, "MAX_PLAN_BYTES", 10)
    with pytest.raises(PlanError, match="larger than 10 bytes"):
        PlanManager(store, path, max_buckets=10)


@pytest.mark.parametrize("raw", [b"{not json", b"\xff\xfe\x00bad"])
def test_a_plan_file_that_is_not_text_json_is_refused(store: TimeSeriesStore, tmp_path: Path, raw: bytes) -> None:
    path = tmp_path / "plan.json"
    path.write_bytes(raw)
    with pytest.raises(PlanError, match="not valid JSON"):
        PlanManager(store, path, max_buckets=10)


def test_the_plan_that_asks_to_delete_says_so_and_a_damaged_audit_line_is_skipped(store: TimeSeriesStore, tmp_path: Path) -> None:
    manager = _manager(store, tmp_path, {"tiers": [_tier()], "delete": True})
    assert manager.delete_requested is True
    assert manager.deleting() is False  # the operator did not allow it
    manager.audit_path.write_text('{"event": "a"}\nnot json\n{"event": "b"}\n', encoding="utf-8")
    assert manager.audit_tail() == [{"event": "a"}, {"event": "b"}]


# -------------------------------------------------------------------- writing
def _put(manager: PlanManager, **tier_over: Any) -> dict[str, object]:
    return manager.put({"plan": {"tiers": [_tier(raw="3d", **tier_over)]}}, client="t")


def test_a_plan_larger_than_the_limit_is_a_413_and_the_file_is_untouched(store: TimeSeriesStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager = _manager(store, tmp_path)
    before = manager.path.read_text(encoding="utf-8")
    monkeypatch.setattr(pa, "MAX_PLAN_BYTES", 20)
    with pytest.raises(PlanAdminError) as caught:
        _put(manager)
    assert caught.value.status == 413
    assert manager.path.read_text(encoding="utf-8") == before


def test_a_write_that_the_disk_refuses_is_a_500_and_leaves_no_temporary_file(store: TimeSeriesStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager = _manager(store, tmp_path)

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(os, "replace", refuse)
    with pytest.raises(PlanAdminError) as caught:
        _put(manager)
    assert caught.value.status == 500
    assert not manager.path.with_name("plan.json.tmp").exists()
    assert manager.snapshot()[0].raw_ms == 2 * 86_400_000  # memory and file still hold the old plan


def test_a_backup_that_cannot_be_made_does_not_stop_the_save(store: TimeSeriesStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager = _manager(store, tmp_path)

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise OSError("read-only")

    monkeypatch.setattr(shutil, "copy2", refuse)
    assert _put(manager)["saved"] is True
    assert not manager.path.with_name("plan.json.bak").exists()
    assert json.loads(manager.path.read_text(encoding="utf-8"))["tiers"][0]["raw"] == "3d"


def test_policies_that_cannot_be_written_do_not_undo_a_saved_plan(store: TimeSeriesStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    manager = _manager(store, tmp_path)

    def boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("policy table locked")

    monkeypatch.setattr(pa, "apply_plan", boom)
    assert _put(manager)["saved"] is True
    assert manager.snapshot()[0].raw_ms == 3 * 86_400_000


def test_an_audit_file_that_is_too_big_is_rotated_and_one_that_cannot_be_written_is_survived(
    store: TimeSeriesStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manager = _manager(store, tmp_path)
    monkeypatch.setattr(pa, "AUDIT_MAX_BYTES", 1)
    _put(manager)
    manager.put({"plan": {"tiers": [_tier(raw="4d")]}})
    assert manager.audit_path.with_name(manager.audit_path.name + ".1").exists()
    # the audit path is a folder: the entry cannot be written, the save still goes through
    monkeypatch.setattr(pa, "AUDIT_MAX_BYTES", 10**9)
    manager.audit_path.unlink()
    manager.audit_path.mkdir()
    assert manager.put({"plan": {"tiers": [_tier(raw="5d")]}})["saved"] is True


def test_a_fine_bucket_is_warned_about_while_the_fine_rollups_are_off(store: TimeSeriesStore, tmp_path: Path) -> None:
    manager = _manager(store, tmp_path)
    result = manager.put({"plan": {"tiers": [_tier(fineBucket="10m", fineRetention="7d")]}, "preview": True})
    assert any("fineBucket is stored but ignored" in w for w in result["warnings"])  # type: ignore[union-attr]


def test_the_fine_rollups_that_would_expire_are_counted_in_a_preview(store: TimeSeriesStore, tmp_path: Path) -> None:
    manager = _manager(store, tmp_path, fine_rollups=True)
    result = manager.put({"plan": {"tiers": [_tier(fineBucket="10m", fineRetention="7d")]}, "preview": True})
    assert result["saved"] is False and "effects" in result
