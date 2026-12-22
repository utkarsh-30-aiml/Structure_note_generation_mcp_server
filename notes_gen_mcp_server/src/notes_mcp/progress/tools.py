"""
tools.py — FastMCP tool definitions for Learning Progress Checkpoints.

Implements the 5 required tools without modifying any existing MCP tool logic.
"""

from __future__ import annotations

import logging
from typing import Any

from fastmcp import FastMCP

from notes_mcp.progress.schemas import (
    InitializeProgressRequest,
    UpdateProgressRequest,
)
from notes_mcp.progress.service import LearningProgressService

logger = logging.getLogger(__name__)

# Default singleton service instance for MCP tools
_progress_service: LearningProgressService | None = None


def get_progress_service() -> LearningProgressService:
    global _progress_service
    if _progress_service is None:
        _progress_service = LearningProgressService()
    return _progress_service


def set_progress_service(service: LearningProgressService) -> None:
    global _progress_service
    _progress_service = service


async def initialize_learning_progress(
    user_id: str,
    document_id: str,
) -> dict[str, Any]:
    """
    Initialize learning checkpoints for a notes document idempotently.

    Args:
        user_id: Unique identifier of the student.
        document_id: UUID of the notes document.

    Returns:
        Structured response with checkpoints, counts, and completion percentage.
    """
    try:
        service = get_progress_service()
        req = InitializeProgressRequest(user_id=user_id.strip(), document_id=document_id.strip())
        res = await service.initialize_progress(user_id=req.user_id, document_id=req.document_id)
        return res.model_dump(mode="json")
    except Exception as e:
        logger.error("Failed to initialize learning progress: %s", e)
        return {
            "status": "error",
            "user_id": user_id,
            "document_id": document_id,
            "error": str(e),
        }


async def update_subtopic_progress(
    user_id: str,
    document_id: str,
    subtopic_id: str,
    status: str,
    revision_note: str = "",
) -> dict[str, Any]:
    """
    Update learning progress status for a specific subtopic.

    Args:
        user_id: Unique identifier of the student.
        document_id: UUID of the notes document.
        subtopic_id: Identifier of the conceptual subtopic.
        status: Learning status ('zero', 'partial', 'complete').
        revision_note: Optional note for revision.

    Returns:
        Updated checkpoint record or error.
    """
    try:
        service = get_progress_service()
        req = UpdateProgressRequest(
            user_id=user_id.strip(),
            document_id=document_id.strip(),
            subtopic_id=subtopic_id.strip(),
            status=status,
            revision_note=revision_note.strip() if revision_note else "",
        )
        res = await service.update_subtopic_progress(req)
        return {
            "status": "success",
            "user_id": user_id,
            "document_id": document_id,
            "checkpoint": res.model_dump(mode="json"),
        }
    except Exception as e:
        logger.error("Failed to update subtopic progress: %s", e)
        return {
            "status": "error",
            "user_id": user_id,
            "document_id": document_id,
            "subtopic_id": subtopic_id,
            "error": str(e),
        }


async def get_learning_progress(
    user_id: str,
    document_id: str,
) -> dict[str, Any]:
    """
    Retrieve current learning progress checkpoints and metrics for a document.

    Args:
        user_id: Unique identifier of the student.
        document_id: UUID of the notes document.

    Returns:
        Checkpoints, subtopic statuses, counts, and completion percentage.
    """
    try:
        service = get_progress_service()
        res = await service.get_document_progress(user_id=user_id.strip(), document_id=document_id.strip())
        return res.model_dump(mode="json")
    except Exception as e:
        logger.error("Failed to get learning progress: %s", e)
        return {
            "status": "error",
            "user_id": user_id,
            "document_id": document_id,
            "error": str(e),
        }


async def get_topic_progress(
    user_id: str,
    subject: str,
    topic: str,
) -> dict[str, Any]:
    """
    Retrieve aggregated progress across the student's relevant documents for a subject and topic.

    Args:
        user_id: Unique identifier of the student.
        subject: Academic subject (e.g. 'Operating Systems').
        topic: Specific topic (e.g. 'Paging').

    Returns:
        Aggregated progress metrics and associated document IDs.
    """
    try:
        service = get_progress_service()
        res = await service.get_topic_progress(
            user_id=user_id.strip(),
            subject=subject.strip(),
            topic=topic.strip(),
        )
        return res.model_dump(mode="json")
    except Exception as e:
        logger.error("Failed to get topic progress: %s", e)
        return {
            "status": "error",
            "user_id": user_id,
            "subject": subject,
            "topic": topic,
            "error": str(e),
        }


async def get_student_learning_summary(
    user_id: str,
) -> dict[str, Any]:
    """
    Retrieve overall learning summary, syllabus coverage, and revision needs for a student.

    Args:
        user_id: Unique identifier of the student.

    Returns:
        Total subjects, topics, subtopics, status counts, syllabus coverage %,
        recently updated topics, and topics requiring revision.
    """
    try:
        service = get_progress_service()
        res = await service.get_student_summary(user_id=user_id.strip())
        return res.model_dump(mode="json")
    except Exception as e:
        logger.error("Failed to get student learning summary: %s", e)
        return {
            "status": "error",
            "user_id": user_id,
            "error": str(e),
        }


def register_progress_tools(mcp: FastMCP) -> None:
    """Register all 5 progress tracking tools with a FastMCP instance."""
    mcp.tool()(initialize_learning_progress)
    mcp.tool()(update_subtopic_progress)
    mcp.tool()(get_learning_progress)
    mcp.tool()(get_topic_progress)
    mcp.tool()(get_student_learning_summary)
