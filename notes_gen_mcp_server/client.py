"""Send a StudyNotes JSON file to the local MCP server and print its response."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from fastmcp import Client
from fastmcp.client.transports import StdioTransport

PROJECT_ROOT = Path(__file__).resolve().parent


async def call_server(
    notes_data: dict[str, Any], validate_only: bool
) -> dict[str, Any]:
    transport = StdioTransport(
        command=sys.executable,
        args=["-m", "notes_mcp"],
        cwd=str(PROJECT_ROOT),
    )

    async with Client(transport) as client:
        validation_result = await client.call_tool(
            "validate_study_notes", {"notes_data": notes_data}
        )
        validation = validation_result.data
        if not isinstance(validation, dict):
            raise RuntimeError("The server returned an invalid validation response.")

        response: dict[str, Any] = {"validation": validation}
        if validation.get("valid") is True and not validate_only:
            render_result = await client.call_tool(
                "render_study_notes", {"notes_data": notes_data}
            )
            render = render_result.data
            if not isinstance(render, dict):
                raise RuntimeError("The server returned an invalid render response.")
            response["render"] = render

        return response


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Send a StudyNotes JSON file to the local MCP server."
    )
    parser.add_argument("json_file", type=Path, help="Path to a StudyNotes JSON file")
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Validate the file without rendering an HTML document",
    )
    args = parser.parse_args()

    try:
        notes_data = json.loads(args.json_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        parser.error(f"could not read valid JSON from {args.json_file}: {exc}")

    if not isinstance(notes_data, dict):
        parser.error("the JSON file must contain a StudyNotes object")

    response = asyncio.run(call_server(notes_data, args.validate_only))
    print(json.dumps(response, indent=2, ensure_ascii=False))

    validation = response["validation"]
    render = response.get("render")
    if validation.get("valid") is not True:
        return 1
    if render is not None and render.get("status") != "success":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
