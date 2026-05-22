"""Instruction parser must only emit controlled tag values, never invent them."""
from eagle_intake_shelf.instruction_parser import parse_instruction, CONTROLLED_TAGS

_ALL_CONTROLLED = {f"{p}:{v}" for p, vs in CONTROLLED_TAGS.items() for v in vs}


def test_empty_instruction():
    h = parse_instruction("")
    assert h.tags == []
    assert h.folder is None


def test_only_controlled_values_emitted():
    h = parse_instruction("make these illustration style for the gfl project, approved")
    for tag in h.tags:
        assert tag in _ALL_CONTROLLED, f"{tag} is not a controlled value"
    assert "style:illustration" in h.tags
    assert "project:gfl" in h.tags
    assert "status:approved" in h.tags


def test_never_invents_unknown_values():
    h = parse_instruction("import as banana-flavored quux:nonsense unicorntag")
    assert h.tags == []  # nothing controlled matched


def test_prefix_value_token_must_be_controlled():
    h = parse_instruction("status:approved status:bogus project:gfl project:fake")
    assert "status:approved" in h.tags
    assert "project:gfl" in h.tags
    assert "status:bogus" not in h.tags
    assert "project:fake" not in h.tags


def test_folder_hint_extracted():
    h = parse_instruction("selfies into Personal/Selfies, approved")
    assert h.folder == "Personal/Selfies"
    assert "status:approved" in h.tags


def test_alias_maps_to_controlled():
    h = parse_instruction("a folder of selfies")
    assert "source:camera" in h.tags
