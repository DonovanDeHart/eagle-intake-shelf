"""Shelf models + expanded item view behavior."""
import pytest

from eagle_intake_shelf import shelf_models


def test_classify_kinds():
    assert shelf_models.classify(".png") == "image"
    assert shelf_models.classify(".PDF") == "document"
    assert shelf_models.classify(".mp3") == "audio"
    assert shelf_models.classify(".mp4") == "video"
    assert shelf_models.classify(".rewasd") == "other"


def test_human_size():
    assert shelf_models.human_size(0) == "0 B"
    assert shelf_models.human_size(2048) == "2.0 KB"
    assert "MB" in shelf_models.human_size(5 * 1024 * 1024)


def test_build_items(tmp_path):
    f = tmp_path / "a.png"
    f.write_bytes(b"x" * 10)
    items = shelf_models.build_items([str(f)])
    assert len(items) == 1
    assert items[0].is_image
    assert items[0].size_bytes == 10
    assert items[0].name == "a.png"


def _qt_app():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_item_view_modes_and_remove(tmp_path):
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.item_view import ItemView

    paths = []
    for n in ("a.png", "b.txt", "c.mp3"):
        p = tmp_path / n
        p.write_bytes(b"x")
        paths.append(str(p))
    items = shelf_models.build_items(paths)

    view = ItemView(view_mode="grid")
    view.set_items(items)
    assert view._list.count() == 3

    view.set_view_mode("list")
    assert view._view_mode == "list"
    assert view._list.count() == 3

    # Select the first row and remove it; itemsChanged should fire with remaining paths.
    captured = {}
    view.itemsChanged.connect(lambda remaining: captured.update(r=remaining))
    view._list.item(0).setSelected(True)
    view._remove_selected()
    assert view._list.count() == 2
    assert len(captured["r"]) == 2
