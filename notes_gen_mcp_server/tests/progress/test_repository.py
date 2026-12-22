"""
test_repository.py — Unit tests for ProgressRepository.
"""

from pathlib import Path
import pytest

from notes_mcp.progress.repository import ProgressRepository


@pytest.mark.asyncio
async def test_repository_lifecycle(tmp_path: Path):
    db_file = str(tmp_path / "test_progress.db")
    repo = ProgressRepository(sqlite_path=db_file)

    subtopics = [
        {"subtopic_id": "sub_1", "subtopic_title": "Topic Intro"},
        {"subtopic_id": "sub_2", "subtopic_title": "Formula Derivation"},
    ]

    # 1. Initialize
    init_res = await repo.initialize_checkpoints(
        user_id="student_1",
        document_id="doc_100",
        subject="OS",
        topic="Paging",
        subtopics=subtopics,
    )
    assert len(init_res) == 2
    assert all(c["status"] == "zero" for c in init_res)

    # 2. Update subtopic 1 -> partial
    up_res = await repo.update_subtopic_progress(
        user_id="student_1",
        document_id="doc_100",
        subtopic_id="sub_1",
        status="partial",
        revision_note="Need to re-read",
    )
    assert up_res["status"] == "partial"
    assert up_res["revision_note"] == "Need to re-read"

    # 3. Repeated initialization must preserve existing progress
    init_res2 = await repo.initialize_checkpoints(
        user_id="student_1",
        document_id="doc_100",
        subject="OS",
        topic="Paging",
        subtopics=subtopics,
    )
    sub1 = next(c for c in init_res2 if c["subtopic_id"] == "sub_1")
    assert sub1["status"] == "partial"
    assert sub1["revision_note"] == "Need to re-read"

    # 4. Update to complete
    up_comp = await repo.update_subtopic_progress(
        user_id="student_1",
        document_id="doc_100",
        subtopic_id="sub_1",
        status="complete",
    )
    assert up_comp["status"] == "complete"

    # 5. Student data isolation
    student2_checkpoints = await repo.get_document_checkpoints("student_2", "doc_100")
    assert len(student2_checkpoints) == 0

    # 6. Database persistence after reopening database file
    repo_reopened = ProgressRepository(sqlite_path=db_file)
    reopened_checkpoints = await repo_reopened.get_document_checkpoints("student_1", "doc_100")
    assert len(reopened_checkpoints) == 2
    sub1_reopened = next(c for c in reopened_checkpoints if c["subtopic_id"] == "sub_1")
    assert sub1_reopened["status"] == "complete"
