"""
html_enhancer.py — Isolated post-processing layer for HTML notes documents.

Injects interactive learning progress checkpoints, topic-level progress summary,
and client-side communication scripts into generated HTML documents.

Ensures:
- PDF generation remains completely untouched via `@media print { display: none !important; }`.
- Checkpoints are only injected for meaningful conceptual subtopics.
- Standalone HTML opening fails gracefully with clear messaging.
- Existing note content is strictly preserved.
"""

from __future__ import annotations

import logging
import re
from html import unescape
from pathlib import Path
from typing import Any

from jinja2 import Template

from notes_mcp.progress.identifiers import (
    extract_meaningful_subtopics,
    normalize_text,
)

logger = logging.getLogger(__name__)

# CSS styles specifically scoped for progress checkpoints and progress summary
CHECKPOINT_CSS = """
/* ── Learning Progress Checkpoints & Summary Styles ── */
.learning-progress-summary-banner {
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    padding: 16px 20px;
    margin: 20px 0 25px 0;
    box-shadow: 0 1px 3px rgba(0, 0, 0, 0.05);
}

.summary-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 12px;
}

.summary-title {
    font-size: 1.05rem;
    font-weight: 600;
    color: #1e293b;
}

.summary-percentage {
    font-size: 1.15rem;
    font-weight: 700;
    color: #0f766e;
}

.progress-track {
    width: 100%;
    height: 10px;
    background: #e2e8f0;
    border-radius: 5px;
    overflow: hidden;
    margin-bottom: 12px;
}

.progress-bar-fill {
    height: 100%;
    background: linear-gradient(90deg, #0d9488, #10b981);
    width: 0%;
    transition: width 0.3s ease;
}

.summary-metrics-row {
    display: flex;
    gap: 16px;
    flex-wrap: wrap;
    font-size: 0.85rem;
}

.metric-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 12px;
    font-weight: 500;
}

.metric-total { background: #f1f5f9; color: #475569; }
.metric-complete { background: #dcfce7; color: #166534; }
.metric-partial { background: #fef3c7; color: #92400e; }
.metric-zero { background: #f3f4f6; color: #6b7280; }

.standalone-mode-banner {
    display: none;
    background: #eff6ff;
    border-left: 4px solid #3b82f6;
    color: #1e40af;
    padding: 8px 14px;
    border-radius: 4px;
    font-size: 0.82rem;
    margin-top: 10px;
}

/* Checkpoint Widget */
.learning-checkpoint-container {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 12px 16px;
    margin: 16px 0 20px 0;
    box-shadow: 0 1px 2px rgba(0,0,0,0.03);
}

.checkpoint-header {
    display: flex;
    align-items: center;
    gap: 10px;
    margin-bottom: 10px;
    flex-wrap: wrap;
}

.checkpoint-label {
    font-size: 0.75rem;
    text-transform: uppercase;
    letter-spacing: 0.5px;
    font-weight: 700;
    color: #64748b;
}

.checkpoint-title {
    font-weight: 600;
    font-size: 0.95rem;
    color: #1e293b;
    flex-grow: 1;
}

.checkpoint-badge {
    font-size: 0.75rem;
    font-weight: 700;
    padding: 2px 8px;
    border-radius: 10px;
    text-transform: uppercase;
}

.status-zero { background: #f3f4f6; color: #6b7280; border: 1px solid #d1d5db; }
.status-partial { background: #fff7ed; color: #c2410c; border: 1px solid #fed7aa; }
.status-complete { background: #ecfdf5; color: #047857; border: 1px solid #a7f3d0; }

.checkpoint-controls {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 8px;
}

.status-btn-group {
    display: inline-flex;
    border-radius: 6px;
    border: 1px solid #cbd5e1;
    overflow: hidden;
}

.btn-status {
    border: none;
    background: #f8fafc;
    padding: 6px 14px;
    font-size: 0.82rem;
    font-weight: 500;
    color: #475569;
    cursor: pointer;
    display: inline-flex;
    align-items: center;
    gap: 6px;
    transition: background 0.2s, color 0.2s;
    border-right: 1px solid #e2e8f0;
}

.btn-status:last-child {
    border-right: none;
}

.btn-status:hover {
    background: #e2e8f0;
}

.btn-status .dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    display: inline-block;
}

.btn-zero .dot { background: #9ca3af; }
.btn-partial .dot { background: #f97316; }
.btn-complete .dot { background: #10b981; }

.btn-status.btn-zero.active {
    background: #6b7280;
    color: #ffffff;
}
.btn-status.btn-zero.active .dot { background: #ffffff; }

.btn-status.btn-partial.active {
    background: #ea580c;
    color: #ffffff;
}
.btn-status.btn-partial.active .dot { background: #ffffff; }

.btn-status.btn-complete.active {
    background: #059669;
    color: #ffffff;
}
.btn-status.btn-complete.active .dot { background: #ffffff; }

.checkpoint-meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    font-size: 0.78rem;
    color: #64748b;
    gap: 12px;
    flex-wrap: wrap;
}

.revision-note-wrapper {
    display: flex;
    gap: 6px;
    align-items: center;
    flex-grow: 1;
    max-width: 450px;
}

.revision-note-input {
    flex-grow: 1;
    padding: 4px 8px;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    font-size: 0.78rem;
    color: #1e293b;
}

.btn-save-note {
    background: #e2e8f0;
    border: 1px solid #cbd5e1;
    border-radius: 4px;
    padding: 4px 10px;
    font-size: 0.78rem;
    font-weight: 500;
    cursor: pointer;
}

.btn-save-note:hover {
    background: #cbd5e1;
}

/* CRITICAL: PDF Print Isolation — Zero layout or content changes in PDF generation */
@media print {
    .learning-progress-summary-banner,
    .learning-checkpoint-container,
    .standalone-mode-banner {
        display: none !important;
        visibility: hidden !important;
        margin: 0 !important;
        padding: 0 !important;
        height: 0 !important;
    }
}
"""

