"""
test_service.py — Unit tests for LearningProgressService.
"""

from pathlib import Path
import pytest

from notes_mcp.progress.repository import ProgressRepository
from notes_mcp.progress.schemas import ProgressStatus, UpdateProgressRequest
from notes_mcp.progress.service import LearningProgressService
from notes_mcp.services.storage_service import StorageService
from notes_mcp.tools.render import render_study_notes


def test_completion_percentage_calculation():
    # 0 completed out of 10
    assert LearningProgressService.calculate_completion_percentage(0, 10) == 0.0
    # 5 completed out of 10
    assert LearningProgressService.calculate_completion_percentage(5, 10) == 50.0
    # 1 completed out of 3
    assert LearningProgressService.calculate_completion_percentage(1, 3) == 33.33
    # 0 total
    assert LearningProgressService.calculate_completion_percentage(0, 0) == 0.0


@pytest.mark.asyncio
async def test_service_lifecycle_and_validation(sample_notes_data: dict, temp_output_dir: Path):
    storage = StorageService()
    repo = ProgressRepository()
    service = LearningProgressService(repository=repo, storage_service=storage)

    # 1. Render a document to establish files
    render_res = await render_study_notes(sample_notes_data)
    assert render_res["status"] == "success"
    doc_id = render_res["document_id"]

    # 2. Initialize progress
    init_res = await service.initialize_progress(user_id="user_test_1", document_id=doc_id)
    assert init_res.status == "success"
    assert init_res.total_subtopics > 0
    assert init_res.completed_count == 0
    assert init_res.completion_percentage == 0.0

    # 3. Update valid subtopic
    first_sub = init_res.checkpoints[0]
    update_req = UpdateProgressRequest(
        user_id="user_test_1",
        document_id=doc_id,
        subtopic_id=first_sub.subtopic_id,
        status="complete",
        revision_note="Mastered successfully",
    )
    up_cp = await service.update_subtopic_progress(update_req)
    assert up_cp.status == ProgressStatus.COMPLETE
    assert up_cp.revision_note == "Mastered successfully"

    # 4. Fetch document progress
    doc_prog = await service.get_document_progress("user_test_1", doc_id)
    assert doc_prog.completed_count == 1
    assert doc_prog.completion_percentage > 0.0

    # 5. Partial update does not increase completion percentage
    if len(init_res.checkpoints) > 1:
        second_sub = init_res.checkpoints[1]
        await service.update_subtopic_progress(
            UpdateProgressRequest(
                user_id="user_test_1",
                document_id=doc_id,
                subtopic_id=second_sub.subtopic_id,
                status="partial",
            )
        )
        doc_prog2 = await service.get_document_progress("user_test_1", doc_id)
        assert doc_prog2.completed_count == 1
        assert doc_prog2.partial_count == 1
        assert doc_prog2.completion_percentage == doc_prog.completion_percentage

    # 6. Reject unknown subtopic
    with pytest.raises(ValueError, match="Unknown subtopic_id"):
        await service.update_subtopic_progress(
            UpdateProgressRequest(
                user_id="user_test_1",
                document_id=doc_id,
                subtopic_id="non_existent_subtopic_xyz",
                status="complete",
            )
        )

    # 7. Reject non-existent document
    with pytest.raises(ValueError, match="not found"):
        await service.initialize_progress(user_id="user_test_1", document_id="non-existent-doc-uuid")

    # 8. Student summary
    summary = await service.get_student_summary("user_test_1")
    assert summary.total_subjects >= 1
    assert summary.total_topics >= 1
    assert summary.completed_subtopics == 1
    assert len(summary.topics_requiring_revision) >= 1

@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("latest_status", "older_status", "expected_partial", "expected_revision_topics"),
    [
        ("complete", "partial", 0, 0),
        ("partial", "complete", 1, 1),
    ],
)
async def test_student_summary_uses_latest_checkpoint_across_document_versions(
    latest_status,
    older_status,
    expected_partial,
    expected_revision_topics,
):
    class FakeRepository:
        async def get_student_all_progress(self, user_id):
            # Repository returns newest records first.
            return [
                {
                    "document_id": "new-document",
                    "subtopic_id": "stable-subtopic-id",
                    "subtopic_title": "FCFS Scheduling",
                    "subject": "OS",
                    "topic": "CPU Scheduling",
                    "status": latest_status,
                    "updated_at": "2026-12-10T12:00:00+00:00",
                    "revision_note": "",
                },
                {
                    "document_id": "old-document",
                    "subtopic_id": "stable-subtopic-id",
                    "subtopic_title": "FCFS Scheduling",
                    "subject": "OS",
                    "topic": "CPU Scheduling",
                    "status": older_status,
                    "updated_at": "2026-12-09T12:00:00+00:00",
                    "revision_note": "",
                },
            ]

    service = LearningProgressService(repository=FakeRepository())
    summary = await service.get_student_summary("user_test_versions")

    assert summary.total_subtopics == 1
    assert summary.completed_subtopics == (1 if latest_status == "complete" else 0)
    assert summary.partially_understood_subtopics == expected_partial
    assert len(summary.topics_requiring_revision) == expected_revision_topics

    if expected_revision_topics:
        assert summary.topics_requiring_revision[0]["partial_count"] == 1
