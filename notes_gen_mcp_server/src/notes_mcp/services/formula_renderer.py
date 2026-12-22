"""
formula_renderer.py — Validates and renders LaTeX formulas to HTML fragments.

Formulas are rendered using KaTeX delimiters for client-side rendering.
The HTML fragments use semantic CSS classes for easy styling.
"""

from __future__ import annotations

import html
import logging
import re

from notes_mcp.schemas import Formula

logger = logging.getLogger(__name__)

# LaTeX commands that are commonly used and considered valid.
_KNOWN_COMMANDS: set[str] = {
    "frac", "sqrt", "sum", "prod", "int", "lim", "log", "ln", "sin", "cos",
    "tan", "sec", "csc", "cot", "arcsin", "arccos", "arctan", "sinh", "cosh",
    "tanh", "exp", "inf", "sup", "min", "max", "det", "gcd", "deg", "dim",
    "ker", "hom", "arg", "Pr",
    "alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta",
    "theta", "vartheta", "iota", "kappa", "lambda", "mu", "nu", "xi", "pi",
    "varpi", "rho", "varrho", "sigma", "varsigma", "tau", "upsilon", "phi",
    "varphi", "chi", "psi", "omega",
    "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Upsilon",
    "Phi", "Psi", "Omega",
    "partial", "nabla", "infty", "forall", "exists", "nexists", "emptyset",
    "varnothing", "in", "notin", "subset", "supset", "subseteq", "supseteq",
    "cup", "cap", "setminus", "cdot", "times", "div", "pm", "mp",
    "leq", "geq", "neq", "approx", "equiv", "sim", "simeq", "propto",
    "ll", "gg", "prec", "succ",
    "leftarrow", "rightarrow", "Leftarrow", "Rightarrow", "leftrightarrow",
    "Leftrightarrow", "uparrow", "downarrow", "mapsto", "implies", "iff",
    "to", "gets",
    "hat", "bar", "vec", "dot", "ddot", "tilde", "widetilde", "widehat",
    "overline", "underline", "overbrace", "underbrace",
    "text", "textbf", "textit", "textrm", "mathrm", "mathbf", "mathit",
    "mathsf", "mathtt", "mathcal", "mathbb", "mathfrak", "mathscr",
    "bold", "boldsymbol",
    "left", "right", "big", "Big", "bigg", "Bigg", "middle",
    "begin", "end", "matrix", "pmatrix", "bmatrix", "vmatrix", "Vmatrix",
    "cases", "aligned", "align", "equation", "array",
    "hspace", "vspace", "quad", "qquad", "space", "enspace", "thinspace",
    "hline", "hdashline", "vline",
    "binom", "dbinom", "tbinom", "choose",
    "operatorname", "DeclareMathOperator",
    "color", "textcolor", "colorbox", "boxed",
    "cancel", "bcancel", "xcancel", "cancelto",
    "not", "neg",
    "ldots", "cdots", "vdots", "ddots", "dots",
    "prime", "backprime",
    "stackrel", "overset", "underset", "xrightarrow", "xleftarrow",
}

# Paired delimiters for balance checking.
_OPEN_CLOSE: dict[str, str] = {"{": "}", "[": "]", "(": ")"}
_CLOSE_TO_OPEN: dict[str, str] = {v: k for k, v in _OPEN_CLOSE.items()}


