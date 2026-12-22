"""
html_renderer.py — Converts StudyNotes data models into self-contained HTML documents using Jinja2.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markdown_it import MarkdownIt

from notes_mcp.schemas.study_notes import NoteSection, StudyNotes

logger = logging.getLogger(__name__)


def strip_heading_number(heading: str) -> str:
    """Remove an existing numeric prefix before renderer-generated numbering."""
    return re.sub(r"^\s*\d+(?:\.\d+)*\.?\s+", "", heading).strip()


class HTMLRenderer:
    """Renders StudyNotes objects into structured HTML documents."""

    def __init__(self, templates_dir: Path | None = None, static_dir: Path | None = None) -> None:
        base_pkg = Path(__file__).resolve().parent.parent
        self.templates_dir = templates_dir or (base_pkg / "templates")
        self.static_dir = static_dir or (base_pkg / "static")

        self.jinja_env = Environment(
            loader=FileSystemLoader(str(self.templates_dir)),
            autoescape=select_autoescape(["html", "xml"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.jinja_env.filters["strip_heading_number"] = strip_heading_number

        # Cache CSS content
        self._css_cache: str | None = None

    def _load_css(self) -> str:
        """Load CSS styles from the static directory."""
        if self._css_cache is None:
            css_path = self.static_dir / "css" / "styles.css"
            if css_path.exists():
                self._css_cache = css_path.read_text(encoding="utf-8")
            else:
                logger.warning("CSS file not found at %s", css_path)
                self._css_cache = ""
        return self._css_cache

    def _build_toc(self, sections: list[NoteSection], prefix: str = "") -> list[dict[str, Any]]:
        """Recursively build a Table of Contents tree."""
        toc_items = []
        for idx, sec in enumerate(sections, start=1):
            current_prefix = f"{prefix}{idx}."
            anchor = f"sec-{current_prefix.replace('.', '-')}"
            item = {
                "title": f"{current_prefix} {strip_heading_number(sec.heading)}",
                "anchor": anchor,
                "children": self._build_toc(sec.subsections, current_prefix) if sec.subsections else [],
            }
            toc_items.append(item)
        return toc_items

    def _apply_image_map(self, notes: StudyNotes, image_map: dict[str, str]) -> None:
        """
        Recursively attach `local_src` attribute or override to ImageBlock objects.
        """
        def process_section(sec: NoteSection):
            for img in sec.images:
                if img.image_url in image_map:
                    # set attribute dynamically or dictionary item
                    setattr(img, "local_src", image_map[img.image_url])
            for sub in sec.subsections:
                process_section(sub)

        for s in notes.sections:
            process_section(s)

    def render(self, notes: StudyNotes, image_map: dict[str, str] | None = None) -> str:
        """
        Render a StudyNotes instance into a complete HTML string.
        """
        if image_map:
            self._apply_image_map(notes, image_map)

        css_content = self._load_css()
        toc = self._build_toc(notes.sections)

        original_markdown = ""
        if isinstance(notes.metadata, dict):
            original_markdown = notes.metadata.get("original_markdown", "")

        if not isinstance(original_markdown, str):
            original_markdown = ""

        markdown_renderer = MarkdownIt("commonmark", {"html": False}).enable("table")
        original_markdown_html = (
            markdown_renderer.render(original_markdown)
            if original_markdown.strip()
            else ""
        )

        template = self.jinja_env.get_template("study_notes.html")
        html_output = template.render(
            notes=notes,
            toc=toc,
            embedded_css=css_content,
            original_markdown_html=original_markdown_html,
        )

        return html_output


