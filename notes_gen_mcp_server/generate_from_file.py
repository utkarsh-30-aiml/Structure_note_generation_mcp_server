"""
generate_from_file.py — CLI utility to validate, render, and export a custom StudyNotes JSON file.

Usage:
    python generate_from_file.py path/to/your_notes.json [--no-pdf] [--no-md]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

# Fix Windows console encoding for UTF-8 output
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Add src to sys.path so it works directly
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from notes_mcp.tools.document_info import get_document_info
from notes_mcp.tools.export_markdown import export_study_notes_markdown
from notes_mcp.tools.export_pdf import export_study_notes_pdf
from notes_mcp.tools.render import render_study_notes
from notes_mcp.tools.validate import validate_study_notes


async def run_pipeline(json_path: Path, do_pdf: bool = True, do_markdown: bool = True):
    print(f"\n[FILE] Reading input: {json_path}", flush=True)
    if not json_path.exists():
        print(f"[ERROR] File not found: {json_path}", file=sys.stderr, flush=True)
        sys.exit(1)

    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[ERROR] Failed to parse JSON: {e}", file=sys.stderr, flush=True)
        sys.exit(1)

    # 1. Validation
    print("\n[STEP 1/4] Validating structured notes...", flush=True)
    val_result = validate_study_notes(data)
    if not val_result["valid"]:
        print(f"[ERROR] Validation FAILED with {len(val_result['errors'])} error(s):", flush=True)
        for err in val_result["errors"]:
            print(f"   * {err}", flush=True)
        sys.exit(1)
    else:
        print(f"[OK] {val_result['validation_summary']}", flush=True)
        if val_result["warnings"]:
            print(f"[WARN] {len(val_result['warnings'])} Warning(s):", flush=True)
            for w in val_result["warnings"]:
                print(f"   * {w}", flush=True)

    # 2. HTML Rendering
    print("\n[STEP 2/4] Rendering HTML document...", flush=True)
    render_result = await render_study_notes(data)
    if render_result["status"] != "success":
        print(f"[ERROR] Render FAILED: {render_result.get('error')}", file=sys.stderr, flush=True)
        sys.exit(1)

    doc_id = render_result["document_id"]
    html_path = render_result["html_path"]
    print(f"[OK] HTML rendered successfully!", flush=True)
    print(f"     Document ID: {doc_id}", flush=True)
    print(f"     HTML Path:   {html_path}", flush=True)

    # 3. PDF Export
    if do_pdf:
        print("\n[STEP 3/4] Exporting PDF via Playwright...", flush=True)
        pdf_result = await export_study_notes_pdf(doc_id)
        if pdf_result["status"] == "success":
            print(f"[OK] PDF exported successfully!", flush=True)
            print(f"     PDF Path:   {pdf_result['pdf_path']}", flush=True)
            print(f"     File Size:  {pdf_result['file_size']:,} bytes", flush=True)
            print(f"     Pages:      ~{pdf_result['page_count']}", flush=True)
        else:
            print(f"[WARN] PDF generation note: {pdf_result.get('error')}", flush=True)

    # 4. Markdown Export
    if do_markdown:
        print("\n[STEP 4/4] Exporting Markdown document...", flush=True)
        md_result = await export_study_notes_markdown(doc_id)
        if md_result["status"] == "success":
            print(f"[OK] Markdown exported successfully!", flush=True)
            print(f"     MD Path:    {md_result['markdown_path']}", flush=True)
        else:
            print(f"[WARN] Markdown export failed: {md_result.get('error')}", flush=True)

    # 5. Summary Info
    info = await get_document_info(doc_id)
    print("\n================ SUMMARY OF ARTIFACTS ================", flush=True)
    for fmt, fpath in info.get("file_paths", {}).items():
        print(f"  [{fmt.upper()}] {fpath}", flush=True)
    print("======================================================\n", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Test and generate study notes from a custom JSON file.")
    parser.add_argument("json_file", type=str, help="Path to custom StudyNotes JSON file")
    parser.add_argument("--no-pdf", action="store_true", help="Skip PDF generation")
    parser.add_argument("--no-md", action="store_true", help="Skip Markdown generation")
    args = parser.parse_args()

    asyncio.run(
        run_pipeline(
            json_path=Path(args.json_file),
            do_pdf=not args.no_pdf,
            do_markdown=not args.no_md,
        )
    )


if __name__ == "__main__":
    main()
