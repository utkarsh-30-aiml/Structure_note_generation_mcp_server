"""
export_markdown.py — Tool 4: Converts structured study notes into Markdown.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from notes_mcp.schemas.study_notes import NoteSection, StudyNotes
from notes_mcp.services.storage_service import StorageService

logger = logging.getLogger(__name__)


def _render_section_md(sec: NoteSection, level: int = 2) -> list[str]:
    """Recursively convert a NoteSection into markdown lines."""
    lines: list[str] = []
    prefix = "#" * level
    lines.append(f"{prefix} {sec.heading}\n")

    if sec.explanation:
        lines.append(f"{sec.explanation}\n")

    if sec.key_points:
        lines.append("**Key Takeaways:**\n")
        for pt in sec.key_points:
            lines.append(f"- {pt}")
        lines.append("")

    for f in sec.formulas:
        lines.append(f"### Formula: {f.title}\n")
        lines.append(f"$$\n{f.latex}\n$$\n")
        if f.explanation:
            lines.append(f"{f.explanation}\n")
        if f.variables:
            lines.append("| Symbol | Meaning | Unit |")
            lines.append("| :--- | :--- | :--- |")
            for v in f.variables:
                unit = v.unit or "—"
                lines.append(f"| `{v.symbol}` | {v.meaning} | {unit} |")
            lines.append("")
        if f.example_usage:
            lines.append(f"> **Application:** {f.example_usage}\n")

    for ex in sec.examples:
        lines.append(f"### Example: {ex.title}\n")
        lines.append(f"**Problem:** {ex.problem}\n")
        if ex.given:
            lines.append(f"**Given:** {ex.given}\n")
        lines.append("**Solution Steps:**")
        for idx, step in enumerate(ex.solution_steps, start=1):
            lines.append(f"{idx}. {step}")
        lines.append("")
        lines.append(f"**Final Answer:** `{ex.final_answer}`\n")
        if ex.explanation:
            lines.append(f"{ex.explanation}\n")

    for tbl in sec.tables:
        lines.append(f"### Table: {tbl.title}\n")
        if tbl.description:
            lines.append(f"*{tbl.description}*\n")
        headers = " | ".join(tbl.headers)
        lines.append(f"| {headers} |")
        lines.append(f"| {' | '.join(['---'] * len(tbl.headers))} |")
        for row in tbl.rows:
            lines.append(f"| {' | '.join(row)} |")
        lines.append("")

    for d in sec.diagrams:
        lines.append(f"### Diagram: {d.title}\n")
        lines.append("```mermaid")
        lines.append(d.mermaid_code)
        lines.append("```\n")
        if d.explanation:
            lines.append(f"*{d.explanation}*\n")

    for img in sec.images:
        alt = img.alt_text or img.caption or "Image"
        caption = f" *({img.caption})*" if img.caption else ""
        lines.append(f"![{alt}]({img.image_url}){caption}\n")
        if img.source_url:
            lines.append(f"<small>Source: [{img.source_url}]({img.source_url})</small>\n")

    for sub in sec.subsections:
        lines.extend(_render_section_md(sub, level=level + 1))

    return lines


def generate_markdown(notes: StudyNotes) -> str:
    """Generate complete Markdown text from a StudyNotes model."""
    lines: list[str] = []

    # Title & Metadata
    lines.append(f"# {notes.title}\n")
    lines.append(f"> **Subject:** {notes.subject} | **Topic:** {notes.topic}")
    meta_parts = []
    if notes.difficulty_level:
        meta_parts.append(f"**Difficulty:** {notes.difficulty_level}")
    if notes.estimated_study_time:
        meta_parts.append(f"**Est. Time:** {notes.estimated_study_time}")
    if meta_parts:
        lines.append(f"> {' | '.join(meta_parts)}")
    lines.append("")

    if notes.description:
        lines.append(f"{notes.description}\n")

    # Prerequisites
    if notes.prerequisites:
        lines.append("## Prerequisites\n")
        for p in notes.prerequisites:
            lines.append(f"- {p}")
        lines.append("")

    # Objectives
    if notes.learning_objectives:
        lines.append("## Learning Objectives\n")
        for o in notes.learning_objectives:
            lines.append(f"- {o}")
        lines.append("")

    # Sections
    for s in notes.sections:
        lines.extend(_render_section_md(s, level=2))

    # Quick Revision
    if notes.quick_revision:
        lines.append("## ⚡ Quick Revision\n")
        if notes.quick_revision.important_formulas:
            lines.append("### Important Formulas")
            for f in notes.quick_revision.important_formulas:
                lines.append(f"- {f}")
            lines.append("")
        if notes.quick_revision.important_facts:
            lines.append("### Important Facts")
            for fact in notes.quick_revision.important_facts:
                lines.append(f"- {fact}")
            lines.append("")
        if notes.quick_revision.key_summaries:
            lines.append("### Key Summaries")
            for ks in notes.quick_revision.key_summaries:
                lines.append(f"- {ks}")
            lines.append("")

    # Common Mistakes
    if notes.common_mistakes:
        lines.append("## ⚠️ Common Pitfalls & Mistakes\n")
        for m in notes.common_mistakes:
            lines.append(f"**Mistake:** {m.mistake}")
            lines.append(f"**Correction:** {m.correction}")
            if m.explanation:
                lines.append(f"*{m.explanation}*")
            lines.append("")

    # Practice Questions
    if notes.practice_questions:
        lines.append("## 📝 GATE PYQs & Practice Problems\n")
        for idx, q in enumerate(notes.practice_questions, start=1):
            year_str = f" [GATE {q.year}]" if q.year else ""
            marks_str = f" ({q.marks} Mark{'s' if q.marks and q.marks > 1 else ''})" if q.marks else ""
            q_type = q.question_type.value if hasattr(q.question_type, "value") else q.question_type
            lines.append(f"### Q{idx}. ({q_type}){year_str}{marks_str}\n")
            lines.append(f"{q.question}\n")
            if q.options:
                for opt_idx, opt in enumerate(q.options):
                    letter = chr(ord('A') + opt_idx)
                    lines.append(f"- **({letter})** {opt}")
                lines.append("")
            lines.append(f"> **Correct Answer:** `{q.correct_answer}`")
            if q.explanation:
                lines.append(f"> **Explanation:** {q.explanation}")
            lines.append("")

    # References
    if notes.source_references:
        lines.append("## References & Sources\n")
        for ref in notes.source_references:
            name_str = f" — *{ref.source_name}*" if ref.source_name else ""
            url_str = f": [{ref.source_url}]({ref.source_url})" if ref.source_url else ""
            rel_str = f" (Relevance: {ref.relevance})" if ref.relevance else ""
            lines.append(f"- **[{ref.source_id}]** {ref.title}{name_str}{url_str}{rel_str}")
        lines.append("")

    return "\n".join(lines)


async def export_study_notes_markdown(document_id: str) -> dict[str, Any]:
    """
    Export study notes into Markdown format.

    Args:
        document_id: Unique UUID of the generated study notes document.

    Returns:
        dict:
        - status: "success" | "error"
        - document_id: str
        - markdown_path: str (absolute path)
        - warnings: list[str]
    """
    storage = StorageService()
    doc_info = await storage.get_document_info(document_id)

    print("\nDEBUG DOCUMENT INFO:")
    print(doc_info)
    print("\nDEBUG METADATA:")
    print(doc_info.get("metadata") if doc_info else None)

    if not doc_info:
        return {
            "status": "error",
            "document_id": document_id,
            "markdown_path": "",
            "error": f"Document ID '{document_id}' not found.",
            "warnings": [],
        }

    # doc_dir_str = doc_info.get("doc_dir")
    # if not doc_dir_str:
    #     # Fallback using document.json search
    #     return {
    #         "status": "error",
    #         "document_id": document_id,
    #         "markdown_path": "",
    #         "error": f"Directory for document '{document_id}' could not be located.",
    #         "warnings": [],
    #     }

    # doc_dir = Path(doc_dir_str)
    # doc_json_path = doc_dir / "document.json"

    file_paths = doc_info.get("file_paths", {})

    json_path = file_paths.get("json")

    if not json_path:
        return {
            "status": "error",
            "document_id": document_id,
            "markdown_path": "",
            "error": f"Document JSON for '{document_id}' could not be located.",
            "warnings": [],
        }

    doc_json_path = Path(json_path)

    if not doc_json_path.exists():
        return {
            "status": "error",
            "document_id": document_id,
            "markdown_path": "",
            "error": f"Document JSON file does not exist: {doc_json_path}",
            "warnings": [],
        }

    doc_dir = doc_json_path.parent

    if not doc_json_path.exists():
        return {
            "status": "error",
            "document_id": document_id,
            "markdown_path": "",
            "error": f"document.json not found in {doc_dir}",
            "warnings": [],
        }

    try:
        raw_json = json.loads(doc_json_path.read_text(encoding="utf-8"))
        notes = StudyNotes.model_validate(raw_json)
        md_text = generate_markdown(notes)
        saved_md_path = await storage.save_markdown(doc_dir, md_text)
        #await storage.save_document_metadata(document_id, {})
    except Exception as exc:
        logger.error("Failed to export markdown: %s", exc, exc_info=True)
        return {
            "status": "error",
            "document_id": document_id,
            "markdown_path": "",
            "error": f"Failed generating Markdown: {exc}",
            "warnings": [],
        }

    return {
        "status": "success",
        "document_id": document_id,
        "markdown_path": str(saved_md_path.resolve()),
        "warnings": [],
    }
