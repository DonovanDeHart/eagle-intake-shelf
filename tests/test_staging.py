"""Tests for safe staging copy, manifest, and path-guard rejection."""
import json
import os

import pytest

from eagle_intake_shelf import staging
from eagle_intake_shelf.paths import assert_safe_path, is_safe_path, UnsafePathError


def test_path_guard_rejects_library_paths():
    assert not is_safe_path(r"B:\Eagle\Canon Library.library\images\x.png")
    assert not is_safe_path("B:/Eagle/Canon Library.library/metadata.json")
    with pytest.raises(UnsafePathError):
        assert_safe_path(r"B:\Eagle\Canon Library.library\tags.json")


def test_path_guard_allows_staging_paths():
    assert is_safe_path("B:/AI/Staging/Eagle_Inbox/intake_x/foo.png")
    assert is_safe_path(r"B:\AI\Tools\EagleIntakeShelf\README.md")


def test_expand_candidates_skips_library(tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("hi")
    out = staging.expand_candidates([str(f), r"B:\Eagle\x.library\y.png"])
    assert str(f) in [os.path.abspath(p) for p in out] or os.path.abspath(str(f)) in out
    assert all(".library" not in p.lower() for p in out)


def test_expand_candidates_folder_one_level(tmp_path):
    (tmp_path / "top.txt").write_text("a")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "deep.txt").write_text("b")
    out = staging.expand_candidates([str(tmp_path)], recurse_depth=1)
    names = {os.path.basename(p) for p in out}
    assert "top.txt" in names
    assert "deep.txt" not in names  # depth 1 = direct children only


def test_stage_candidates_copies_and_writes_manifest(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "one.txt").write_text("hello")
    (src / "two.txt").write_text("world")
    inbox = tmp_path / "inbox"
    inbox.mkdir()

    result = staging.stage_candidates(
        [str(src)], inbox_root=str(inbox), instruction="test instruction"
    )

    staging_folder = result["staging_folder"]
    payload_folder = result["payload_folder"]
    assert os.path.isdir(staging_folder)
    # Originals untouched
    assert (src / "one.txt").read_text() == "hello"
    # Copies present in the payload subfolder, NOT the intake root
    assert os.path.isfile(os.path.join(payload_folder, "one.txt"))
    # Metadata files live at the intake root, outside the scanned payload
    assert os.path.dirname(result["manifest_path"]) == staging_folder
    assert os.path.dirname(result["instruction_path"]) == staging_folder
    assert not os.path.isfile(os.path.join(payload_folder, "intake_instruction.txt"))
    # Manifest
    with open(result["manifest_path"], encoding="utf-8") as f:
        manifest = json.load(f)
    assert manifest["file_count"] == 2
    assert manifest["instruction"] == "test instruction"
    # Instruction file
    with open(result["instruction_path"], encoding="utf-8") as f:
        assert f.read() == "test instruction"


def test_stage_candidates_empty_raises(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    with pytest.raises(ValueError):
        staging.stage_candidates([], inbox_root=str(inbox))
