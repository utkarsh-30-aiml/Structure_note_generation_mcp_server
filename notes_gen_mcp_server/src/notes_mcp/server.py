"""
server.py — FastMCP server exposing Study Notes generation tools.

Architectural Boundary:
- This server does NOT initialize an LLM.
- It validates, renders, and exports structured notes received from the central system.
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any, Union

from fastmcp import FastMCP

from notes_mcp.config import settings
from notes_mcp.tools.document_info import get_document_info as _get_document_info
from notes_mcp.tools.document_info import list_generated_documents as _list_generated_documents
from notes_mcp.tools.export_markdown import export_study_notes_markdown as _export_study_notes_markdown
from notes_mcp.tools.export_pdf import export_study_notes_pdf as _export_study_notes_pdf
from notes_mcp.tools.render import render_study_notes as _render_study_notes
from notes_mcp.tools.validate import validate_study_notes as _validate_study_notes

# Configure structured application logging
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger("notes_mcp.server")

# Initialize FastMCP Server
mcp = FastMCP("Study Notes Generator")


def _normalize_dict_input(input_val: Union[dict[str, Any], str]) -> dict[str, Any]:
    """Helper to convert JSON string to dict if the client passed a raw string."""
    if isinstance(input_val, str):
        try:
            return json.loads(input_val)
        except Exception as e:
            logger.warning("Failed to parse JSON string: %s", e)
            return {"_invalid_json_str": input_val}
    return input_val


@mcp.tool()
def validate_study_notes(notes_data: dict[str, Any]) -> dict[str, Any]:
    """
    Validate the structured notes JSON before rendering.

    Checks required fields, nested section structures, formulas, tables,
    diagrams, image URLs, and source reference traceability.

    Args:
        notes_data: Structured StudyNotes JSON object.

    Returns:
        Structured validation results with valid boolean, errors, warnings,
        and validation_summary.
    """
    clean_data = _normalize_dict_input(notes_data)
    return _validate_study_notes(clean_data)


@mcp.tool()
async def render_study_notes(notes_data: dict[str, Any]) -> dict[str, Any]:
    """
    Convert validated StudyNotes JSON into a professionally formatted HTML document.

    Handles template rendering, KaTeX formula blocks, Mermaid diagrams,
    comparison tables, solved examples, and image processing with SSRF protection.

    Args:
        notes_data: Structured StudyNotes JSON object.

    Returns:
        Result containing status, document_id, absolute html_path, and any warnings.
    """
    clean_data = _normalize_dict_input(notes_data)
    return await _render_study_notes(clean_data)


@mcp.tool()
async def export_study_notes_pdf(document_id: str) -> dict[str, Any]:
    """
    Export the generated HTML document into an A4 professional PDF using Playwright.

    Ensures formulas, tables, diagrams, and headers/footers with page numbers
    render cleanly without split blocks.

    Args:
        document_id: Unique UUID of a previously rendered document.

    Returns:
        Result containing status, document_id, pdf_path, file_size, page_count, and warnings.
    """
    return await _export_study_notes_pdf(document_id=document_id.strip())


@mcp.tool()
async def export_study_notes_markdown(document_id: str) -> dict[str, Any]:
    """
    Export the study notes as a Markdown document.

    Preserves heading hierarchy, formulas with LaTeX delimiters, tables,
    code blocks, diagrams, and solved examples.

    Args:
        document_id: Unique UUID of a previously rendered document.

    Returns:
        Result containing status, document_id, markdown_path, and warnings.
    """
    return await _export_study_notes_markdown(document_id=document_id.strip())


@mcp.tool()
async def get_document_info(document_id: str) -> dict[str, Any]:
    """
    Retrieve metadata and available formats for a previously generated document.

    Args:
        document_id: Unique UUID of the document.

    Returns:
        Document details including title, subject, topic, available formats,
        generation time, and absolute file paths.
    """
    return await _get_document_info(document_id=document_id.strip())


@mcp.tool()
async def list_generated_documents(
    subject: str = "",
    topic: str = "",
    format_filter: str = "",
) -> dict[str, Any]:
    """
    List previously generated study notes with optional filters.

    Args:
        subject: Optional filter by academic subject (e.g. 'Operating Systems').
        topic: Optional filter by topic (e.g. 'Paging').
        format_filter: Optional format filter ('html', 'pdf', 'markdown').

    Returns:
        Summary list of document metadata.
    """
    return await _list_generated_documents(
        subject=subject.strip(),
        topic=topic.strip(),
        format_filter=format_filter.strip(),
    )


# Register Learning Progress Checkpoint tools (additive extension)
from notes_mcp.progress.tools import register_progress_tools
register_progress_tools(mcp)


if __name__ == "__main__":
    mcp.run()
