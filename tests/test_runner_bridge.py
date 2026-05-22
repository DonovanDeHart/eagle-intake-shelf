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
