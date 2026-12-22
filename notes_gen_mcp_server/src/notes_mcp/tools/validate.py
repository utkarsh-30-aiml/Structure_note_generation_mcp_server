"""
validate.py — Tool 1: Validates structured StudyNotes JSON before rendering.
"""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError

from notes_mcp.schemas.study_notes import NoteSection, StudyNotes, ValidationResult
from notes_mcp.services.diagram_renderer import DiagramRenderer
from notes_mcp.services.formula_renderer import FormulaRenderer

logger = logging.getLogger(__name__)


def validate_study_notes(notes_data: dict[str, Any]) -> dict[str, Any]:
    """
    Validate the structured study notes JSON before rendering.

    Checks:
    - Pydantic schema constraints (types, required fields, table row/column lengths)
    - LaTeX formula syntax and brackets
    - Mermaid diagram syntax and supported keywords
    - Image URLs
    - Traceability: checks if source_ids in sections/formulas/examples match source_references

    Returns:
        dict matching ValidationResult schema:
        - valid: bool
        - errors: list[str]
        - warnings: list[str]
        - validation_summary: str
    """
    errors: list[str] = []
    warnings: list[str] = []

    # 1. Pydantic Model Validation
    notes: StudyNotes | None = None
    try:
        notes = StudyNotes.model_validate(notes_data)
    except ValidationError as e:
        for err in e.errors():
            loc = " -> ".join(str(item) for item in err["loc"])
            msg = err["msg"]
            errors.append(f"Validation error at [{loc}]: {msg}")

        return ValidationResult(
            valid=False,
            errors=errors,
            warnings=warnings,
            validation_summary=f"Validation failed with {len(errors)} error(s)."
        ).model_dump()
    except Exception as exc:
        return ValidationResult(
            valid=False,
            errors=[f"Failed to parse study notes JSON: {exc}"],
            warnings=[],
            validation_summary="Invalid JSON structure."
        ).model_dump()

    # 2. Deep Structural and Domain-specific Validation
    formula_renderer = FormulaRenderer()
    diagram_renderer = DiagramRenderer()

    # Known source IDs for traceability check
    declared_source_ids = {src.source_id for src in notes.source_references}

    def check_sources(source_ids: list[str], context: str):
        for sid in source_ids:
            if sid not in declared_source_ids:
                warnings.append(f"Source ID '{sid}' in {context} is not defined in source_references.")

    def inspect_section(sec: NoteSection, path: str):
        if not sec.heading.strip():
            errors.append(f"Empty section heading at {path}")

        check_sources(sec.source_ids, f"section '{sec.heading}'")

        # Validate formulas
        for f_idx, formula in enumerate(sec.formulas):
            f_path = f"{path} -> Formula '{formula.title}'"
            check_sources(formula.source_ids, f_path)
            is_valid_latex, latex_warns = formula_renderer.validate_latex(formula.latex)
            if not is_valid_latex:
                warnings.extend([f"{f_path}: {w}" for w in latex_warns])

        # Validate diagrams
        for d_idx, diagram in enumerate(sec.diagrams):
            d_path = f"{path} -> Diagram '{diagram.title}'"
            check_sources(diagram.source_ids, d_path)
            is_valid_mermaid, m_errs = diagram_renderer.validate_mermaid(diagram.mermaid_code)
            if not is_valid_mermaid:
                warnings.extend([f"{d_path}: {e}" for e in m_errs])

        # Validate examples
        for e_idx, ex in enumerate(sec.examples):
            e_path = f"{path} -> Example '{ex.title}'"
            check_sources(ex.source_ids, e_path)
            if not ex.solution_steps:
                errors.append(f"{e_path} has no solution steps.")

        # Validate tables
        for t_idx, tbl in enumerate(sec.tables):
            t_path = f"{path} -> Table '{tbl.title}'"
            check_sources(tbl.source_ids, t_path)

        # Validate images
        for img_idx, img in enumerate(sec.images):
            if not img.image_url.startswith(("http://", "https://")):
                errors.append(f"{path} -> Image #{img_idx+1}: Invalid URL scheme.")

        # Recurse subsections
        for s_idx, sub in enumerate(sec.subsections):
            inspect_section(sub, f"{path} -> Subsection '{sub.heading}'")

    for idx, s in enumerate(notes.sections, start=1):
        inspect_section(s, f"Section {idx} ('{s.heading}')")

    # Validate Practice Questions
    for q_idx, q in enumerate(notes.practice_questions, start=1):
        if not q.question.strip():
            errors.append(f"Question #{q_idx} is empty.")
        if q.question_type.value in ("MCQ", "MSQ") and not q.options:
            warnings.append(f"Question #{q_idx} is marked {q.question_type.value} but provides no options.")

    is_valid = len(errors) == 0
    summary = (
        f"Validation passed successfully with {len(warnings)} warning(s)."
        if is_valid
        else f"Validation failed with {len(errors)} error(s) and {len(warnings)} warning(s)."
    )

    return ValidationResult(
        valid=is_valid,
        errors=errors,
        warnings=warnings,
        validation_summary=summary,
    ).model_dump()
