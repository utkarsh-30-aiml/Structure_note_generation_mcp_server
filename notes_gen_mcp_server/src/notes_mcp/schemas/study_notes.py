"""
study_notes.py — Pydantic v2 models for the StudyNotes input schema.

These models define the structured JSON that the central LLM generates
and sends to this MCP server for rendering.  The server never modifies
the *semantic* content — it only validates, renders, and exports.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator


# ── Enums ───────────────────────────────────────────────────────────────


class DiagramType(str, Enum):
    """Supported Mermaid diagram types."""

    FLOWCHART = "flowchart"
    SEQUENCE = "sequence"
    ARCHITECTURE = "architecture"
    CONCEPT_MAP = "concept_map"
    STATE_DIAGRAM = "state_diagram"
    CLASS_DIAGRAM = "class_diagram"


class QuestionType(str, Enum):
    """GATE question formats."""

    MCQ = "MCQ"
    MSQ = "MSQ"
    NAT = "NAT"
    DESCRIPTIVE = "descriptive"


# ── Leaf Models ─────────────────────────────────────────────────────────


class FormulaVariable(BaseModel):
    """A single variable appearing in a formula."""

    model_config = ConfigDict(extra="forbid")

    symbol: str = Field(..., min_length=1, description="Variable symbol (e.g. 'n', 'P')")
    meaning: str = Field(..., min_length=1, description="What the variable represents")
    unit: Optional[str] = Field(None, description="SI unit if applicable")


class Formula(BaseModel):
    """A mathematical formula rendered via KaTeX."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1)
    latex: str = Field(..., min_length=1, description="LaTeX expression")
    explanation: Optional[str] = None
    variables: list[FormulaVariable] = Field(default_factory=list)
    example_usage: Optional[str] = None
    source_ids: list[str] = Field(default_factory=list)


class Example(BaseModel):
    """A fully worked example / solved problem."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1)
    problem: str = Field(..., min_length=1)
    given: Optional[str] = None
    solution_steps: list[str] = Field(default_factory=list, min_length=1)
    final_answer: str = Field(..., min_length=1)
    explanation: Optional[str] = None
    source_ids: list[str] = Field(default_factory=list)


class ComparisonTable(BaseModel):
    """A comparison table with headers and rows."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1)
    description: Optional[str] = None
    headers: list[str] = Field(..., min_length=2)
    rows: list[list[str]] = Field(..., min_length=1)
    source_ids: list[str] = Field(default_factory=list)

    @field_validator("rows")
    @classmethod
    def rows_match_headers(cls, rows: list[list[str]], info) -> list[list[str]]:
        """Every row must have the same number of cells as there are headers."""
        headers = info.data.get("headers")
        if headers is not None:
            expected = len(headers)
            for idx, row in enumerate(rows):
                if len(row) != expected:
                    raise ValueError(
                        f"Row {idx} has {len(row)} cells but {expected} headers exist"
                    )
        return rows


class Diagram(BaseModel):
    """A Mermaid.js diagram."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1)
    diagram_type: DiagramType
    mermaid_code: str = Field(..., min_length=1)
    explanation: Optional[str] = None
    source_ids: list[str] = Field(default_factory=list)


class ImageBlock(BaseModel):
    """An image to embed (URL from the topic‐notes scraper)."""

    model_config = ConfigDict(extra="forbid")

    image_url: str = Field(..., min_length=1, description="HTTP/HTTPS URL of the image")
    alt_text: str = Field(default="", description="Alt text for accessibility")
    caption: Optional[str] = None
    source_url: Optional[str] = None
    source_id: Optional[str] = None

    @field_validator("image_url")
    @classmethod
    def validate_url_scheme(cls, v: str) -> str:
        v = v.strip()
        if not v.lower().startswith(("http://", "https://")):
            raise ValueError("image_url must start with http:// or https://")
        return v


class PracticeQuestion(BaseModel):
    """A GATE‐style practice question."""

    model_config = ConfigDict(extra="forbid")

    question: str = Field(..., min_length=1)
    question_type: QuestionType = QuestionType.MCQ
    options: list[str] = Field(default_factory=list)
    correct_answer: str = Field(..., min_length=1)
    explanation: Optional[str] = None
    source: Optional[str] = None
    year: Optional[int] = None
    marks: Optional[int] = None
    source_ids: list[str] = Field(default_factory=list)


class SourceReference(BaseModel):
    """Attribution back to original source material."""

    model_config = ConfigDict(extra="forbid")

    source_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1)
    source_name: Optional[str] = None
    source_url: Optional[str] = None
    relevance: Optional[str] = None


# ── Composite Leaf Models ───────────────────────────────────────────────


class QuickRevision(BaseModel):
    """Short‐form revision block."""

    model_config = ConfigDict(extra="forbid")

    important_formulas: list[str] = Field(default_factory=list)
    important_facts: list[str] = Field(default_factory=list)
    key_summaries: list[str] = Field(default_factory=list)


class CommonMistake(BaseModel):
    """A common conceptual mistake students make."""

    model_config = ConfigDict(extra="forbid")

    mistake: str = Field(..., min_length=1)
    correction: str = Field(..., min_length=1)
    explanation: Optional[str] = None


# ── Recursive Section Model ─────────────────────────────────────────────


class NoteSection(BaseModel):
    """
    A single section of the study notes.

    Supports recursive nesting via *subsections* so that complex topics
    can be organized hierarchically (e.g. Chapter → Section → Sub‑section).
    """

    model_config = ConfigDict(extra="forbid")

    heading: str = Field(..., min_length=1)
    explanation: Optional[str] = None
    key_points: list[str] = Field(default_factory=list)
    formulas: list[Formula] = Field(default_factory=list)
    examples: list[Example] = Field(default_factory=list)
    tables: list[ComparisonTable] = Field(default_factory=list)
    diagrams: list[Diagram] = Field(default_factory=list)
    images: list[ImageBlock] = Field(default_factory=list)
    subsections: list[NoteSection] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)


# ── Top‑Level Model ────────────────────────────────────────────────────


class StudyNotes(BaseModel):
    """
    Complete study‑notes document generated by the central LLM.

    This is the top‑level object that the central application sends
    to ``validate_study_notes`` and ``render_study_notes``.
    """

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1)
    subject: str = Field(..., min_length=1)
    topic: str = Field(..., min_length=1)
    description: Optional[str] = None
    difficulty_level: Optional[str] = None
    estimated_study_time: Optional[str] = None

    learning_objectives: list[str] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)

    sections: list[NoteSection] = Field(..., min_length=1)

    quick_revision: Optional[QuickRevision] = None
    common_mistakes: list[CommonMistake] = Field(default_factory=list)
    practice_questions: list[PracticeQuestion] = Field(default_factory=list)
    source_references: list[SourceReference] = Field(default_factory=list)

    metadata: dict[str, Any] = Field(default_factory=dict)


# ── Validation Result ──────────────────────────────────────────────────


class ValidationResult(BaseModel):
    """Structured result returned by validate_study_notes."""

    valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    validation_summary: str = ""
