"""
test_validation.py — Tests for the validate_study_notes tool.
"""

from notes_mcp.tools.validate import validate_study_notes


def test_validate_valid_study_notes(sample_notes_data):
    res = validate_study_notes(sample_notes_data)
    assert res["valid"] is True
    assert len(res["errors"]) == 0
    assert "passed" in res["validation_summary"].lower()


def test_validate_missing_required_fields():
    incomplete = {
        "title": "Incomplete Notes",
        # Missing subject, topic, sections!
    }
    res = validate_study_notes(incomplete)
    assert res["valid"] is False
    assert len(res["errors"]) > 0


def test_validate_unmatched_source_id_warning(sample_notes_data):
    # Alter a formula to reference an undeclared source
    bad_data = dict(sample_notes_data)
    bad_data["sections"][0]["formulas"][0]["source_ids"] = ["non_existent_source_123"]

    res = validate_study_notes(bad_data)
    assert res["valid"] is True  # Warning does not invalidate document
    assert any("non_existent_source_123" in w for w in res["warnings"])


def test_validate_malformed_latex_bracket(sample_notes_data):
    bad_data = dict(sample_notes_data)
    bad_data["sections"][0]["formulas"][0]["latex"] = "\\frac{A}{B"  # missing closing brace

    res = validate_study_notes(bad_data)
    assert any("bracket" in w.lower() or "unclosed" in w.lower() or "unmatched" in w.lower() for w in res["warnings"])
