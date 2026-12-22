"""
notes_mcp.progress — Learning Progress Tracking Extension.
"""

from notes_mcp.progress.identifiers import extract_meaningful_subtopics, generate_subtopic_id
from notes_mcp.progress.repository import ProgressRepository
from notes_mcp.progress.schemas import (
    Checkpoint,
    DocumentProgressResponse,
    ProgressStatus,
    StudentSummaryResponse,
    TopicProgressResponse,
)
from notes_mcp.progress.service import LearningProgressService
from notes_mcp.progress.tools import register_progress_tools

__all__ = [
    "extract_meaningful_subtopics",
    "generate_subtopic_id",
    "ProgressRepository",
    "ProgressStatus",
    "Checkpoint",
    "DocumentProgressResponse",
    "TopicProgressResponse",
    "StudentSummaryResponse",
    "LearningProgressService",
    "register_progress_tools",
]