CHECKPOINT_HTML_TEMPLATE = """
<div class="learning-checkpoint-container" data-subtopic-id="{{ subtopic_id }}" data-document-id="{{ document_id }}">
    <div class="checkpoint-header">
        <span class="checkpoint-label">Learning Checkpoint:</span>
        <span class="checkpoint-title">{{ subtopic_title }}</span>
        <span class="checkpoint-badge status-{{ current_status }}">{{ current_status | upper }}</span>
    </div>

    <div class="checkpoint-controls">
        <div class="status-btn-group" role="group" aria-label="Learning status selection">
            <button type="button" class="btn-status btn-zero {% if current_status == 'zero' %}active{% endif %}" data-status="zero" title="Not studied or not understood">
                <span class="dot"></span> Not Started
            </button>
            <button type="button" class="btn-status btn-partial {% if current_status == 'partial' %}active{% endif %}" data-status="partial" title="Partially understood; requires revision">
                <span class="dot"></span> Needs Revision
            </button>
            <button type="button" class="btn-status btn-complete {% if current_status == 'complete' %}active{% endif %}" data-status="complete" title="Understood by the student">
                <span class="dot"></span> Mastered
            </button>
        </div>
    </div>

    <div class="checkpoint-meta">
        <span class="last-updated-text">Last updated: <span class="updated-time">{{ updated_at }}</span></span>
        <div class="revision-note-wrapper">
            <input type="text" class="revision-note-input" placeholder="Add revision note (optional)..." value="{{ revision_note }}" maxlength="250" />
            <button type="button" class="btn-save-note">Save</button>
        </div>
    </div>
</div>
"""

TOPIC_SUMMARY_TEMPLATE = """
<!-- Learning Progress Summary Banner -->
<div class="learning-progress-summary-banner">
    <div class="summary-header">
        <span class="summary-title">📊 Topic Learning Progress</span>
        <span class="summary-percentage" id="summary-percentage-text">0.0%</span>
    </div>
    <div class="progress-track">
        <div class="progress-bar-fill" id="summary-progress-bar" style="width: 0%;"></div>
    </div>
    <div class="summary-metrics-row">
        <span class="metric-pill metric-total">Total Subtopics: <strong id="summary-total-subtopics">{{ total_subtopics }}</strong></span>
        <span class="metric-pill metric-complete">Mastered: <strong id="summary-complete-subtopics">0</strong></span>
        <span class="metric-pill metric-partial">Needs Revision: <strong id="summary-partial-subtopics">0</strong></span>
        <span class="metric-pill metric-zero">Not Started: <strong id="summary-zero-subtopics">{{ total_subtopics }}</strong></span>
    </div>
    <div class="standalone-mode-banner" id="standalone-banner">
        ℹ️ <strong>Standalone Mode:</strong> Progress changes are stored locally in your active browser view. Connect to the authenticated GATE Intelligent Tutor session for persistent portfolio tracking.
    </div>
</div>
"""


