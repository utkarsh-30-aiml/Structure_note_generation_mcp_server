"""
identifiers.py — Deterministic, stable subtopic identification.

Generates persistent, content-based identifiers for conceptual subtopics.
Guarantees:
1. No array indices are used as identifiers.
2. Reordering subtopics does not change their IDs.
3. Repeated processing of the same document structure yields identical IDs.
4. Identical subtopic titles in different sections are disambiguated by structural hierarchy.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Sequence


def normalize_text(text: str) -> str:
    """Normalize text by lowercasing, removing punctuation, and collapsing whitespace."""
    if not text:
        return ""
    # Strip leading numbers like "1. ", "2.3 " from headings so section numbering changes don't alter ID
    cleaned = re.sub(r"^\s*[\d\.\-\)\(\]]+\s*", "", text)
    # Lowercase and keep alphanumeric + spaces
    cleaned = re.sub(r"[^\w\s]", "", cleaned.lower())
    return " ".join(cleaned.split())


def slugify(text: str, max_length: int = 30) -> str:
    """Create a URL- and identifier-friendly slug from text."""
    norm = normalize_text(text)
    slug = re.sub(r"[\s_]+", "-", norm).strip("-")
    return slug[:max_length].rstrip("-") or "subtopic"


def generate_subtopic_id(
    subject: str,
    topic: str,
    subtopic_title: str,
    parent_heading: str = "",
) -> str:
    """
    Generate a deterministic, stable subtopic ID.

    Combines canonical subject, topic, parent section, and subtopic title into a slug + cryptographic hash.
    Does NOT depend on array index or document UUID.
    """
    norm_subject = normalize_text(subject)
    norm_topic = normalize_text(topic)
    norm_parent = normalize_text(parent_heading)
    norm_title = normalize_text(subtopic_title)

    canonical_key = f"{norm_subject}::{norm_topic}::{norm_parent}::{norm_title}"
    digest = hashlib.sha256(canonical_key.encode("utf-8")).hexdigest()[:10]

    title_slug = slugify(subtopic_title, max_length=25)
    return f"sub_{title_slug}_{digest}"



def extract_meaningful_subtopics(
    notes_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """
    Extract conceptual checkpoints from both structured sections and the
    complete original tutor Markdown.

    Only meaningful leaf headings are selected. IDs remain deterministic
    and use the parent heading to distinguish repeated subtopic names.
    """
    subject = notes_data.get("subject", "")
    topic = notes_data.get("topic", "")
    sections = notes_data.get("sections", [])

    results: list[dict[str, Any]] = []
    seen_paths: set[str] = set()

    ignored_headings = {
        "introduction",
        "overview",
        "key takeaways",
        "takeaways",
        "summary",
        "conclusion",
        "examples",
        "example",
        "practice questions",
        "common mistakes",
        "quick revision",
        "important formulas",
        "important facts",
        "references",
        "table of contents",
        "learning objectives",
        "prerequisites",
        "solutions",
        "solution",
        "worked example",
    }

    def add_checkpoint(title: str, parent_heading: str) -> None:
        clean_title = re.sub(
            r"^\s*[\d\.\-\)\(\]]+\s*", "", title
        ).strip()

        if not clean_title:
            return

        normalized_title = normalize_text(clean_title)
        normalized_parent = normalize_text(parent_heading)

        if normalized_title in ignored_headings:
            return

        canonical_path = f"{normalized_parent}::{normalized_title}"

        if canonical_path in seen_paths:
            return

        seen_paths.add(canonical_path)

        results.append({
            "subtopic_id": generate_subtopic_id(
                subject=subject,
                topic=topic,
                subtopic_title=clean_title,
                parent_heading=parent_heading,
            ),
            "subtopic_title": clean_title,
            "parent_heading": parent_heading,
            "subject": subject,
            "topic": topic,
            "raw_heading": title,
        })

    # 1. Extract checkpoints from the structured outline.
    def traverse(sec: dict[str, Any], parent_heading: str = "") -> None:
        subsections = sec.get("subsections", []) or []
        heading = sec.get("heading", "")

        if subsections:
            for sub in subsections:
                traverse(sub, parent_heading=heading)
        else:
            add_checkpoint(heading, parent_heading)

    for section in sections:
        traverse(section, parent_heading="")

    # 2. Extract meaningful leaf headings from the original tutor Markdown.
    metadata = notes_data.get("metadata", {})
    original_markdown = (
        metadata.get("original_markdown", "")
        if isinstance(metadata, dict)
        else ""
    )

    if not isinstance(original_markdown, str):
        original_markdown = ""

    heading_pattern = re.compile(
        r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$"
    )

    markdown_nodes: list[dict[str, Any]] = []
    heading_stack: list[dict[str, Any]] = []
    inside_fence = False
    fence_marker = ""

    for line in original_markdown.splitlines():
        stripped = line.strip()

        # Ignore headings inside fenced code blocks.
        fence_match = re.match(r"^(```+|~~~+)", stripped)

        if fence_match:
            marker = fence_match.group(1)

            if not inside_fence:
                inside_fence = True
                fence_marker = marker[0]
            elif marker[0] == fence_marker:
                inside_fence = False
                fence_marker = ""

            continue

        if inside_fence:
            continue

        match = heading_pattern.match(line)

        if not match:
            if heading_stack:
                heading_stack[-1]["body"].append(line)
            continue

        level = len(match.group(1))
        title = match.group(2).strip()

        while heading_stack and heading_stack[-1]["level"] >= level:
            heading_stack.pop()

        parent = heading_stack[-1] if heading_stack else None

        node = {
            "level": level,
            "title": title,
            "parent": parent,
            "children": [],
            "body": [],
        }

        if parent is not None:
            parent["children"].append(node)

        markdown_nodes.append(node)
        heading_stack.append(node)

    def process_markdown_node(node: dict[str, Any]) -> None:
        if node["children"]:
            for child in node["children"]:
                process_markdown_node(child)
            return

        title = node["title"]
        parent = node["parent"]

        # The first-level document title is not a learning checkpoint.
        if node["level"] == 1 and parent is None:
            return

        # Require actual explanatory content below the heading.
        body_text = " ".join(node["body"])
        body_text = re.sub(r"```.*?```", " ", body_text, flags=re.DOTALL)
        body_text = re.sub(r"<[^>]+>", " ", body_text)
        body_text = re.sub(r"!\[.*?\]\(.*?\)", " ", body_text)
        body_text = re.sub(r"\[([^\]]+)\]\(.*?\)", r"\1", body_text)
        body_text = re.sub(r"[*_`>#|~-]", " ", body_text)
        body_text = " ".join(body_text.split())

        if len(body_text) < 20:
            return

        parent_title = parent["title"] if parent else ""
        add_checkpoint(title, parent_title)

    for node in markdown_nodes:
        if node["parent"] is None:
            process_markdown_node(node)

    return results
