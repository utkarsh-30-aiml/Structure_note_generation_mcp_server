"""
render.py — Tool 2: Converts validated StudyNotes JSON into a professionally formatted HTML document.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from notes_mcp.schemas.study_notes import ImageBlock, NoteSection, StudyNotes
from notes_mcp.services.html_renderer import HTMLRenderer
from notes_mcp.services.image_processor import ImageProcessor
from notes_mcp.services.storage_service import StorageService

logger = logging.getLogger(__name__)


async def render_study_notes(notes_data: dict[str, Any]) -> dict[str, Any]:
    """
    Convert validated StudyNotes JSON into an HTML document.

    Steps:
    1. Parse and validate the notes_data into StudyNotes.
    2. Create an isolated storage folder for this document ID.
    3. Download and process any images into doc_dir/assets with SSRF guards.
    4. Render the HTML document via Jinja2.
    5. Save document.json and index.html atomically.
    6. Update metadata index.

    Returns:
        dict with:
        - status: "success" | "error"
        - document_id: str
        - html_path: str (absolute)
        - warnings: list[str]
    """
    warnings: list[str] = []

    # 1. Parse StudyNotes
    try:
        notes = StudyNotes.model_validate(notes_data)
    except ValidationError as e:
        logger.error("Validation error in render_study_notes: %s", e)
        return {
            "status": "error",
            "document_id": "",
            "html_path": "",
            "error": f"Invalid StudyNotes schema: {e}",
            "warnings": [f"{err['loc']}: {err['msg']}" for err in e.errors()],
        }

    storage = StorageService()
    doc_id = storage.generate_document_id()

    try:
        doc_dir = storage.create_document_dir(doc_id, topic=notes.topic, subject=notes.subject)
    except Exception as exc:
        return {
            "status": "error",
            "document_id": doc_id,
            "html_path": "",
            "error": f"Failed to create document storage directory: {exc}",
            "warnings": warnings,
        }

    # 2. Collect and process images
    assets_dir = doc_dir / "assets"
    image_processor = ImageProcessor(assets_dir=assets_dir)

    all_images: list[ImageBlock] = []

    def gather_images(sec: NoteSection):
        all_images.extend(sec.images)
        for sub in sec.subsections:
            gather_images(sub)

    for s in notes.sections:
        gather_images(s)

    image_map: dict[str, str] = {}
    if all_images:
        try:
            image_map = await image_processor.process_images(all_images)
        except Exception as exc:
            warnings.append(f"Image processing encountered error: {exc}")

    # 3. Render HTML
    html_renderer = HTMLRenderer()
    try:
        html_content = html_renderer.render(notes, image_map=image_map)
    except Exception as exc:
        logger.error("HTML template rendering failed: %s", exc, exc_info=True)
        return {
            "status": "error",
            "document_id": doc_id,
            "html_path": "",
            "error": f"HTML template rendering failed: {exc}",
            "warnings": warnings,
        }

    # 4. Save documents atomically
    try:
        raw_dict = notes.model_dump(mode="json")
        await storage.save_document_json(doc_dir, raw_dict)

        # Isolated HTML post-processing extension point for Learning Checkpoints
        try:
            from notes_mcp.progress.html_enhancer import enhance_html_with_checkpoints
            html_content = enhance_html_with_checkpoints(html_content, raw_dict, doc_id)
        except Exception as exc:
            logger.warning("Learning checkpoints HTML enhancement skipped: %s", exc)

        saved_html_path = await storage.save_html(doc_dir, html_content)
    except Exception as exc:
        return {
            "status": "error",
            "document_id": doc_id,
            "html_path": "",
            "error": f"Failed saving rendered files to disk: {exc}",
            "warnings": warnings,
        }

    # 5. Record metadata
    meta_record = {
        "title": notes.title,
        "subject": notes.subject,
        "topic": notes.topic,
        "description": notes.description,
        "doc_dir": str(doc_dir.resolve()),
        "extra_metadata": notes.metadata,
    }
    await storage.save_document_metadata(doc_id, meta_record)

    logger.info("Successfully rendered study notes: doc_id=%s, html=%s", doc_id, saved_html_path)

    return {
        "status": "success",
        "document_id": doc_id,
        "html_path": str(saved_html_path.resolve()),
        "warnings": warnings,
    }
