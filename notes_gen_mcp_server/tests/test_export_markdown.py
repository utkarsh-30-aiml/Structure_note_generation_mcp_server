"""
test_export_markdown.py — Unit tests for Markdown export.
"""

from pathlib import Path
import pytest

from notes_mcp.tools.export_markdown import export_study_notes_markdown
from notes_mcp.tools.render import render_study_notes


@pytest.mark.asyncio
async def test_export_study_notes_markdown(sample_notes_data: dict, temp_output_dir: Path):
    # 1. Render first to create document
    render_res = await render_study_notes(sample_notes_data)
    doc_id = render_res["document_id"]

    # 2. Export markdown
    md_res = await export_study_notes_markdown(doc_id)
    assert md_res["status"] == "success"
    md_path = Path(md_res["markdown_path"])
    assert md_path.exists()

    md_content = md_path.read_text(encoding="utf-8")
    assert "# Comprehensive Guide to Multilevel Paging" in md_content
    assert "```mermaid" in md_content
    assert "$$" in md_content
    assert "| Space Overhead |" in md_content
    assert "Quick Revision" in md_content
