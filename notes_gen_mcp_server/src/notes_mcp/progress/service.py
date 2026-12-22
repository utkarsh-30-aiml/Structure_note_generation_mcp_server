"""
service.py — Business logic and orchestration for Learning Progress.

Coordinates document inspection, deterministic ID generation, validation,
and metric aggregation.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

from notes_mcp.progress.identifiers import extract_meaningful_subtopics
from notes_mcp.progress.repository import ProgressRepository
from notes_mcp.progress.schemas import (
    Checkpoint,
    DocumentProgressResponse,
    ProgressStatus,
    StudentSummaryResponse,
    TopicProgressResponse,
    UpdateProgressRequest,
)
from notes_mcp.services.storage_service import StorageService

logger = logging.getLogger(__name__)


class LearningProgressService:
    """Service orchestrating learning progress lifecycle and calculations."""

    def __init__(
        self,
        repository: Optional[ProgressRepository] = None,
        storage_service: Optional[StorageService] = None,
    ) -> None:
        self.repo = repository or ProgressRepository()
        self.storage = storage_service or StorageService()

    async def _load_document_data(self, document_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
        """
        Load document metadata and document.json content.
        Raises ValueError if document does not exist.
        """
        meta = await self.storage.load_document_metadata(document_id)
        if not meta:
            raise ValueError(f"Document ID '{document_id}' not found.")

        # Locate document.json
        doc_dir_str = meta.get("file_paths", {}).get("html")
        if doc_dir_str:
            doc_dir = Path(doc_dir_str).parent
        else:
            # Fallback search by topic
            safe_topic = self.storage._sanitize_name(meta.get("topic", ""))
            doc_dir = self.storage.base_dir / f"{safe_topic}_{document_id}"

        doc_json_file = doc_dir / "document.json"
        if not doc_json_file.exists():
            raise ValueError(f"document.json not found for document ID '{document_id}'")

        try:
            notes_data = json.loads(doc_json_file.read_text(encoding="utf-8"))
        except Exception as e:
            raise ValueError(f"Failed to read document data: {e}")

        return meta, notes_data

    @staticmethod
    def calculate_completion_percentage(completed: int, total: int) -> float:
        """
        Authoritative completion percentage calculation:
        (Completed Subtopics / Total Subtopics) * 100
        Partial subtopics do not count as completed.
        """
        if total <= 0:
            return 0.0
        return round((completed / total) * 100.0, 2)

    async def initialize_progress(
        self,
        user_id: str,
        document_id: str,
    ) -> DocumentProgressResponse:
        """
        Initialize learning progress checkpoints for a document idempotently.
        Preserves existing student progress if already initialized.
        """
        meta, notes_data = await self._load_document_data(document_id)
        subtopics = extract_meaningful_subtopics(notes_data)

        subject = notes_data.get("subject", meta.get("subject", ""))
        topic = notes_data.get("topic", meta.get("topic", ""))

        # Idempotent database insertion
        await self.repo.initialize_checkpoints(
            user_id=user_id,
            document_id=document_id,
            subject=subject,
            topic=topic,
            subtopics=subtopics,
        )

        return await self.get_document_progress(user_id=user_id, document_id=document_id)

    async def update_subtopic_progress(
        self,
        request: UpdateProgressRequest,
    ) -> Checkpoint:
        """
        Update progress status and revision note for a specific subtopic.
        Rejects unknown documents and unknown subtopics.
        """
        # Validate document existence and subtopic validity
        meta, notes_data = await self._load_document_data(request.document_id)
        subtopics = extract_meaningful_subtopics(notes_data)
        valid_sub_map = {s["subtopic_id"]: s for s in subtopics}

        if request.subtopic_id not in valid_sub_map:
            raise ValueError(
                f"Unknown subtopic_id '{request.subtopic_id}' for document '{request.document_id}'"
            )

        sub_info = valid_sub_map[request.subtopic_id]

        updated = await self.repo.update_subtopic_progress(
            user_id=request.user_id,
            document_id=request.document_id,
            subtopic_id=request.subtopic_id,
            status=request.status.value,
            revision_note=request.revision_note,
            subject=sub_info["subject"],
            topic=sub_info["topic"],
            subtopic_title=sub_info["subtopic_title"],
        )

        if not updated:
            raise RuntimeError("Failed to persist subtopic progress update.")

        return Checkpoint.model_validate(updated)

    async def get_document_progress(
        self,
        user_id: str,
        document_id: str,
    ) -> DocumentProgressResponse:
        """Retrieve progress checkpoints and metrics for a student and document."""
        meta, notes_data = await self._load_document_data(document_id)
        checkpoints_raw = await self.repo.get_document_checkpoints(user_id, document_id)

        # If not yet initialized in DB, auto-initialize
        if not checkpoints_raw:
            subtopics = extract_meaningful_subtopics(notes_data)
            subject = notes_data.get("subject", meta.get("subject", ""))
            topic = notes_data.get("topic", meta.get("topic", ""))
            checkpoints_raw = await self.repo.initialize_checkpoints(
                user_id=user_id,
                document_id=document_id,
                subject=subject,
                topic=topic,
                subtopics=subtopics,
            )

        checkpoints = [Checkpoint.model_validate(c) for c in checkpoints_raw]
        total = len(checkpoints)
        completed = sum(1 for c in checkpoints if c.status == ProgressStatus.COMPLETE)
        partial = sum(1 for c in checkpoints if c.status == ProgressStatus.PARTIAL)
        zero = sum(1 for c in checkpoints if c.status == ProgressStatus.ZERO)
        percentage = self.calculate_completion_percentage(completed, total)

        return DocumentProgressResponse(
            status="success",
            user_id=user_id,
            document_id=document_id,
            subject=notes_data.get("subject", ""),
            topic=notes_data.get("topic", ""),
            checkpoints=checkpoints,
            total_subtopics=total,
            completed_count=completed,
            partial_count=partial,
            zero_count=zero,
            completion_percentage=percentage,
        )

    async def get_topic_progress(
        self,
        user_id: str,
        subject: str,
        topic: str,
    ) -> TopicProgressResponse:
        """
        Aggregate progress across a student's documents for a given subject & topic.
        Deduplicates logical subtopics across document versions using subtopic_id.
        """
        rows = await self.repo.get_topic_progress(user_id=user_id, subject=subject, topic=topic)

        # Group by subtopic_id to avoid double-counting across regenerated versions
        deduped: dict[str, dict[str, Any]] = {}
        doc_ids: set[str] = set()

        for r in rows:
            sid = r["subtopic_id"]
            doc_ids.add(r["document_id"])
            if sid not in deduped:
                deduped[sid] = r

        total = len(deduped)
        completed = sum(1 for r in deduped.values() if r["status"] == ProgressStatus.COMPLETE.value)
        partial = sum(1 for r in deduped.values() if r["status"] == ProgressStatus.PARTIAL.value)
        zero = sum(1 for r in deduped.values() if r["status"] == ProgressStatus.ZERO.value)
        percentage = self.calculate_completion_percentage(completed, total)

        documents_info = [{"document_id": d} for d in sorted(list(doc_ids))]

        return TopicProgressResponse(
            status="success",
            user_id=user_id,
            subject=subject,
            topic=topic,
            total_subtopics=total,
            completed_count=completed,
            partial_count=partial,
            zero_count=zero,
            completion_percentage=percentage,
            documents=documents_info,
        )

    async def get_student_summary(
        self,
        user_id: str,
    ) -> StudentSummaryResponse:
        """
        Generate an overall learning summary using the latest checkpoint
        status for each logical subtopic across all document versions.
        """
        rows = await self.repo.get_student_all_progress(user_id=user_id)

        # Repository results are newest-first. Keep only the newest record
        # for each logical subtopic within its subject and topic.
        deduped: dict[tuple[str, str, str], dict[str, Any]] = {}

        for row in rows:
            subject = str(row["subject"])
            topic = str(row["topic"])
            subtopic_id = str(row["subtopic_id"])
            key = (subject.casefold(), topic.casefold(), subtopic_id)

            existing = deduped.get(key)
            if existing is None or row["updated_at"] > existing["updated_at"]:
                deduped[key] = row

        subjects: set[str] = set()
        topics_map: dict[tuple[str, str], dict[str, Any]] = {}

        # Build every metric from the latest records only.
        for row in deduped.values():
            subject = str(row["subject"])
            topic = str(row["topic"])
            subjects.add(subject)

            topic_key = (subject.casefold(), topic.casefold())
            if topic_key not in topics_map:
                topics_map[topic_key] = {
                    "subject": subject,
                    "topic": topic,
                    "last_updated": row["updated_at"],
                    "subtopics": {},
                }

            topic_data = topics_map[topic_key]
            topic_data["subtopics"][str(row["subtopic_id"])] = row["status"]

            if row["updated_at"] > topic_data["last_updated"]:
                topic_data["last_updated"] = row["updated_at"]

        total = len(deduped)
        completed = sum(
            1 for row in deduped.values()
            if row["status"] == ProgressStatus.COMPLETE.value
        )
        partial = sum(
            1 for row in deduped.values()
            if row["status"] == ProgressStatus.PARTIAL.value
        )
        zero = sum(
            1 for row in deduped.values()
            if row["status"] == ProgressStatus.ZERO.value
        )
        syllabus_coverage = self.calculate_completion_percentage(completed, total)

        recent = sorted(
            [
                {
                    "subject": value["subject"],
                    "topic": value["topic"],
                    "last_updated": value["last_updated"],
                }
                for value in topics_map.values()
            ],
            key=lambda item: item["last_updated"],
            reverse=True,
        )[:5]

        requiring_revision = []
        for value in topics_map.values():
            partial_count = sum(
                1 for status in value["subtopics"].values()
                if status == ProgressStatus.PARTIAL.value
            )
            if partial_count:
                requiring_revision.append({
                    "subject": value["subject"],
                    "topic": value["topic"],
                    "partial_count": partial_count,
                })

        return StudentSummaryResponse(
            status="success",
            user_id=user_id,
            total_subjects=len(subjects),
            total_topics=len(topics_map),
            total_subtopics=total,
            completed_subtopics=completed,
            partially_understood_subtopics=partial,
            zero_progress_subtopics=zero,
            overall_syllabus_coverage=syllabus_coverage,
            recently_updated_topics=recent,
            topics_requiring_revision=requiring_revision,
        )
