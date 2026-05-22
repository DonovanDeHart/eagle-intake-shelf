"""Tests for the runner bridge gating and proposal-summary shaping."""
import pytest

from eagle_intake_shelf import runner_bridge


def test_apply_live_is_gated():
    """Live writes must be refused in v1, before any runner is touched."""
    with pytest.raises(runner_bridge.RunnerUnavailableError):
        runner_bridge.apply(
            proposal_json_path="nonexistent.json",
            expected_count=346,
            runner_dir="does/not/matter",
            live=True,
        )


def test_apply_default_is_dry_run_signature():
    """apply() defaults to live=False (dry-run) — verified via signature default."""
    import inspect
    sig = inspect.signature(runner_bridge.apply)
    assert sig.parameters["live"].default is False


def test_augment_proposal_md_adds_batch_count(tmp_path):
    md = tmp_path / "p.md"
    md.write_text("# Proposal\n\nbody\n", encoding="utf-8")
    proposal = {"scan_summary": {"approved": 10, "deferred": 0, "unsupported": 0,
                                 "total_files": 10}}
    runner_bridge._augment_proposal_md(str(md), proposal)
    text = md.read_text(encoding="utf-8")
    assert "## Batch Item Count" in text
    assert "**Approved to import**: 10" in text
    assert "incomplete" not in text.lower()
    # Idempotent: running again does not duplicate the section.
    runner_bridge._augment_proposal_md(str(md), proposal)
    assert text.count("## Batch Item Count") == md.read_text(encoding="utf-8").count("## Batch Item Count")


def _qt_app():
    """Return a QApplication singleton for widget tests (offscreen)."""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_review_button_label_is_dry_run_when_live_disabled():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.review_view import ReviewView

    base = {
        "status": "PROPOSED",
        "scan_summary": {"approved": 3, "deferred": 1, "unsupported": 1},
        "approved_candidates": [{"filename": "a.png", "proposed_tags": ["type:image"],
                                 "proposed_folder": "Creative/Creative References"}],
        "deferred_candidates": [{"filename": "pendulumhalfchartgreen.jpg"}],
        "unsupported_files": [{"filename": "MR_Reference_Config.rewasd"}],
    }
    rv = ReviewView(live_writes_enabled=False)

    # Every review path funnels through load(); exercise the reported scenarios.
    for proposal in (
        base,  # mixed: approved + duplicate + unsupported (folder-drop case)
        {**base, "deferred_candidates": [], "unsupported_files": []},  # file-drop, clean
        {**base, "scan_summary": {"approved": 0, "deferred": 1, "unsupported": 1}},
    ):
        rv.load(proposal, md_path=None)
        # Qt collapses "&&" to "&" for display.
        assert rv._approve.text().replace("&&", "&") == "Validate Dry Run"
        # Parent window isn't shown in tests, so check the explicit hidden flag.
        assert rv._safety.isHidden() is False
        assert rv._safety.text() == "Dry-run mode: no Eagle writes will occur."


def test_review_button_label_when_live_enabled():
    pytest.importorskip("PySide6")
    _qt_app()
    from eagle_intake_shelf.review_view import ReviewView
    rv = ReviewView(live_writes_enabled=True)
    rv.load({"scan_summary": {"approved": 1}, "approved_candidates": [{"filename": "x"}]},
            md_path=None)
    assert "Approve" in rv._approve.text()
    assert rv._safety.isHidden() is True


def test_summarize_reduces_proposal():
    # review_view imports PySide6; skip cleanly if the GUI lib is unavailable.
    pytest.importorskip("PySide6")
    from eagle_intake_shelf.review_view import summarize

    proposal = {
        "status": "PROPOSED",
        "scan_summary": {"approved": 2, "deferred": 1, "unsupported": 1},
        "approved_candidates": [
            {"filename": "a.png", "proposed_tags": ["type:image", "status:needs-review"],
             "proposed_folder": "Creative/Creative References"},
            {"filename": "b.jpg", "proposed_tags": ["type:image"],
             "proposed_folder": "Creative/Creative References"},
        ],
        "deferred_candidates": [{"filename": "dup.png"}],
        "unsupported_files": [{"filename": "weird.xyz"}],
    }
    s = summarize(proposal)
    assert s["approved"] == 2
    assert s["deferred"] == 1
    assert s["unsupported"] == 1
    assert s["folders"] == ["Creative/Creative References"]
    assert "type:image" in s["tags"]
    assert s["approved_files"] == ["a.png", "b.jpg"]
