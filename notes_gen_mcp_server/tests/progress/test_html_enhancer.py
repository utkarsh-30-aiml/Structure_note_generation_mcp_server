"""
test_html_enhancer.py — Unit tests for HTML checkpoint injection and print isolation.
"""

from notes_mcp.progress.html_enhancer import enhance_html_with_checkpoints
from notes_mcp.services.html_renderer import HTMLRenderer
from notes_mcp.schemas.study_notes import StudyNotes


def test_html_enhancement(sample_notes_data: dict):
    notes = StudyNotes.model_validate(sample_notes_data)
    renderer = HTMLRenderer()
    raw_html = renderer.render(notes)

    enhanced = enhance_html_with_checkpoints(raw_html, sample_notes_data, "doc-test-123")

    # 1. Summary banner injected
    assert "learning-progress-summary-banner" in enhanced
    assert "Topic Learning Progress" in enhanced
    assert "summary-progress-bar" in enhanced

    # 2. Checkpoints injected
    assert "learning-checkpoint-container" in enhanced
    assert 'data-document-id="doc-test-123"' in enhanced
    assert "btn-status" in enhanced
    assert "Needs Revision" in enhanced
    assert "Mastered" in enhanced

    # 3. Print media isolation present
    assert "@media print" in enhanced
    assert "display: none !important" in enhanced

    # 4. Client script injected
    assert "recalculateSummary" in enhanced

    # 5. Existing note content preserved
    assert notes.title in enhanced
    assert "Comprehensive Guide" in enhanced
