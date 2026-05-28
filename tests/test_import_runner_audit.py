"""Import Runner audit unit tests with no Eagle calls."""
from __future__ import annotations

import sys
from pathlib import Path


def test_apply_runner_audit_merges_gate_metadata(monkeypatch, tmp_path):
    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    result = apply_runner.ApplyResult()
    proposal = {
        "proposal_id": "proposal_a",
        "approved_candidates": [{"filename": "smoke.png"}],
    }

    audit = apply_runner._generate_audit_log(
        proposal=proposal,
        result=result,
        count_before=346,
        mode="APPLY",
        timestamp="2026-05-22T00:00:00Z",
        audit_metadata={
            "gate_results": {"valid": True},
            "proposal_json_path": "B:/AI/Staging/Eagle_Metadata_Workbench/proposal_a.json",
            "expected_item_count_after": 347,
        },
    )

    assert audit["gate_results"] == {"valid": True}
    assert audit["proposal_json_path"].endswith("proposal_a.json")
    assert audit["expected_item_count_after"] == 347


def test_preflight_failure_result_includes_failed_check_detail(monkeypatch, tmp_path):
    import json

    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    source = tmp_path / "pilot.pdf"
    source.write_bytes(b"%PDF-1.4 smoke")
    proposal_path = tmp_path / "proposal_a.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": "proposal_a",
        "status": "PROPOSED",
        "approved_candidates": [{
            "filename": "pilot.pdf",
            "path": str(source),
            "proposed_tags": ["status:needs-review", "format:pdf"],
        }],
    }), encoding="utf-8")

    class FakeClient:
        def get_item_count(self):
            return 349

    monkeypatch.setattr(apply_runner, "EagleClient", lambda: FakeClient())

    result = apply_runner.apply_proposal(
        proposal_path=str(proposal_path),
        expected_count=346,
        apply=False,
    )

    assert result.aborted is True
    assert "item_count" in result.abort_reason
    assert "expected=346" in result.abort_reason
    assert "actual=349" in result.abort_reason
    assert result.errors == [{
        "step": "preflight:item_count",
        "operation": "preflight",
        "check": "item_count",
        "expected": 346,
        "actual": 349,
        "detail": "Count mismatch: expected 346, got 349",
    }]


