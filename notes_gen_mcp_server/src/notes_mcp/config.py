"""
config.py — Application configuration loaded from environment variables.
"""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Server configuration backed by environment variables / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── Output ──────────────────────────────────────
    output_dir: str = "./generated_notes"
    default_page_size: str = "A4"

    # ── PDF Generation ──────────────────────────────
    pdf_timeout: int = 60
    pdf_margin_top: str = "20mm"
    pdf_margin_bottom: str = "20mm"
    pdf_margin_left: str = "15mm"
    pdf_margin_right: str = "15mm"

    # ── Image Processing ────────────────────────────
    image_timeout: int = 15
    max_image_size_mb: int = 10
    max_image_width: int = 1200

    # ── Document Limits ─────────────────────────────
    max_document_size_mb: int = 50

    # ── Logging ─────────────────────────────────────
    log_level: str = "INFO"

    # ── Derived helpers ─────────────────────────────
    @property
    def output_path(self) -> Path:
        return Path(self.output_dir).resolve()

    @property
    def max_image_bytes(self) -> int:
        return self.max_image_size_mb * 1024 * 1024

    @property
    def max_document_bytes(self) -> int:
        return self.max_document_size_mb * 1024 * 1024


# Singleton instance used throughout the application
settings = Settings()
