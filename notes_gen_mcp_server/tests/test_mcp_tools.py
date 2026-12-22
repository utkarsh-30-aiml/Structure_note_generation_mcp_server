"""
test_mcp_tools.py — End-to-end tests for all MCP tools.
"""

from pathlib import Path
import pytest

from notes_mcp.tools.document_info import get_document_info, list_generated_documents
from notes_mcp.tools.export_markdown import export_study_notes_markdown
from notes_mcp.tools.render import render_study_notes
from notes_mcp.tools.validate import validate_study_notes


@pytest.mark.asyncio
async def test_full_mcp_tool_lifecycle(sample_notes_data: dict, temp_output_dir: Path):
    # 1. validate_study_notes
    val_res = validate_study_notes(sample_notes_data)
    assert val_res["valid"] is True

    # 2. render_study_notes
    render_res = await render_study_notes(sample_notes_data)
    assert render_res["status"] == "success"
    doc_id = render_res["document_id"]
    assert doc_id != ""

    # 3. export_study_notes_markdown
    md_res = await export_study_notes_markdown(doc_id)
    assert md_res["status"] == "success"
    assert Path(md_res["markdown_path"]).exists()

    # 4. get_document_info
    info_res = await get_document_info(doc_id)
    assert info_res["status"] == "success"
    assert info_res["title"] == sample_notes_data["title"]
    assert "html" in info_res["available_formats"]
    assert "markdown" in info_res["available_formats"]

    # 5. list_generated_documents
    list_res = await list_generated_documents()
    assert list_res["status"] == "success"
    assert list_res["total"] >= 1
    assert any(d["document_id"] == doc_id for d in list_res["documents"])

    # 6. list_generated_documents with filter
    filter_res = await list_generated_documents(subject="Operating Systems")
    assert filter_res["total"] >= 1

    empty_filter_res = await list_generated_documents(subject="Quantum Physics")
    assert empty_filter_res["total"] == 0
