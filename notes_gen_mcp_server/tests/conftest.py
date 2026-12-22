"""
conftest.py — Pytest fixtures for Study Notes MCP Server tests.
"""

import json
from pathlib import Path
import pytest

from notes_mcp.schemas.study_notes import StudyNotes


@pytest.fixture
def sample_json_path() -> Path:
    return Path(__file__).parent / "fixtures" / "sample_multilevel_paging.json"


@pytest.fixture
def sample_notes_data(sample_json_path: Path) -> dict:
    return json.loads(sample_json_path.read_text(encoding="utf-8"))


@pytest.fixture
def sample_study_notes(sample_notes_data: dict) -> StudyNotes:
    return StudyNotes.model_validate(sample_notes_data)


@pytest.fixture
def temp_output_dir(tmp_path: Path, monkeypatch) -> Path:
    out = tmp_path / "test_generated_notes"
    out.mkdir(parents=True, exist_ok=True)
    from notes_mcp.config import settings
    monkeypatch.setattr(settings, "output_dir", str(out))
    return out