class FormulaRenderer:
    """Validates LaTeX syntax and renders :class:`Formula` objects to HTML fragments.

    This renderer is stateless and can be instantiated without arguments.
    HTML output uses KaTeX delimiters so that a KaTeX auto-render pass on the
    client side will pick up and typeset the mathematics.
    """

    # ── Validation ──────────────────────────────────────────────────────

    def validate_latex(self, latex: str) -> tuple[bool, list[str]]:
        """Validate LaTeX syntax and return ``(is_valid, warnings)``.

        Checks performed:
        * Balanced ``{}``, ``[]``, and ``()``
        * Known backslash commands (warns on unknown ones)
        * Empty input

        This does **not** verify mathematical correctness.
        """
        warnings: list[str] = []

        if not latex or not latex.strip():
            return False, ["LaTeX expression is empty"]

        # ── Balance check ───────────────────────────────────────────────
        stack: list[str] = []
        for idx, ch in enumerate(latex):
            if ch in _OPEN_CLOSE:
                stack.append(ch)
            elif ch in _CLOSE_TO_OPEN:
                if not stack:
                    warnings.append(
                        f"Unmatched closing '{ch}' at position {idx}"
                    )
                elif stack[-1] != _CLOSE_TO_OPEN[ch]:
                    warnings.append(
                        f"Mismatched delimiter: expected closing "
                        f"'{_OPEN_CLOSE[stack[-1]]}' but found '{ch}' at position {idx}"
                    )
                    stack.pop()
                else:
                    stack.pop()

        for remaining in stack:
            warnings.append(f"Unclosed '{remaining}' delimiter")

        # ── Command check ──────────────────────────────────────────────
        commands = re.findall(r"\\([a-zA-Z]+)", latex)
        for cmd in commands:
            if cmd not in _KNOWN_COMMANDS:
                warnings.append(f"Unknown LaTeX command: \\{cmd}")

        is_valid = not any(
            w.startswith("Unmatched") or w.startswith("Unclosed") or w.startswith("Mismatched")
            for w in warnings
        )

        return is_valid, warnings

    # ── Inline / Block wrappers ─────────────────────────────────────────

    def render_inline(self, latex: str) -> str:
        """Wrap *latex* in KaTeX inline delimiters ``\\(...\\)``."""
        if not latex:
            return ""
        return rf"\({latex}\)"

    def render_block(self, latex: str) -> str:
        """Wrap *latex* in KaTeX display-mode delimiters ``\\[...\\]``."""
        if not latex:
            return ""
        return rf"\[{latex}\]"

    # ── Full formula HTML ───────────────────────────────────────────────

    def render_formula_html(self, formula: Formula) -> str:
        """Render a complete :class:`Formula` as an HTML fragment.

        The output includes:
        * Title
        * Display-mode LaTeX
        * Optional warning indicator when validation produces warnings
        * Explanation paragraph
        * Variable table
        * Example-usage paragraph

        CSS classes used: ``formula-block``, ``formula-title``,
        ``formula-latex``, ``formula-explanation``, ``formula-variables``,
        ``formula-usage``, ``formula-warning``.
        """
        parts: list[str] = ['<div class="formula-block">']

        # Title
        escaped_title = html.escape(formula.title)
        parts.append(f'  <h4 class="formula-title">{escaped_title}</h4>')

        # Validation warnings
        is_valid, warnings = self.validate_latex(formula.latex)
        if warnings:
            warning_items = "".join(
                f"<li>{html.escape(w)}</li>" for w in warnings
            )
            parts.append(
                f'  <div class="formula-warning" role="alert">'
                f"<strong>⚠ LaTeX warnings:</strong>"
                f"<ul>{warning_items}</ul>"
                f"</div>"
            )
            logger.warning(
                "Formula '%s' has LaTeX warnings: %s", formula.title, warnings
            )

        # Display-mode LaTeX (we embed the raw LaTeX so KaTeX can render)
        rendered_latex = self.render_block(formula.latex)
        parts.append(f'  <div class="formula-latex">{rendered_latex}</div>')

        # Explanation
        if formula.explanation:
            escaped_explanation = html.escape(formula.explanation)
            parts.append(
                f'  <p class="formula-explanation">{escaped_explanation}</p>'
            )

        # Variable table
        if formula.variables:
            parts.append('  <table class="formula-variables">')
            parts.append(
                "    <thead><tr>"
                "<th>Symbol</th><th>Meaning</th><th>Unit</th>"
                "</tr></thead>"
            )
            parts.append("    <tbody>")
            for var in formula.variables:
                sym = html.escape(var.symbol)
                meaning = html.escape(var.meaning)
                unit = html.escape(var.unit) if var.unit else "—"
                # Render symbol in inline math mode for proper typesetting
                inline_sym = self.render_inline(sym)
                parts.append(
                    f"      <tr>"
                    f"<td>{inline_sym}</td>"
                    f"<td>{meaning}</td>"
                    f"<td>{unit}</td>"
                    f"</tr>"
                )
            parts.append("    </tbody>")
            parts.append("  </table>")

        # Example usage
        if formula.example_usage:
            escaped_usage = html.escape(formula.example_usage)
            parts.append(
                f'  <div class="formula-usage">'
                f"<strong>Example:</strong> {escaped_usage}"
                f"</div>"
            )

        parts.append("</div>")
        return "\n".join(parts)
