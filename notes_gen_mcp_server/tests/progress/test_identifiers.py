"""
test_identifiers.py — Tests for deterministic, stable subtopic identification.
"""

from notes_mcp.progress.identifiers import (
    extract_meaningful_subtopics,
    generate_subtopic_id,
    normalize_text,
)


def test_generate_subtopic_id_determinism():
    id1 = generate_subtopic_id(
        subject="Operating Systems",
        topic="Multilevel Paging",
        subtopic_title="Page Table Size Overhead",
        parent_heading="Motivation",
    )
    id2 = generate_subtopic_id(
        subject="Operating Systems",
        topic="Multilevel Paging",
        subtopic_title="Page Table Size Overhead",
        parent_heading="Motivation",
    )
    assert id1 == id2
    assert id1.startswith("sub_")


def test_generate_subtopic_id_numbering_invariance():
    id_numbered = generate_subtopic_id(
        subject="Operating Systems",
        topic="Multilevel Paging",
        subtopic_title="1.1 Page Table Size Overhead",
        parent_heading="1. Motivation",
    )
    id_clean = generate_subtopic_id(
        subject="Operating Systems",
        topic="Multilevel Paging",
        subtopic_title="Page Table Size Overhead",
        parent_heading="Motivation",
    )
    assert id_numbered == id_clean


def test_generate_subtopic_id_disambiguation_by_parent():
    id_sec1 = generate_subtopic_id(
        subject="Operating Systems",
        topic="Multilevel Paging",
        subtopic_title="Overview",
        parent_heading="Section 1",
    )
    id_sec2 = generate_subtopic_id(
        subject="Operating Systems",
        topic="Multilevel Paging",
        subtopic_title="Overview",
        parent_heading="Section 2",
    )
    assert id_sec1 != id_sec2


def test_extract_meaningful_subtopics_reordering(sample_notes_data: dict):
    subtopics_original = extract_meaningful_subtopics(sample_notes_data)
    assert len(subtopics_original) > 0

    # Reverse section order
    modified_data = dict(sample_notes_data)
    modified_data["sections"] = list(reversed(sample_notes_data["sections"]))

    subtopics_reordered = extract_meaningful_subtopics(modified_data)

    ids_orig = {s["subtopic_id"] for s in subtopics_original}
    ids_reordered = {s["subtopic_id"] for s in subtopics_reordered}

    assert ids_orig == ids_reordered
