"""
test_render.py — Unit tests for HTMLRenderer and render_study_notes tool.
"""

from pathlib import Path
import pytest

from notes_mcp.schemas.study_notes import StudyNotes
from notes_mcp.services.html_renderer import HTMLRenderer
from notes_mcp.tools.render import render_study_notes


def test_html_renderer_output(sample_study_notes: StudyNotes):
    renderer = HTMLRenderer()
    html_text = renderer.render(sample_study_notes)

    assert "<!DOCTYPE html>" in html_text
    assert sample_study_notes.title in html_text
    assert "Two-Level Address Translation Architecture" in html_text
    assert "Single-Level vs. Multilevel Paging Comparison" in html_text
    assert "Table of Contents" in html_text
    assert "katex" in html_text.lower()
    assert "mermaid" in html_text.lower()


@pytest.mark.asyncio
async def test_render_study_notes_tool(sample_notes_data: dict, temp_output_dir: Path):
    res = await render_study_notes(sample_notes_data)
    assert res["status"] == "success"
    assert res["document_id"] != ""
    assert Path(res["html_path"]).exists()

    # Check that document.json also exists in the directory
    doc_dir = Path(res["html_path"]).parent
    assert (doc_dir / "document.json").exists()


def test_original_markdown_is_preserved_in_html(sample_study_notes: StudyNotes):
    original_markdown = "\n".join([
        "# Original BST Notes",
        "",
        "Deletion with two children uses the inorder successor.",
        "",
        "- Average lookup: O(log n)",
        "",
        "```python",
        "def search(root, key):",
        "    if root is None:",
        "        return None",
        "```",
        "",
        "| Operation | Average |",
        "|---|---|",
        "| Search | O(log n) |",
    ])

    notes = sample_study_notes.model_copy(
        update={"metadata": {"original_markdown": original_markdown}}
    )
    html_text = HTMLRenderer().render(notes)

    assert '<section class="complete-notes-section"' in html_text
    assert "<h1>Original BST Notes</h1>" in html_text
    assert "Deletion with two children uses the inorder successor." in html_text
    assert "Average lookup: O(log n)" in html_text
    assert "<pre><code" in html_text
    assert "def search(root, key):" in html_text
    assert "<table>" in html_text
    assert "<th>Operation</th>" in html_text
    assert "<td>O(log n)</td>" in html_text


def test_original_markdown_cannot_inject_active_html(sample_study_notes: StudyNotes):
    original_markdown = (
        '# Safe heading\n\n'
        '<script>alert("x")</script>\n\n'
        '[unsafe link](javascript:alert(1))'
    )

    notes = sample_study_notes.model_copy(
        update={"metadata": {"original_markdown": original_markdown}}
    )
    html_text = HTMLRenderer().render(notes)

    assert "<script>alert" not in html_text
    assert 'href="javascript:' not in html_text
    assert "<h1>Safe heading</h1>" in html_text


def test_original_markdown_section_is_absent_without_metadata(
    sample_study_notes: StudyNotes,
):
    html_text = HTMLRenderer().render(sample_study_notes)

    assert 'class="complete-notes-section"' not in html_text

