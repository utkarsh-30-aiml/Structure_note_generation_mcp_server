"""
diagram_renderer.py — Validates and renders Mermaid diagrams to HTML fragments.

Diagrams are emitted as ``<div class="mermaid">`` blocks for client-side
rendering by Mermaid.js.  The renderer also sanitizes user-supplied Mermaid
code to strip potentially dangerous HTML / script content.
"""

from __future__ import annotations

import html
import logging
import re

from notes_mcp.schemas import Diagram

logger = logging.getLogger(__name__)

# Mermaid diagram type declarations that we recognise as valid openers.
_VALID_DIAGRAM_TYPES: set[str] = {
    "graph",
    "flowchart",
    "sequencediagram",
    "classdiagram",
    "statediagram",
    "statediagram-v2",
    "erdiagram",
    "gantt",
    "pie",
    "journey",
    "gitgraph",
    "mindmap",
    "timeline",
    "sankey-beta",
    "xychart-beta",
    "block-beta",
    "packet-beta",
    "kanban",
    "architecture-beta",
    "c4context",
    "c4container",
    "c4component",
    "c4deployment",
    "c4dynamic",
    "requirement",
    "requirementdiagram",
    "zenuml",
    "quadrantchart",
}

# Patterns used by sanitize_mermaid to strip dangerous content.
_SCRIPT_TAG_RE = re.compile(r"<\s*script[^>]*>.*?<\s*/\s*script\s*>", re.IGNORECASE | re.DOTALL)
_STYLE_TAG_RE = re.compile(r"<\s*style[^>]*>.*?<\s*/\s*style\s*>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE = re.compile(r"<\s*/?\s*(?:script|iframe|object|embed|form|input|link|meta|base)\b[^>]*>", re.IGNORECASE)
_EVENT_HANDLER_RE = re.compile(r"\bon\w+\s*=", re.IGNORECASE)
_JAVASCRIPT_URI_RE = re.compile(r"javascript\s*:", re.IGNORECASE)

# Balanced-bracket characters.
_OPEN_CLOSE: dict[str, str] = {"{": "}", "[": "]", "(": ")"}
_CLOSE_TO_OPEN: dict[str, str] = {v: k for k, v in _OPEN_CLOSE.items()}


class DiagramRenderer:
    """Validates, sanitizes, and renders :class:`Diagram` objects to HTML.

    This renderer is stateless and can be instantiated without arguments.
    """

    # ── Validation ──────────────────────────────────────────────────────

    def validate_mermaid(self, mermaid_code: str) -> tuple[bool, list[str]]:
        """Validate Mermaid syntax and return ``(is_valid, errors)``.

        Checks performed:

        * Non-empty input
        * Valid diagram-type declaration on the first meaningful line
        * Balanced ``{}``, ``[]``, and ``()``

        Returns ``(True, [])`` when no errors are detected; otherwise
        ``(False, error_list)``.
        """
        errors: list[str] = []

        if not mermaid_code or not mermaid_code.strip():
            return False, ["Mermaid code is empty"]

        stripped = mermaid_code.strip()
        lines = stripped.splitlines()

        # ── Diagram-type declaration ────────────────────────────────────
        first_line = lines[0].strip().lower() if lines else ""

        # Remove direction suffixes like "TD", "LR", etc. and grab keyword.
        first_token = re.split(r"[\s;]+", first_line)[0] if first_line else ""

        if first_token not in _VALID_DIAGRAM_TYPES:
            errors.append(
                f"Unrecognised diagram type '{first_token}'. "
                f"Expected one of: {', '.join(sorted(_VALID_DIAGRAM_TYPES))}"
            )

        # ── Content check (at least one body line) ─────────────────────
        body_lines = [
            ln.strip()
            for ln in lines[1:]
            if ln.strip() and not ln.strip().startswith("%%")
        ]
        if not body_lines:
            errors.append("Diagram body is empty — no content after the type declaration")

        # ── Balance check ──────────────────────────────────────────────
        stack: list[str] = []
        for idx, ch in enumerate(stripped):
            if ch in _OPEN_CLOSE:
                stack.append(ch)
            elif ch in _CLOSE_TO_OPEN:
                if not stack:
                    errors.append(f"Unmatched closing '{ch}' at position {idx}")
                elif stack[-1] != _CLOSE_TO_OPEN[ch]:
                    errors.append(
                        f"Mismatched delimiter: expected closing "
                        f"'{_OPEN_CLOSE[stack[-1]]}' but found '{ch}' at position {idx}"
                    )
                    stack.pop()
                else:
                    stack.pop()

        for remaining in stack:
            errors.append(f"Unclosed '{remaining}' delimiter")

        is_valid = len(errors) == 0
        return is_valid, errors

    # ── Sanitization ────────────────────────────────────────────────────

    def sanitize_mermaid(self, code: str) -> str:
        """Remove potentially dangerous HTML/script content from Mermaid code.

        Strips ``<script>``, ``<style>``, and other dangerous HTML tags,
        inline event handlers (``onclick=…``), and ``javascript:`` URIs
        while preserving the Mermaid diagram syntax.

        Returns the sanitized code string, or an empty string for ``None``
        / empty input.
        """
        if not code:
            return ""

        sanitized = code

        # Remove <script>...</script> blocks entirely.
        sanitized = _SCRIPT_TAG_RE.sub("", sanitized)

        # Remove <style>...</style> blocks entirely.
        sanitized = _STYLE_TAG_RE.sub("", sanitized)

        # Remove individual dangerous HTML tags.
        sanitized = _HTML_TAG_RE.sub("", sanitized)

        # Remove inline event handlers (e.g. onclick="...").
        sanitized = _EVENT_HANDLER_RE.sub("", sanitized)

        # Remove javascript: URIs.
        sanitized = _JAVASCRIPT_URI_RE.sub("", sanitized)

        if sanitized != code:
            logger.warning("Sanitized potentially dangerous content from Mermaid code")

        return sanitized

    # ── Full diagram HTML ───────────────────────────────────────────────

    def render_mermaid_html(self, diagram: Diagram) -> str:
        """Render a :class:`Diagram` as an HTML fragment for Mermaid.js.

        The output includes:

        * Title
        * A ``<div class="mermaid">`` block containing the sanitized
          Mermaid code (for client-side rendering)
        * Optional explanation paragraph

        CSS classes used: ``diagram-block``, ``diagram-title``,
        ``diagram-explanation``.
        """
        parts: list[str] = ['<div class="diagram-block">']

        # Title
        escaped_title = html.escape(diagram.title)
        parts.append(f'  <h4 class="diagram-title">{escaped_title}</h4>')

        # Validate and warn
        is_valid, errors = self.validate_mermaid(diagram.mermaid_code)
        if not is_valid:
            error_items = "".join(
                f"<li>{html.escape(e)}</li>" for e in errors
            )
            parts.append(
                f'  <div class="diagram-error" role="alert">'
                f"<strong>⚠ Diagram validation errors:</strong>"
                f"<ul>{error_items}</ul>"
                f"</div>"
            )
            logger.warning(
                "Diagram '%s' has validation errors: %s", diagram.title, errors
            )

        # Sanitize then embed — use html.escape to prevent XSS while
        # keeping the code readable inside the <pre> fallback.  The raw
        # (sanitized) code is placed in the mermaid div for the JS lib.
        sanitized_code = self.sanitize_mermaid(diagram.mermaid_code)
        escaped_code = html.escape(sanitized_code)
        parts.append(f'  <div class="mermaid">\n{escaped_code}\n  </div>')

        # Explanation
        if diagram.explanation:
            escaped_explanation = html.escape(diagram.explanation)
            parts.append(
                f'  <p class="diagram-explanation">{escaped_explanation}</p>'
            )

        parts.append("</div>")
        return "\n".join(parts)
