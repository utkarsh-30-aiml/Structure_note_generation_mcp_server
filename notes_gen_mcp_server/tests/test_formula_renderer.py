"""
test_formula_renderer.py — Unit tests for FormulaRenderer.
"""

from notes_mcp.schemas.study_notes import Formula, FormulaVariable
from notes_mcp.services.formula_renderer import FormulaRenderer


def test_validate_latex_balanced():
    renderer = FormulaRenderer()
    is_valid, warnings = renderer.validate_latex(r"\frac{a + b}{c}")
    assert is_valid is True
    assert len(warnings) == 0


def test_validate_latex_unmatched():
    renderer = FormulaRenderer()
    is_valid, warnings = renderer.validate_latex(r"\frac{a + b}{c")
    assert is_valid is False
    assert len(warnings) > 0


def test_render_block():
    renderer = FormulaRenderer()
    res = renderer.render_block("E = mc^2")
    assert res == r"\[E = mc^2\]"


def test_render_formula_html():
    renderer = FormulaRenderer()
    formula = Formula(
        title="Page Offset",
        latex="d = \\log_2(S)",
        explanation="Offset calculation",
        variables=[
            FormulaVariable(symbol="S", meaning="Page Size", unit="bytes"),
        ],
    )
    html_frag = renderer.render_formula_html(formula)
    assert "Page Offset" in html_frag
    assert "formula-block" in html_frag
    assert "Page Size" in html_frag
