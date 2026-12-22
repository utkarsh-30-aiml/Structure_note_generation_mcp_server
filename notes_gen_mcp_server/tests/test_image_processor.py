"""
test_image_processor.py — Unit tests for ImageProcessor and SSRF protection.
"""

from pathlib import Path
import pytest

from notes_mcp.services.image_processor import ImageProcessor


def test_ssrf_blocking_localhost(tmp_path: Path):
    processor = ImageProcessor(assets_dir=tmp_path)

    # Localhost
    safe, reason = processor._is_url_safe("http://localhost/secret.png")
    assert not safe
    assert "loopback" in reason.lower() or "blocked" in reason.lower() or "private" in reason.lower()

    # Loopback IP
    safe, reason = processor._is_url_safe("http://127.0.0.1:8080/image.jpg")
    assert not safe

    # Private IP 10.x.x.x
    safe, reason = processor._is_url_safe("http://10.0.0.5/diagram.png")
    assert not safe

    # Private IP 192.168.x.x
    safe, reason = processor._is_url_safe("http://192.168.1.1/router.jpg")
    assert not safe


def test_file_scheme_blocked(tmp_path: Path):
    processor = ImageProcessor(assets_dir=tmp_path)
    safe, reason = processor._is_url_safe("file:///etc/passwd")
    assert not safe
