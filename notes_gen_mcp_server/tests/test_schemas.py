"""
test_schemas.py — Tests for Pydantic v2 schemas.
"""

import pytest
from pydantic import ValidationError

from notes_mcp.schemas.study_notes import (
    ComparisonTable,
    Diagram,
    DiagramType,
    Example,
    Formula,
    FormulaVariable,
    ImageBlock,
    PracticeQuestion,
    QuestionType,
    StudyNotes,
)


def test_valid_study_notes(sample_notes_data):
    notes = StudyNotes.model_validate(sample_notes_data)
    assert notes.title.startswith("Comprehensive Guide to Multilevel Paging")
    assert notes.subject == "Operating Systems"
    assert len(notes.sections) >= 2


def test_invalid_table_row_column_mismatch():
    with pytest.raises(ValidationError) as exc_info:
        ComparisonTable(
            title="Invalid Table",
            headers=["Col A", "Col B", "Col C"],
            rows=[
                ["1", "2", "3"],
                ["4", "5"],  # Missing one column!
            ],
        )
    assert "Row 1 has 2 cells but 3 headers exist" in str(exc_info.value)


def test_image_url_scheme_validation():
    with pytest.raises(ValidationError):
        ImageBlock(
            image_url="ftp://example.com/image.png",
            alt_text="Invalid scheme",
        )

    # Valid http / https
    img = ImageBlock(image_url="https://example.com/diagram.png")
    assert img.image_url == "https://example.com/diagram.png"


def test_formula_extra_fields_forbidden():
    with pytest.raises(ValidationError):
        Formula(
            title="Formula",
            latex="x = y",
            unauthorized_field="malicious",
        )


def test_question_types():
    q = PracticeQuestion(
        question="What is 2+2?",
        question_type=QuestionType.NAT,
        correct_answer="4",
    )
    assert q.question_type == QuestionType.NAT