def load_client_js() -> str:
    """Load client JavaScript from templates folder or use inline fallback."""
    js_path = (
        Path(__file__).resolve().parent.parent.parent.parent
        / "progress_templates"
        / "checkpoint.js"
    )
    if js_path.exists():
        return js_path.read_text(encoding="utf-8")
    # Inline fallback
    return """
    (function(){
        console.log("Learning progress checkpoints initialized.");
    })();
    """


def enhance_html_with_checkpoints(
    html_content: str,
    notes_data: dict[str, Any],
    document_id: str,
) -> str:
    """
    Enhance rendered HTML with interactive checkpoints and progress summary.

    Strictly additive:
    1. Injects scoped styles and print isolation rule into <head>.
    2. Injects topic-level progress summary right after <header class="doc-header">...</header>.
    3. Injects checkpoint component into each meaningful conceptual section.
    4. Injects client-side coordination script before </body>.
    """
    subtopics = extract_meaningful_subtopics(notes_data)
    total_subtopics = len(subtopics)

    # 1. Inject CSS into <head>
    css_injection = f"<style>\n{CHECKPOINT_CSS}\n</style>\n</head>"
    if "</head>" in html_content:
        html_content = html_content.replace("</head>", css_injection, 1)
    else:
        html_content = f"<style>\n{CHECKPOINT_CSS}\n</style>\n" + html_content

    # 2. Inject Topic Summary after doc-header
    summary_html = Template(TOPIC_SUMMARY_TEMPLATE).render(
        total_subtopics=total_subtopics,
    )
    if "</header>" in html_content:
        html_content = html_content.replace(
            "</header>", f"</header>\n{summary_html}", 1
        )
    elif '<div class="document-container">' in html_content:
        html_content = html_content.replace(
            '<div class="document-container">',
            f'<div class="document-container">\n{summary_html}',
            1,
        )

        # 3. Inject checkpoints immediately after their matching section headings
    checkpoint_template = Template(CHECKPOINT_HTML_TEMPLATE)

    def normalized_heading(value: str) -> str:
        # Remove HTML markup and decode entities before normalizing.
        text = unescape(re.sub(r"<[^>]+>", " ", str(value)))

        # Rendered headings can contain both template numbering and
        # numbering already present in the original section heading.
        previous = None
        while text != previous:
            previous = text
            text = normalize_text(text)

        return text

    heading_pattern = re.compile(
        r"<h([2-5])\b[^>]*>(.*?)</h\1>",
        re.IGNORECASE | re.DOTALL,
    )

    heading_matches = list(heading_pattern.finditer(html_content))
    used_headings = set()
    insertions = []

    for sub in subtopics:
        sub_id = sub["subtopic_id"]
        sub_title = sub["subtopic_title"]
        raw_heading = sub["raw_heading"]

        candidates = {
            normalized_heading(raw_heading),
            normalized_heading(sub_title),
        }
        candidates.discard("")

        cp_html = checkpoint_template.render(
            subtopic_id=sub_id,
            document_id=document_id,
            subtopic_title=sub_title,
            current_status="zero",
            updated_at="Not started",
            revision_note="",
        )

        for match in heading_matches:
            if match.start() in used_headings:
                continue

            rendered_heading = normalized_heading(match.group(2))

            if rendered_heading in candidates:
                used_headings.add(match.start())
                insertions.append((match.end(), cp_html))
                break
        else:
            logger.warning(
                "Could not find rendered heading for checkpoint: %s",
                raw_heading,
            )

    # Insert from the end backwards so earlier offsets remain valid.
    for position, cp_html in sorted(insertions, reverse=True):
        html_content = (
            html_content[:position] + "\n" + cp_html + html_content[position:]
        )

    logger.info(
        "Inserted %d of %d learning checkpoints",
        len(insertions),
        total_subtopics,
    )

    # 4. Inject JavaScript before </body>
    client_js = load_client_js()
    js_injection = f"<script>\n{client_js}\n</script>\n</body>"
    if "</body>" in html_content:
        html_content = html_content.replace("</body>", js_injection, 1)
    else:
        html_content = html_content + f"\n<script>\n{client_js}\n</script>"

    return html_content