def test_dry_run_audit_records_exact_preflight_and_processed_summary(monkeypatch, tmp_path):
    import json

    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    files = []
    for name in ("remaining_a.pdf", "remaining_b.pdf"):
        source = tmp_path / name
        source.write_bytes(b"%PDF-1.4 continuation")
        files.append(source)
    proposal_path = tmp_path / "intake_20260526T030201Z.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": "intake_20260526T030201Z",
        "status": "PROPOSED",
        "approved_candidates": [
            {
                "filename": files[0].name,
                "path": str(files[0]),
                "proposed_tags": ["status:needs-review", "format:pdf"],
            },
            {
                "filename": files[1].name,
                "path": str(files[1]),
                "proposed_tags": ["status:needs-review", "format:pdf"],
            },
        ],
    }), encoding="utf-8")

    class FakeClient:
        def get_item_count(self):
            return 350

    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    monkeypatch.setattr(apply_runner, "EagleClient", lambda: FakeClient())

    result = apply_runner.apply_proposal(
        proposal_path=str(proposal_path),
        expected_count=350,
        apply=False,
    )

    assert result.aborted is False
    audits = list(tmp_path.glob("intake_20260526T030201Z_audit_*.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    assert audit["mode"] == "DRY-RUN"
    assert audit["proposal_id"] == "intake_20260526T030201Z"
    assert audit["approved_count"] == 2
    assert audit["item_count_expected"] == 350
    assert audit["item_count_actual"] == 350
    assert audit["processed_count"] == 2
    assert audit["processed_total"] == 2
    assert audit["processed_summary"] == "2/2 items processed"
    assert audit["aborted"] is False
    assert any(
        check["name"] == "item_count"
        and check["expected"] == 350
        and check["actual"] == 350
        and check["status"] == "PASS"
        for check in audit["preflight_checks"]
    )


def test_live_apply_writes_apply_audit_when_tag_apply_raises_non_eagle_error(monkeypatch, tmp_path):
    import json

    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    source = tmp_path / "smoke.png"
    source.write_bytes(b"smoke")
    proposal_path = tmp_path / "proposal_a.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": "proposal_a",
        "status": "PROPOSED",
        "approved_candidates": [{
            "filename": "smoke.png",
            "path": str(source),
            "proposed_tags": ["status:needs-review"],
            "proposed_folder": "Creative/Creative References",
        }],
    }), encoding="utf-8")

    class FakeClient:
        cleanup_attempted = False
        folder_by_name_attempted = False

        def get_item_count(self):
            return 346

        def item_add(self, **kwargs):
            return {"data": {"id": "ITEM1"}}

        def get_item(self, item_id):
            return {"id": item_id}

        def item_add_tags(self, item_id, tags):
            raise RuntimeError("mcp parse failed")

        def item_add_to_folders(self, item_id, folder_ids):
            self.folder_by_name_attempted = True
            raise AssertionError("folder-by-name must not be attempted")

        def item_move_to_trash(self, item_id):
            self.cleanup_attempted = True
            raise AssertionError("cleanup must not be attempted")

    fake_client = FakeClient()
    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    monkeypatch.setattr(apply_runner, "EagleClient", lambda: fake_client)
    monkeypatch.setattr(apply_runner, "ITEM_READINESS_SLEEP_SECONDS", 0)

    result = apply_runner.apply_proposal(
        proposal_path=str(proposal_path),
        expected_count=346,
        apply=True,
        audit_metadata={
            "gate_results": {"valid": True},
            "proposal_json_path": str(proposal_path),
            "expected_item_count_after": 347,
        },
    )

    assert result.aborted is True
    assert result.imported == [{"filename": "smoke.png", "item_id": "ITEM1", "status": "success"}]
    assert result.errors[0]["operation"] == "tag_apply"
    assert result.errors[0]["exception_class"] == "RuntimeError"
    assert fake_client.cleanup_attempted is False
    assert fake_client.folder_by_name_attempted is False

    audits = list(tmp_path.glob("proposal_a_apply_audit_*.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    assert audit["mode"] == "APPLY"
    assert audit["proposal_json_path"].endswith("proposal_a.json")
    assert audit["gate_results"] == {"valid": True}
    assert audit["imported_items"][0]["item_id"] == "ITEM1"
    assert audit["errors"][0]["operation"] == "tag_apply"
    assert audit["errors"][0]["exception_class"] == "RuntimeError"
    assert audit["cleanup_attempted"] is False
    assert audit["rollback_limitation"]


def test_live_apply_transient_tag_failure_does_not_duplicate_item_add(monkeypatch, tmp_path):
    import json

    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    source = tmp_path / "smoke.png"
    source.write_bytes(b"smoke")
    proposal_path = tmp_path / "proposal_a.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": "proposal_a",
        "status": "PROPOSED",
        "approved_candidates": [{
            "filename": "smoke.png",
            "path": str(source),
            "proposed_tags": ["status:needs-review"],
        }],
    }), encoding="utf-8")

    class FakeClient:
        def __init__(self):
            self.item_add_calls = 0
            self.tag_calls = 0

        def get_item_count(self):
            return 346

        def item_add(self, **kwargs):
            self.item_add_calls += 1
            return {"data": {"id": "ITEM1"}}

        def get_item(self, item_id):
            return {"id": item_id}

        def item_add_tags(self, item_id, tags):
            self.tag_calls += 1
            raise apply_runner.EagleAPIError("transient MCP item not found")

    fake_client = FakeClient()
    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    monkeypatch.setattr(apply_runner, "EagleClient", lambda: fake_client)
    monkeypatch.setattr(apply_runner, "ITEM_READINESS_SLEEP_SECONDS", 0)

    result = apply_runner.apply_proposal(
        proposal_path=str(proposal_path),
        expected_count=346,
        apply=True,
    )

    assert result.aborted is True
    assert fake_client.item_add_calls == 1
    assert fake_client.tag_calls == 1
    assert result.imported[0]["item_id"] == "ITEM1"
    assert result.errors[0]["operation"] == "tag_apply"


