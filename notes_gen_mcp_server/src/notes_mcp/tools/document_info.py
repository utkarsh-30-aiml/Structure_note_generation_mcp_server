"""
document_info.py — Tools 5 & 6: Metadata retrieval and document listing.
"""

from __future__ import annotations

import logging
from typing import Any

from notes_mcp.services.storage_service import StorageService

logger = logging.getLogger(__name__)


async def get_document_info(document_id: str) -> dict[str, Any]:
    """
    Retrieve metadata and available formats for a previously generated document.

    Args:
        document_id: Unique UUID of the document.

    Returns:
        dict:
        - document_id: str
        - title: str
        - subject: str
        - topic: str
        - available_formats: list[str] (e.g. ['html', 'pdf', 'markdown'])
        - generated_at: str (ISO datetime)
        - file_paths: dict[str, str] (format -> absolute path)
        - metadata: dict
    """
    storage = StorageService()
    info = await storage.get_document_info(document_id)

    if not info:
        return {
            "status": "error",
            "document_id": document_id,
            "error": f"Document with ID '{document_id}' was not found.",
        }

    return {
        "status": "success",
        "document_id": info.get("document_id"),
        "title": info.get("title", ""),
        "subject": info.get("subject", ""),
        "topic": info.get("topic", ""),
        "available_formats": info.get("available_formats", []),
        "generated_at": info.get("generated_at", ""),
        "file_paths": info.get("file_paths", {}),
        "metadata": info.get("metadata", {}),
    }


async def list_generated_documents(
    subject: str = "",
    topic: str = "",
    format_filter: str = "",
) -> dict[str, Any]:
    """
    List previously generated study notes with optional filters.

    Args:
        subject: Optional filter by academic subject (case-insensitive substring)
        topic: Optional filter by topic name (case-insensitive substring)
        format_filter: Optional filter by format ('html', 'pdf', 'markdown')

    Returns:
        dict with:
        - total: int
        - documents: list[dict]
    """
    storage = StorageService()
    docs = await storage.list_documents(
        subject=subject,
        topic=topic,
        format_filter=format_filter,
    )

    return {
        "status": "success",
        "total": len(docs),
        "documents": docs,
    }
