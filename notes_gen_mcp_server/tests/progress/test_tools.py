"""
test_tools.py — End-to-end tests for the 5 Learning Progress MCP tools.
"""

from pathlib import Path
import pytest

from fastmcp import FastMCP
from notes_mcp.progress.tools import (
    get_learning_progress,
    get_student_learning_summary,
    get_topic_progress,
    initialize_learning_progress,
    register_progress_tools,
    update_subtopic_progress,
)
from notes_mcp.server import mcp as server_mcp
from notes_mcp.tools.render import render_study_notes


@pytest.mark.asyncio
async def test_mcp_server_has_all_ten_tools():
    """Verify that both existing tools and all 5 new progress tools are registered."""
    tools = await server_mcp.list_tools()
    tool_names = [t.name for t in tools]

    # Original tools
    assert "validate_study_notes" in tool_names
    assert "render_study_notes" in tool_names
    assert "export_study_notes_pdf" in tool_names
    assert "export_study_notes_markdown" in tool_names
    assert "get_document_info" in tool_names
    assert "list_generated_documents" in tool_names

    # 5 New Progress tools
    assert "initialize_learning_progress" in tool_names
    assert "update_subtopic_progress" in tool_names
    assert "get_learning_progress" in tool_names
    assert "get_topic_progress" in tool_names
    assert "get_student_learning_summary" in tool_names


@pytest.mark.asyncio
async def test_progress_tools_flow(sample_notes_data: dict, temp_output_dir: Path):
    # Render document first
    render_res = await render_study_notes(sample_notes_data)
    assert render_res["status"] == "success"
    doc_id = render_res["document_id"]

    user_id = "student_gate_42"

    # 1. Tool: initialize_learning_progress
    init_res = await initialize_learning_progress(user_id=user_id, document_id=doc_id)
    assert init_res["status"] == "success"
    assert init_res["total_subtopics"] > 0
    subtopics = init_res["checkpoints"]
    sub1_id = subtopics[0]["subtopic_id"]

    # 2. Tool: update_subtopic_progress
    up_res = await update_subtopic_progress(
        user_id=user_id,
        document_id=doc_id,
        subtopic_id=sub1_id,
        status="complete",
        revision_note="Solved gate problems",
    )
    assert up_res["status"] == "success"
    assert up_res["checkpoint"]["status"] == "complete"

    # 3. Tool: get_learning_progress
    prog_res = await get_learning_progress(user_id=user_id, document_id=doc_id)
    assert prog_res["status"] == "success"
    assert prog_res["completed_count"] == 1
    assert prog_res["completion_percentage"] > 0.0

    # 4. Tool: get_topic_progress
    topic_res = await get_topic_progress(
        user_id=user_id,
        subject=sample_notes_data["subject"],
        topic=sample_notes_data["topic"],
    )
    assert topic_res["status"] == "success"
    assert topic_res["completed_count"] == 1

    # 5. Tool: get_student_learning_summary
    sum_res = await get_student_learning_summary(user_id=user_id)
    assert sum_res["status"] == "success"
    assert sum_res["total_subjects"] >= 1
    assert sum_res["completed_subtopics"] == 1

    # 6. Error handling: invalid status
    bad_status_res = await update_subtopic_progress(
        user_id=user_id,
        document_id=doc_id,
        subtopic_id=sub1_id,
        status="invalid_status_value",
    )
    assert bad_status_res["status"] == "error"

    # 7. Error handling: invalid document_id
    bad_doc_res = await initialize_learning_progress(
        user_id=user_id,
        document_id="non-existent-uuid",
    )
    assert bad_doc_res["status"] == "error"