def test_live_apply_tag_timeout_recovers_when_read_only_item_get_has_tags(monkeypatch, tmp_path):
    import json

    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    source_a = tmp_path / "a.pdf"
    source_b = tmp_path / "b.pdf"
    source_a.write_bytes(b"%PDF-1.4 a")
    source_b.write_bytes(b"%PDF-1.4 b")
    required_tags = ["status:needs-review", "project:none", "format:pdf", "type:pdf", "source:manual"]
    proposal_path = tmp_path / "proposal_a.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": "proposal_a",
        "status": "PROPOSED",
        "approved_candidates": [
            {"filename": "a.pdf", "path": str(source_a), "proposed_tags": required_tags},
            {"filename": "b.pdf", "path": str(source_b), "proposed_tags": required_tags},
        ],
    }), encoding="utf-8")

    class FakeClient:
        def __init__(self):
            self.item_add_calls = 0
            self.tag_calls = 0
            self.count_reads = 0
            self.items = {}

        def get_item_count(self):
            self.count_reads += 1
            return 351 if self.count_reads == 1 else 351 + self.item_add_calls

        def item_add(self, **kwargs):
            self.item_add_calls += 1
            item_id = f"ITEM{self.item_add_calls}"
            self.items[item_id] = {"id": item_id, "tags": list(required_tags)}
            return {"data": {"id": item_id}}

        def get_item(self, item_id):
            return self.items.get(item_id)

        def item_add_tags(self, item_id, tags):
            self.tag_calls += 1
            if item_id == "ITEM1":
                raise TimeoutError("timed out")
            return {"success": True}

    fake_client = FakeClient()
    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    monkeypatch.setattr(apply_runner, "EagleClient", lambda: fake_client)
    monkeypatch.setattr(apply_runner, "ITEM_READINESS_SLEEP_SECONDS", 0)

    result = apply_runner.apply_proposal(
        proposal_path=str(proposal_path),
        expected_count=351,
        apply=True,
    )

    assert result.aborted is False
    assert fake_client.item_add_calls == 2
    assert fake_client.tag_calls == 2
    assert [item["item_id"] for item in result.imported] == ["ITEM1", "ITEM2"]
    assert result.tagged[0] == {
        "item_id": "ITEM1",
        "tags": required_tags,
        "status": "success",
        "verification_method": "read-only item_get",
        "recovered": True,
    }
    assert result.tagged[1] == {"item_id": "ITEM2", "tags": required_tags, "status": "success"}
    assert result.errors[0]["operation"] == "tag_apply"
    assert result.errors[0]["recovered"] is True
    assert result.errors[0]["verification_method"] == "read-only item_get"
    assert result.errors[0]["item_id"] == "ITEM1"
    assert result.errors[0]["filename"] == "a.pdf"
    assert result.errors[0]["message"] == "timed out"

    audits = list(tmp_path.glob("proposal_a_apply_audit_*.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    assert audit["mode"] == "APPLY"
    assert audit["aborted"] is False
    assert audit["write_success_count"] == 2
    assert audit["write_failure_count"] == 0
    assert audit["errors"][0]["operation"] == "tag_apply"
    assert audit["errors"][0]["recovered"] is True
    assert audit["errors"][0]["verification_method"] == "read-only item_get"
    assert audit["tag_operations"][0]["recovered"] is True


def test_live_apply_tag_timeout_aborts_when_read_only_item_get_missing_tags(monkeypatch, tmp_path):
    import json

    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    source = tmp_path / "a.pdf"
    source.write_bytes(b"%PDF-1.4 a")
    required_tags = ["status:needs-review", "project:none", "format:pdf", "type:pdf", "source:manual"]
    proposal_path = tmp_path / "proposal_a.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": "proposal_a",
        "status": "PROPOSED",
        "approved_candidates": [{
            "filename": "a.pdf",
            "path": str(source),
            "proposed_tags": required_tags,
        }],
    }), encoding="utf-8")

    class FakeClient:
        def __init__(self):
            self.item_add_calls = 0
            self.tag_calls = 0

        def get_item_count(self):
            return 351

        def item_add(self, **kwargs):
            self.item_add_calls += 1
            return {"data": {"id": "ITEM1"}}

        def get_item(self, item_id):
            return {"id": item_id, "tags": ["status:needs-review", "format:pdf"]}

        def item_add_tags(self, item_id, tags):
            self.tag_calls += 1
            raise TimeoutError("timed out")

    fake_client = FakeClient()
    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    monkeypatch.setattr(apply_runner, "EagleClient", lambda: fake_client)
    monkeypatch.setattr(apply_runner, "ITEM_READINESS_SLEEP_SECONDS", 0)

    result = apply_runner.apply_proposal(
        proposal_path=str(proposal_path),
        expected_count=351,
        apply=True,
    )

    assert result.aborted is True
    assert fake_client.item_add_calls == 1
    assert fake_client.tag_calls == 1
    assert result.imported == [{"filename": "a.pdf", "item_id": "ITEM1", "status": "success"}]
    assert result.errors[0]["operation"] == "tag_apply"
    assert result.errors[0]["recovered"] is False
    assert result.errors[0]["verification_method"] == "read-only item_get"
    assert result.errors[0]["missing_tags"] == ["project:none", "type:pdf", "source:manual"]
    assert result.abort_reason.startswith("Post-import tag apply failed for a.pdf")

    audits = list(tmp_path.glob("proposal_a_apply_audit_*.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    assert audit["mode"] == "APPLY"
    assert audit["aborted"] is True
    assert audit["imported_items"][0]["item_id"] == "ITEM1"
    assert audit["errors"][0]["recovered"] is False
    assert audit["cleanup_attempted"] is False


def test_live_apply_readiness_timeout_writes_apply_audit_and_preserves_item_id(monkeypatch, tmp_path):
    import json

    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    source = tmp_path / "smoke.png"
    source.write_bytes(b"smoke")
    proposal_path = tmp_path / "proposal_a.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": "proposal_a",
        "status": "PROPOSED",
        "approved_candidates": [{
            "filename": "smoke.png",
            "path": str(source),
            "proposed_tags": ["status:needs-review"],
        }],
    }), encoding="utf-8")

    class FakeClient:
        def __init__(self):
            self.item_add_calls = 0
            self.tag_calls = 0
            self.readiness_reads = 0

        def get_item_count(self):
            return 346

        def item_add(self, **kwargs):
            self.item_add_calls += 1
            return {"data": {"id": "ITEM1"}}

        def get_item(self, item_id):
            self.readiness_reads += 1
            return None

        def item_add_tags(self, item_id, tags):
            self.tag_calls += 1
            raise AssertionError("tag apply must wait for item readiness")

    fake_client = FakeClient()
    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    monkeypatch.setattr(apply_runner, "EagleClient", lambda: fake_client)
    monkeypatch.setattr(apply_runner, "ITEM_READINESS_ATTEMPTS", 3)
    monkeypatch.setattr(apply_runner, "ITEM_READINESS_SLEEP_SECONDS", 0)

    result = apply_runner.apply_proposal(
        proposal_path=str(proposal_path),
        expected_count=346,
        apply=True,
    )

    assert result.aborted is True
    assert fake_client.item_add_calls == 1
    assert fake_client.readiness_reads == 3
    assert fake_client.tag_calls == 0
    assert result.imported == [{"filename": "smoke.png", "item_id": "ITEM1", "status": "success"}]
    assert result.errors[0]["operation"] == "item_readiness"
    assert result.errors[0]["item_id"] == "ITEM1"

    audits = list(tmp_path.glob("proposal_a_apply_audit_*.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    assert audit["mode"] == "APPLY"
    assert audit["imported_items"][0]["item_id"] == "ITEM1"
    assert audit["errors"][0]["operation"] == "item_readiness"
    assert audit["cleanup_attempted"] is False


def test_live_apply_readiness_resolves_then_tag_apply_succeeds(monkeypatch, tmp_path):
    import json

    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    source = tmp_path / "smoke.png"
    source.write_bytes(b"smoke")
    proposal_path = tmp_path / "proposal_a.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": "proposal_a",
        "status": "PROPOSED",
        "approved_candidates": [{
            "filename": "smoke.png",
            "path": str(source),
            "proposed_tags": ["status:needs-review"],
        }],
    }), encoding="utf-8")

    class FakeClient:
        def __init__(self):
            self.item_add_calls = 0
            self.tag_calls = 0
            self.count_reads = 0
            self.readiness_reads = 0

        def get_item_count(self):
            self.count_reads += 1
            return 346 if self.count_reads == 1 else 347

        def item_add(self, **kwargs):
            self.item_add_calls += 1
            return {"data": {"id": "ITEM1"}}

        def get_item(self, item_id):
            self.readiness_reads += 1
            if self.readiness_reads == 1:
                return None
            return {"id": item_id, "tags": []}

        def item_add_tags(self, item_id, tags):
            self.tag_calls += 1
            return {"success": True}

    fake_client = FakeClient()
    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    monkeypatch.setattr(apply_runner, "EagleClient", lambda: fake_client)
    monkeypatch.setattr(apply_runner, "ITEM_READINESS_ATTEMPTS", 3)
    monkeypatch.setattr(apply_runner, "ITEM_READINESS_SLEEP_SECONDS", 0)

    result = apply_runner.apply_proposal(
        proposal_path=str(proposal_path),
        expected_count=346,
        apply=True,
    )

    assert result.aborted is False
    assert fake_client.item_add_calls == 1
    assert fake_client.readiness_reads == 2
    assert fake_client.tag_calls == 1
    assert result.imported[0]["item_id"] == "ITEM1"
    assert result.tagged == [{
        "item_id": "ITEM1",
        "tags": ["status:needs-review"],
        "status": "success",
    }]
    assert result.errors == []


