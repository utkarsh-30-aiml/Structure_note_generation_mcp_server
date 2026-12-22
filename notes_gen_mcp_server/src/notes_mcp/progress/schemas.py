"""
schemas.py — Pydantic models for Learning Progress Checkpoints.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator


class ProgressStatus(str, Enum):
    ZERO = "zero"
    PARTIAL = "partial"
    COMPLETE = "complete"


class Checkpoint(BaseModel):
    """Represents a learning checkpoint for a single subtopic."""
    model_config = ConfigDict(from_attributes=True)

    subtopic_id: str = Field(..., description="Stable unique identifier for the subtopic")
    subtopic_title: str = Field(..., description="Human-readable title of the subtopic")
    status: ProgressStatus = Field(default=ProgressStatus.ZERO, description="Student learning status (zero, partial, complete)")
    updated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat(), description="ISO-8601 timestamp of last status update")
    revision_note: str = Field(default="", description="Optional student note for revision")


class InitializeProgressRequest(BaseModel):
    """Input payload for initializing learning progress on a document."""
    user_id: str = Field(..., min_length=1, description="Unique student user identifier")
    document_id: str = Field(..., min_length=1, description="Document UUID to initialize progress for")


class UpdateProgressRequest(BaseModel):
    """Input payload for updating subtopic progress."""
    user_id: str = Field(..., min_length=1, description="Unique student user identifier")
    document_id: str = Field(..., min_length=1, description="Document UUID")
    subtopic_id: str = Field(..., min_length=1, description="Target subtopic ID")
    status: ProgressStatus = Field(..., description="New learning status")
    revision_note: str = Field(default="", description="Optional student note")

    @field_validator("status", mode="before")
    @classmethod
    def validate_status_string(cls, v: Any) -> Any:
        if isinstance(v, str):
            v_clean = v.strip().lower()
            valid_vals = {s.value for s in ProgressStatus}
            if v_clean not in valid_vals:
                raise ValueError(f"Invalid progress status '{v}'. Must be one of: {sorted(list(valid_vals))}")
            return ProgressStatus(v_clean)
        return v


class DocumentProgressResponse(BaseModel):
    """Response containing checkpoints and metrics for a document."""
    status: str = "success"
    user_id: str
    document_id: str
    subject: str = ""
    topic: str = ""
    checkpoints: list[Checkpoint] = Field(default_factory=list)
    total_subtopics: int = 0
    completed_count: int = 0
    partial_count: int = 0
    zero_count: int = 0
    completion_percentage: float = 0.0


class TopicProgressResponse(BaseModel):
    """Aggregated progress across documents for a specific subject and topic."""
    status: str = "success"
    user_id: str
    subject: str
    topic: str
    total_subtopics: int = 0
    completed_count: int = 0
    partial_count: int = 0
    zero_count: int = 0
    completion_percentage: float = 0.0
    documents: list[dict[str, Any]] = Field(default_factory=list)


class StudentSummaryResponse(BaseModel):
    """Overall learning summary and syllabus coverage for a student."""
    status: str = "success"
    user_id: str
    total_subjects: int = 0
    total_topics: int = 0
    total_subtopics: int = 0
    completed_subtopics: int = 0
    partially_understood_subtopics: int = 0
    zero_progress_subtopics: int = 0
    overall_syllabus_coverage: float = 0.0
    recently_updated_topics: list[dict[str, Any]] = Field(default_factory=list)
    topics_requiring_revision: list[dict[str, Any]] = Field(default_factory=list)
