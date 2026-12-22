"""
export_pdf.py — Tool 3: Converts the rendered HTML study notes into a PDF using Playwright.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from notes_mcp.services.pdf_generator import PDFGenerator
from notes_mcp.services.storage_service import StorageService

logger = logging.getLogger(__name__)


async def export_study_notes_pdf(document_id: str) -> dict[str, Any]:
    """
    Export a previously rendered HTML study document into an A4 PDF.

    Args:
        document_id: Unique UUID of the generated study notes document.

    Returns:
        dict:
        - status: "success" | "error"
        - document_id: str
        - pdf_path: str (absolute path)
        - file_size: int (bytes)
        - page_count: int
        - warnings: list[str]
    """
    storage = StorageService()
    doc_info = await storage.get_document_info(document_id)

    if not doc_info:
        return {
            "status": "error",
            "document_id": document_id,
            "pdf_path": "",
            "file_size": 0,
            "page_count": 0,
            "error": f"Document ID '{document_id}' not found.",
            "warnings": [],
        }

    html_path_str = doc_info.get("file_paths", {}).get("html")
    if not html_path_str or not Path(html_path_str).exists():
        return {
            "status": "error",
            "document_id": document_id,
            "pdf_path": "",
            "file_size": 0,
            "page_count": 0,
            "error": f"HTML file for document '{document_id}' does not exist. Call render_study_notes first.",
            "warnings": [],
        }

    html_path = Path(html_path_str)
    doc_dir = html_path.parent
    pdf_path = doc_dir / "notes.pdf"

    pdf_gen = PDFGenerator()
    res = await pdf_gen.generate_pdf(html_path=html_path, output_path=pdf_path)

    if res.get("status") != "success":
        return {
            "status": "error",
            "document_id": document_id,
            "pdf_path": "",
            "file_size": 0,
            "page_count": 0,
            "error": res.get("error", "PDF generation failed"),
            "warnings": res.get("warnings", []),
        }

    # Update metadata index so that 'pdf' shows up in available_formats
    await storage.save_document_metadata(document_id, {})

    return {
        "status": "success",
        "document_id": document_id,
        "pdf_path": str(pdf_path.resolve()),
        "file_size": res.get("file_size", 0),
        "page_count": res.get("page_count", 0),
        "warnings": res.get("warnings", []),
    }
