"""MainWindow-level saved-shelf lifecycle: save, restore, close-with-items."""
from pathlib import Path

import pytest


def _qt_app():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def store(tmp_path, monkeypatch):
    from eagle_intake_shelf import saved_shelves
    monkeypatch.setattr(saved_shelves, "_STORE_DIR", Path(tmp_path / "shelves"))
    return tmp_path


def _window(store, tmp_path):
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.config import ShelfConfig
    from eagle_intake_shelf.main_window import MainWindow
    cfg = ShelfConfig()
    return MainWindow(cfg)


def test_save_and_reopen_round_trip(store, tmp_path):
    w = _window(store, tmp_path)
    paths = []
    for n in ("a.png", "b.txt"):
        p = tmp_path / n
        p.write_bytes(b"x")
        paths.append(str(p))
    w._on_paths_dropped(paths)
    w._instruction.setPlainText("selfies, approved")
    w._shelf_name = "June batch"

    shelf = w.save_current_shelf(announce=False)
    assert shelf is not None
    sid = shelf.shelf_id

    # New window reopens it.
    w2 = _window(store, tmp_path)
    w2.reopen_shelf(sid)
    assert w2._shelf_name == "June batch"
    assert len(w2._candidate_paths) == 2
    assert w2._instruction.instruction() == "selfies, approved"
    assert w2._status_badge.text() in ("draft", "proposed", "validated")


def test_close_with_items_autosaves_when_configured(store, tmp_path):
    from eagle_intake_shelf import saved_shelves
    w = _window(store, tmp_path)
    w.config.save_when_closed = True
    p = tmp_path / "c.txt"
    p.write_bytes(b"x")
    w._on_paths_dropped([str(p)])
    assert len(w._candidate_paths) == 1

    w._close_shelf()  # save_when_closed=True -> auto-save, no dialog
    rows = saved_shelves.list_index(include_archived=True)
    assert len(rows) == 1
    # After closing, the working set is reset for a fresh next shelf.
    assert w._candidate_paths == []


def test_status_advances_to_validated_label(store, tmp_path):
    w = _window(store, tmp_path)
    w._set_shelf_status("validated")
    assert w._status_badge.text() == "validated"
