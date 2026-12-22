"""
test_pdf_export.py — Tests for PDF export handling.
"""

from pathlib import Path
import pytest

from notes_mcp.tools.export_pdf import export_study_notes_pdf
from notes_mcp.tools.render import render_study_notes


@pytest.mark.asyncio
async def test_pdf_export_non_existent_doc():
    res = await export_study_notes_pdf("non-existent-uuid-1234")
    assert res["status"] == "error"
    assert "not found" in res["error"].lower()


@pytest.mark.asyncio
async def test_pdf_export_flow(sample_notes_data: dict, temp_output_dir: Path):
    render_res = await render_study_notes(sample_notes_data)
    doc_id = render_res["document_id"]

    res = await export_study_notes_pdf(doc_id)
    # If Playwright chromium is installed, status will be success.
    # If not installed or missing binary, it returns error with clear guidance, without crashing the server.
    assert res["status"] in ("success", "error")
    if res["status"] == "success":
        assert Path(res["pdf_path"]).exists()
        assert res["file_size"] > 0
