"""
pdf_generator.py — Converts rendered HTML documents into PDFs using Playwright.
"""

import logging
from pathlib import Path

from notes_mcp.config import settings

logger = logging.getLogger(__name__)


class PDFGenerator:
    """Generates PDFs from self-contained HTML files using Playwright Chromium."""

    def __init__(
        self,
        page_size: str = "",
        margin_top: str = "",
        margin_bottom: str = "",
        margin_left: str = "",
        margin_right: str = "",
        timeout: int = 0,
    ):
        self.page_size = page_size or settings.default_page_size
        self.margin_top = margin_top or settings.pdf_margin_top
        self.margin_bottom = margin_bottom or settings.pdf_margin_bottom
        self.margin_left = margin_left or settings.pdf_margin_left
        self.margin_right = margin_right or settings.pdf_margin_right
        self.timeout = (timeout or settings.pdf_timeout) * 1000  # ms

    async def generate_pdf(self, html_path: Path, output_path: Path) -> dict:
        """
        Render *html_path* to a PDF saved at *output_path*.

        Returns a dict with status, file_size, page_count, and warnings.
        """
        warnings: list[str] = []

        if not html_path.exists():
            return {
                "status": "error",
                "error": f"HTML file not found: {html_path}",
                "warnings": warnings,
            }

        try:
            from playwright.async_api import async_playwright
        except ImportError:
            return {
                "status": "error",
                "error": "Playwright is not installed. Run: pip install playwright && playwright install chromium",
                "warnings": warnings,
            }

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page()

                # Load the HTML file
                file_url = html_path.as_uri()
                await page.goto(file_url, wait_until="networkidle", timeout=self.timeout)

                # Wait for KaTeX to render (if present)
                try:
                    await page.wait_for_function(
                        """() => {
                            const katexElements = document.querySelectorAll('.katex');
                            const mathElements = document.querySelectorAll('.math-block, .math-inline');
                            if (mathElements.length === 0) return true;
                            return katexElements.length > 0;
                        }""",
                        timeout=10000,
                    )
                except Exception:
                    warnings.append("KaTeX rendering may not have completed fully")

                # Wait for Mermaid diagrams to render (if present)
                try:
                    await page.wait_for_function(
                        """() => {
                            const mermaidDivs = document.querySelectorAll('.mermaid');
                            if (mermaidDivs.length === 0) return true;
                            return Array.from(mermaidDivs).every(
                                d => d.querySelector('svg') !== null
                            );
                        }""",
                        timeout=15000,
                    )
                except Exception:
                    warnings.append("Mermaid diagram rendering may not have completed fully")

                # Small extra wait for any remaining rendering
                await page.wait_for_timeout(1000)

                # Generate PDF
                pdf_bytes = await page.pdf(
                    path=str(output_path),
                    format=self.page_size,
                    margin={
                        "top": self.margin_top,
                        "bottom": self.margin_bottom,
                        "left": self.margin_left,
                        "right": self.margin_right,
                    },
                    print_background=True,
                    display_header_footer=True,
                    header_template=self._header_template(),
                    footer_template=self._footer_template(),
                )

                await browser.close()

            # Verify the PDF was actually created
            if not output_path.exists():
                return {
                    "status": "error",
                    "error": "PDF file was not created",
                    "warnings": warnings,
                }

            file_size = output_path.stat().st_size
            if file_size == 0:
                return {
                    "status": "error",
                    "error": "PDF file is empty",
                    "warnings": warnings,
                }

            # Estimate page count from PDF bytes (rough heuristic)
            page_count = self._estimate_page_count(output_path)

            logger.info(
                "PDF generated: %s (%d bytes, ~%d pages)",
                output_path,
                file_size,
                page_count,
            )

            return {
                "status": "success",
                "file_size": file_size,
                "page_count": page_count,
                "warnings": warnings,
            }

        except Exception as exc:
            logger.error("PDF generation failed: %s", exc, exc_info=True)
            return {
                "status": "error",
                "error": f"PDF generation failed: {exc}",
                "warnings": warnings,
            }

    def _header_template(self) -> str:
        """Minimal header template with styling."""
        return """
        <div style="width: 100%; font-size: 8px; color: #999; padding: 5px 20px;
                    border-bottom: 0.5px solid #ddd; display: flex;
                    justify-content: space-between;">
            <span></span>
            <span class="title"></span>
        </div>
        """

    def _footer_template(self) -> str:
        """Footer template with page numbers."""
        return """
        <div style="width: 100%; font-size: 9px; color: #777; padding: 5px 20px;
                    border-top: 0.5px solid #ddd; display: flex;
                    justify-content: space-between;">
            <span>Study Notes</span>
            <span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span>
        </div>
        """

    def _estimate_page_count(self, pdf_path: Path) -> int:
        """Rough page count estimation by scanning PDF for page markers."""
        try:
            content = pdf_path.read_bytes()
            # Count occurrences of /Type /Page (excluding /Pages)
            count = content.count(b"/Type /Page")
            # Subtract /Type /Pages references
            pages_count = content.count(b"/Type /Pages")
            result = count - pages_count
            return max(result, 1)
        except Exception:
            return 0
