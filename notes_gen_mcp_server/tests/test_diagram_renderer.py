"""
test_diagram_renderer.py — Unit tests for DiagramRenderer.
"""

from notes_mcp.schemas.study_notes import Diagram, DiagramType
from notes_mcp.services.diagram_renderer import DiagramRenderer


def test_validate_valid_mermaid():
    renderer = DiagramRenderer()
    code = "flowchart TD\n    A[Start] --> B[Stop]"
    is_valid, errors = renderer.validate_mermaid(code)
    assert is_valid is True
    assert len(errors) == 0


def test_validate_invalid_mermaid_keyword():
    renderer = DiagramRenderer()
    code = "randomchart TD\n    A --> B"
    is_valid, errors = renderer.validate_mermaid(code)
    assert is_valid is False
    assert any("diagram type" in e.lower() for e in errors)


def test_sanitize_mermaid():
    renderer = DiagramRenderer()
    malicious = "flowchart TD\n    A[Hello] --> B[World]<script>alert(1)</script>"
    cleaned = renderer.sanitize_mermaid(malicious)
    assert "<script>" not in cleaned
    assert "alert" not in cleaned
    assert "flowchart TD" in cleaned