def test_live_apply_accepts_item_add_string_id_and_writes_apply_audit(monkeypatch, tmp_path):
    import json

    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    source = tmp_path / "smoke.png"
    source.write_bytes(b"smoke")
    proposal_path = tmp_path / "proposal_a.json"
    proposal_path.write_text(json.dumps({
        "proposal_id": "proposal_a",
        "status": "PROPOSED",
        "approved_candidates": [{
            "filename": "smoke.png",
            "path": str(source),
            "proposed_tags": ["status:needs-review"],
        }],
    }), encoding="utf-8")

    class FakeClient:
        def __init__(self):
            self.item_add_calls = 0
            self.tag_calls = 0
            self.count_reads = 0

        def get_item_count(self):
            self.count_reads += 1
            return 346 if self.count_reads == 1 else 347

        def item_add(self, **kwargs):
            self.item_add_calls += 1
            return {"status": "success", "data": "ITEM1"}

        def get_item(self, item_id):
            return {"id": item_id, "tags": []}

        def item_add_tags(self, item_id, tags):
            self.tag_calls += 1
            return {"success": True}

    fake_client = FakeClient()
    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    monkeypatch.setattr(apply_runner, "EagleClient", lambda: fake_client)
    monkeypatch.setattr(apply_runner, "ITEM_READINESS_SLEEP_SECONDS", 0)

    result = apply_runner.apply_proposal(
        proposal_path=str(proposal_path),
        expected_count=346,
        apply=True,
    )

    assert result.aborted is False
    assert fake_client.item_add_calls == 1
    assert fake_client.tag_calls == 1
    assert result.imported == [{"filename": "smoke.png", "item_id": "ITEM1", "status": "success"}]
    assert result.tagged == [{
        "item_id": "ITEM1",
        "tags": ["status:needs-review"],
        "status": "success",
    }]

    audits = list(tmp_path.glob("proposal_a_apply_audit_*.json"))
    assert len(audits) == 1
    audit = json.loads(audits[0].read_text(encoding="utf-8"))
    assert audit["mode"] == "APPLY"
    assert audit["imported_items"][0]["item_id"] == "ITEM1"
    assert audit["tag_operations"][0]["status"] == "success"


