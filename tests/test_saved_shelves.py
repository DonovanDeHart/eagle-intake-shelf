"""Saved-shelves store: save/load/restore/list/archive/delete, migration, no Eagle."""
import os
from pathlib import Path

import pytest

from eagle_intake_shelf import saved_shelves


@pytest.fixture
def store(tmp_path, monkeypatch):
    d = tmp_path / "shelves"
    monkeypatch.setattr(saved_shelves, "_STORE_DIR", Path(d))
    return d


def _make_files(tmp_path, names):
    paths = []
    for n in names:
        p = tmp_path / n
        p.write_bytes(b"x" * 8)
        paths.append(str(p))
    return paths


def test_save_and_load_roundtrip(store, tmp_path):
    src = _make_files(tmp_path, ["a.png", "b.txt"])
    shelf = saved_shelves.SavedShelf.create(
        display_name="My batch", source_paths=src, instruction="notes, approved")
    path = saved_shelves.save(shelf)
    assert os.path.exists(path)

    loaded = saved_shelves.load(shelf.shelf_id)
    assert loaded is not None
    assert loaded.display_name == "My batch"
    assert loaded.instruction == "notes, approved"
    assert loaded.item_count == 2
    assert loaded.file_summary.get("image") == 1
    assert loaded.file_summary.get("document") == 1
    assert loaded.status == "draft"


def test_restore_paths_only_existing(store, tmp_path):
    src = _make_files(tmp_path, ["a.png"])
    src.append(str(tmp_path / "missing.png"))  # does not exist
    shelf = saved_shelves.SavedShelf.create(display_name="x", source_paths=src)
    saved_shelves.save(shelf)
    restored = saved_shelves.load(shelf.shelf_id).restore_paths()
    assert len(restored) == 1
    assert restored[0].endswith("a.png")


def test_list_index_orders_and_hides_archived(store, tmp_path):
    import json
    s1 = saved_shelves.SavedShelf.create("first", source_paths=_make_files(tmp_path, ["a.txt"]))
    saved_shelves.save(s1)
    s2 = saved_shelves.SavedShelf.create("second", source_paths=_make_files(tmp_path, ["b.txt"]))
    saved_shelves.save(s2)

    # Pin deterministic timestamps directly on disk (save() refreshes updated_at).
    for sid, ts in ((s1.shelf_id, "2020-01-01T00:00:00Z"),
                    (s2.shelf_id, "2099-01-01T00:00:00Z")):
        fp = store / f"{sid}.json"
        data = json.loads(fp.read_text(encoding="utf-8"))
        data["updated_at"] = ts
        fp.write_text(json.dumps(data), encoding="utf-8")

    rows = saved_shelves.list_index()
    assert rows[0]["display_name"] == "second"  # newest first

    saved_shelves.archive(s1.shelf_id)
    visible = [r["display_name"] for r in saved_shelves.list_index()]
    assert "first" not in visible
    assert "first" in [r["display_name"] for r in saved_shelves.list_index(include_archived=True)]


def test_delete(store, tmp_path):
    s = saved_shelves.SavedShelf.create("x", source_paths=_make_files(tmp_path, ["a.txt"]))
    saved_shelves.save(s)
    assert saved_shelves.delete(s.shelf_id) is True
    assert saved_shelves.load(s.shelf_id) is None


def test_schema_migration_defaults():
    # Minimal/legacy record missing most fields still loads with safe defaults.
    shelf = saved_shelves.SavedShelf.from_dict({"display_name": "legacy"})
    assert shelf.shelf_id.startswith("shelf_")
    assert shelf.status == "draft"
    assert shelf.source_paths == []
    assert shelf.created_at and shelf.updated_at
    # Unknown status is normalized to draft.
    bad = saved_shelves.SavedShelf.from_dict({"status": "weird"})
    assert bad.status == "draft"


def test_live_smoke_complete_status_round_trips():
    shelf = saved_shelves.SavedShelf.from_dict({
        "display_name": "smoke",
        "status": "live-smoke-complete",
    })

    assert shelf.status == "live-smoke-complete"


def test_saved_shelf_ignores_live_approval_fields():
    shelf = saved_shelves.SavedShelf.from_dict({
        "display_name": "legacy",
        "proposal_path": "B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
        "approval": {"typed_phrase": "ENABLE LIVE IMPORT FOR proposal_a"},
        "gate_proof": {"valid": True},
    })

    data = shelf.to_dict()
    assert "approval" not in data
    assert "gate_proof" not in data
    assert shelf.proposal_path == "B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json"


def test_no_eagle_runner_loaded_during_shelf_ops(store, tmp_path):
    """Saved-shelf operations must never touch the Eagle runner/API."""
    from eagle_intake_shelf import runner_bridge
    runner_bridge._runner.clear()
    s = saved_shelves.SavedShelf.create("x", source_paths=_make_files(tmp_path, ["a.png"]))
    saved_shelves.save(s)
    saved_shelves.load(s.shelf_id)
    saved_shelves.list_index()
    saved_shelves.delete(s.shelf_id)
    assert runner_bridge._runner == {}  # runner never imported/loaded
