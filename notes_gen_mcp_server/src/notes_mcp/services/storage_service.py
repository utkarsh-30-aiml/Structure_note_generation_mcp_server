"""
storage_service.py — Document storage, metadata persistence and directory management.

Handles the lifecycle of generated study-notes artefacts: directory creation,
atomic file writes, metadata indexing, and format-aware document listing.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import aiofiles
import aiofiles.os

from notes_mcp.config import settings

logger = logging.getLogger(__name__)

# File-name constants used across the service
_DOCUMENT_JSON = "document.json"
_INDEX_HTML = "index.html"
_NOTES_PDF = "notes.pdf"
_NOTES_MD = "notes.md"
_DOCUMENTS_INDEX = "documents_index.json"

# Mapping from file name → human-readable format label
_FORMAT_MAP: dict[str, str] = {
    _INDEX_HTML: "html",
    _NOTES_PDF: "pdf",
    _NOTES_MD: "markdown",
}


class StorageService:
    """Manages document storage directories, file persistence and the global metadata index."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self._base_dir = (base_dir or settings.output_path).resolve()
        self._base_dir.mkdir(parents=True, exist_ok=True)
        # Simple asyncio lock to serialise access to the documents index file
        self._index_lock = asyncio.Lock()
        logger.info("StorageService initialised – base_dir=%s", self._base_dir)

    # ── Public helpers ──────────────────────────────────────────────────

    @property
    def base_dir(self) -> Path:
        return self._base_dir

    def generate_document_id(self) -> str:
        """Return a new random UUID-4 string suitable for use as a document identifier."""
        return str(uuid4())

    # ── Directory creation ──────────────────────────────────────────────

    def create_document_dir(self, document_id: str, topic: str, subject: str) -> Path:
        """Create and return the directory tree for a new document.

        Layout::

            <base_dir>/<sanitised_topic>_<document_id>/
                assets/

        Raises ``ValueError`` if the resolved path escapes *base_dir*
        (path-traversal guard).
        """
        safe_topic = self._sanitize_name(topic)
        dir_name = f"{safe_topic}_{document_id}"
        doc_dir = (self._base_dir / dir_name).resolve()

        # Path-traversal guard
        if not str(doc_dir).startswith(str(self._base_dir)):
            raise ValueError(
                f"Resolved document directory '{doc_dir}' is outside the "
                f"allowed base directory '{self._base_dir}'"
            )

        doc_dir.mkdir(parents=True, exist_ok=True)
        (doc_dir / "assets").mkdir(exist_ok=True)
        logger.debug("Created document directory: %s", doc_dir)
        return doc_dir

    # ── File persistence (atomic where practical) ───────────────────────

    async def save_document_json(self, doc_dir: Path, notes_data: dict) -> Path:
        """Persist the raw input payload as ``document.json`` using an atomic write."""
        target = (doc_dir / _DOCUMENT_JSON).resolve()
        await self._atomic_write_text(target, json.dumps(notes_data, indent=2, ensure_ascii=False))
        logger.info("Saved document JSON: %s", target)
        return target

    async def save_html(self, doc_dir: Path, html_content: str) -> Path:
        """Save rendered HTML as ``index.html``."""
        target = (doc_dir / _INDEX_HTML).resolve()
        async with aiofiles.open(target, "w", encoding="utf-8") as fh:
            await fh.write(html_content)
        logger.info("Saved HTML: %s", target)
        return target

    async def save_pdf(self, doc_dir: Path, pdf_bytes: bytes) -> Path:
        """Save rendered PDF as ``notes.pdf``."""
        target = (doc_dir / _NOTES_PDF).resolve()
        async with aiofiles.open(target, "wb") as fh:
            await fh.write(pdf_bytes)
        logger.info("Saved PDF: %s (%d bytes)", target, len(pdf_bytes))
        return target

    async def save_markdown(self, doc_dir: Path, markdown_content: str) -> Path:
        """Save rendered Markdown as ``notes.md``."""
        target = (doc_dir / _NOTES_MD).resolve()
        async with aiofiles.open(target, "w", encoding="utf-8") as fh:
            await fh.write(markdown_content)
        logger.info("Saved Markdown: %s", target)
        return target

    # ── Documents index (metadata) ──────────────────────────────────────

    async def save_document_metadata(self, document_id: str, metadata: dict) -> None:
        """Add or update a document entry in the global ``documents_index.json``."""
        async with self._index_lock:
            index = await self._read_index()
            # Ensure essential fields are present
            entry = dict(metadata)
            entry["document_id"] = document_id
            entry.setdefault("created_at", datetime.now(timezone.utc).isoformat())
            index[document_id] = entry
            await self._write_index(index)
        logger.info("Saved metadata for document %s", document_id)

    async def load_document_metadata(self, document_id: str) -> dict | None:
        """Return metadata for *document_id*, or ``None`` if not found."""
        async with self._index_lock:
            index = await self._read_index()
        return index.get(document_id)

    async def list_documents(
        self,
        subject: str = "",
        topic: str = "",
        format_filter: str = "",
    ) -> list[dict]:
        """Return all indexed documents, optionally filtered by *subject*, *topic* or *format_filter*.

        Filters are case-insensitive substring matches.  *format_filter* matches
        against the ``available_formats`` list of each entry (e.g. ``"pdf"``).
        """
        async with self._index_lock:
            index = await self._read_index()

        results: list[dict] = []
        subject_lower = subject.lower()
        topic_lower = topic.lower()
        format_lower = format_filter.lower()

        for entry in index.values():
            if subject_lower and subject_lower not in entry.get("subject", "").lower():
                continue
            if topic_lower and topic_lower not in entry.get("topic", "").lower():
                continue
            if format_lower:
                available = [f.lower() for f in entry.get("available_formats", [])]
                if format_lower not in available:
                    continue
            results.append(entry)

        return results

    # ── Document info ───────────────────────────────────────────────────

    async def get_document_info(self, document_id: str) -> dict | None:
        """Return full document info including on-disk file paths and available formats.

        Re-scans the directory so the ``available_formats`` and ``file_paths``
        fields are always up-to-date, then merges with stored metadata.
        """
        metadata = await self.load_document_metadata(document_id)
        if metadata is None:
            return None

        info = dict(metadata)

        # If we can locate the document directory, rescan it for formats
        file_paths: dict[str, str] = info.get("file_paths", {})
        # Try to resolve the doc_dir from any existing file path
        doc_dir: Path | None = None
        for path_str in file_paths.values():
            candidate = Path(path_str)
            if candidate.exists():
                doc_dir = candidate.parent
                break

        if doc_dir is None:
            # Fall back to searching base_dir for a matching directory suffix
            doc_dir = self._find_document_dir(document_id)

        if doc_dir is not None and doc_dir.is_dir():
            formats = self._detect_available_formats(doc_dir)
            refreshed_paths: dict[str, str] = {}
            for fname, fmt in _FORMAT_MAP.items():
                fp = doc_dir / fname
                if fp.exists():
                    refreshed_paths[fmt] = str(fp.resolve())
            doc_json = doc_dir / _DOCUMENT_JSON
            if doc_json.exists():
                refreshed_paths["json"] = str(doc_json.resolve())
            info["available_formats"] = formats
            info["file_paths"] = refreshed_paths

        return info

    # ── Internal helpers ────────────────────────────────────────────────

    def _sanitize_name(self, name: str) -> str:
        """Return a filesystem-safe version of *name*.

        * Strips leading/trailing whitespace.
        * Lowercases.
        * Replaces whitespace runs with a single underscore.
        * Removes characters that are not alphanumeric, hyphens, or underscores.
        * Collapses consecutive underscores.
        * Truncates to 50 characters.
        * Falls back to ``"unnamed"`` when the result would be empty.
        """
        sanitized = name.strip().lower()
        sanitized = re.sub(r"\s+", "_", sanitized)
        sanitized = re.sub(r"[^\w\-]", "", sanitized)  # keeps [a-z0-9_\-]
        sanitized = re.sub(r"_+", "_", sanitized)
        sanitized = sanitized.strip("_-")
        sanitized = sanitized[:50]
        return sanitized or "unnamed"

    def _detect_available_formats(self, doc_dir: Path) -> list[str]:
        """Return the list of output formats whose files already exist in *doc_dir*."""
        available: list[str] = []
        for fname, fmt in _FORMAT_MAP.items():
            if (doc_dir / fname).exists():
                available.append(fmt)
        return available

    def _find_document_dir(self, document_id: str) -> Path | None:
        """Locate a document directory in *base_dir* whose name ends with the document ID."""
        if not self._base_dir.is_dir():
            return None
        suffix = f"_{document_id}"
        for child in self._base_dir.iterdir():
            if child.is_dir() and child.name.endswith(suffix):
                return child
        return None

    # ── Index file I/O ──────────────────────────────────────────────────

    async def _read_index(self) -> dict[str, dict]:
        """Read and return the documents index (caller must hold ``_index_lock``)."""
        index_path = self._base_dir / _DOCUMENTS_INDEX
        if not index_path.exists():
            return {}
        try:
            async with aiofiles.open(index_path, "r", encoding="utf-8") as fh:
                raw = await fh.read()
            return json.loads(raw) if raw.strip() else {}
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Corrupted or unreadable documents index – resetting: %s", exc)
            return {}

    async def _write_index(self, index: dict[str, dict]) -> None:
        """Persist the documents index atomically (caller must hold ``_index_lock``)."""
        index_path = self._base_dir / _DOCUMENTS_INDEX
        await self._atomic_write_text(
            index_path,
            json.dumps(index, indent=2, ensure_ascii=False),
        )

    # ── Atomic write utility ────────────────────────────────────────────

    @staticmethod
    async def _atomic_write_text(target: Path, content: str) -> None:
        """Write *content* to *target* via a temporary file + replace for crash safety."""
        target_dir = target.parent
        target_dir.mkdir(parents=True, exist_ok=True)
        tmp_target = target_dir / f".tmp_{uuid4().hex}_{target.name}"
        try:
            async with aiofiles.open(tmp_target, "w", encoding="utf-8") as fh:
                await fh.write(content)
            os.replace(str(tmp_target), str(target))
        except BaseException:
            try:
                if tmp_target.exists():
                    tmp_target.unlink()
            except OSError:
                pass
            raise
