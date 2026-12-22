"""
test_schemas.py — Tests for progress models and validation.
"""

import pytest
from pydantic import ValidationError

from notes_mcp.progress.schemas import (
    Checkpoint,
    DocumentProgressResponse,
    InitializeProgressRequest,
    ProgressStatus,
    StudentSummaryResponse,
    TopicProgressResponse,
    UpdateProgressRequest,
)


def test_progress_status_enum():
    assert ProgressStatus.ZERO.value == "zero"
    assert ProgressStatus.PARTIAL.value == "partial"
    assert ProgressStatus.COMPLETE.value == "complete"


def test_update_progress_request_valid():
    req = UpdateProgressRequest(
        user_id="user_123",
        document_id="doc_abc",
        subtopic_id="sub_001",
        status="complete",
        revision_note="Understood well",
    )
    assert req.status == ProgressStatus.COMPLETE
    assert req.user_id == "user_123"
    assert req.revision_note == "Understood well"


def test_update_progress_request_case_insensitive():
    req = UpdateProgressRequest(
        user_id="user_123",
        document_id="doc_abc",
        subtopic_id="sub_001",
        status="PARTIAL",
    )
    assert req.status == ProgressStatus.PARTIAL


def test_update_progress_request_invalid_status():
    with pytest.raises(ValidationError):
        UpdateProgressRequest(
            user_id="user_123",
            document_id="doc_abc",
            subtopic_id="sub_001",
            status="mastered_invalid",
        )


def test_update_progress_request_empty_fields():
    with pytest.raises(ValidationError):
        UpdateProgressRequest(
            user_id="",
            document_id="doc_abc",
            subtopic_id="sub_001",
            status="complete",
        )


def test_checkpoint_model():
    cp = Checkpoint(
        subtopic_id="sub_1",
        subtopic_title="Paging Overview",
        status=ProgressStatus.PARTIAL,
        revision_note="Review EMAT formula",
    )
    assert cp.subtopic_id == "sub_1"
    assert cp.status == ProgressStatus.PARTIAL
    assert cp.revision_note == "Review EMAT formula"