def test_hypothetical_metadata_retry_uses_preserved_item_id_without_reimport():
    """Safety model only: metadata retry must not call item_add again."""

    class FakeClient:
        def __init__(self):
            self.item_add_calls = 1
            self.tag_calls = []
            self.visible_after_reads = 2
            self.reads = 0

        def item_add(self, **kwargs):
            self.item_add_calls += 1
            raise AssertionError("metadata retry must not import")

        def get_item(self, item_id):
            self.reads += 1
            if self.reads < self.visible_after_reads:
                return None
            return {"id": item_id, "tags": []}

        def item_add_tags(self, item_id, tags):
            self.tag_calls.append((item_id, tuple(tags)))
            return {"success": True}

    def metadata_retry_probe(client, item_id, tags):
        for _ in range(3):
            item = client.get_item(item_id)
            if item:
                client.item_add_tags(item_id, tags)
                return True
        return False

    fake_client = FakeClient()

    assert metadata_retry_probe(fake_client, "ITEM1", ["status:needs-review"]) is True
    assert fake_client.item_add_calls == 1
    assert fake_client.tag_calls == [("ITEM1", ("status:needs-review",))]


def test_dry_run_audit_filename_and_behavior_remain_unchanged(monkeypatch, tmp_path):
    runner_dir = Path(__file__).resolve().parents[2] / "EagleImportRunner"
    if str(runner_dir) not in sys.path:
        sys.path.insert(0, str(runner_dir))

    import apply_runner

    monkeypatch.setattr(apply_runner, "LOGS_DIR", str(tmp_path))
    result = apply_runner.ApplyResult()
    proposal = {
        "proposal_id": "proposal_a",
        "approved_candidates": [{"filename": "smoke.png"}],
    }

    audit = apply_runner._generate_audit_log(
        proposal=proposal,
        result=result,
        count_before=346,
        mode="DRY-RUN",
        timestamp="2026-05-22T00:00:00Z",
    )

    assert audit["mode"] == "DRY-RUN"
    assert (tmp_path / "proposal_a_audit_20260522.json").exists()
    assert not (tmp_path / "proposal_a_apply_audit_20260522.json").exists()
