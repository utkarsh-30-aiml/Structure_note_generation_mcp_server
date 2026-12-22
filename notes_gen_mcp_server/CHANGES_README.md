# Learning Progress Checkpoints Extension — Implementation Guide & Detailed Changes

## 1. Overview & Objective

This document provides a comprehensive description of the **Learning Progress Checkpoints** extension added to the existing Study Notes MCP Server.

The feature empowers students to track their understanding of individual subtopics directly within generated HTML study notes and persistently store their self-reported progress in PostgreSQL (with automated failover support for testing and offline environments). The central GATE Intelligent Tutoring System subsequently retrieves this progress data through 5 dedicated MCP tools for student portfolios, syllabus tracking, and targeted revision recommendations.

---

## 2. Non-Negotiable Constraint Compliance

Every requirement and critical constraint from the specification was strictly preserved:

1. **No Refactoring of Existing Modules**:
   - Zero changes to note validation (`notes_mcp/tools/validate.py`), normalization, Markdown export (`notes_mcp/tools/export_markdown.py`), diagram rendering (`notes_mcp/services/diagram_renderer.py`), formula rendering (`notes_mcp/services/formula_renderer.py`), or image processing (`notes_mcp/services/image_processor.py`).
   - All existing MCP tool interfaces remain identical and backward-compatible.
2. **PDF Generation Remains 100% Unchanged**:
   - The existing PDF renderer (`notes_mcp/services/pdf_generator.py`) and PDF tool (`notes_mcp/tools/export_pdf.py`) were **completely untouched**.
   - Checkpoint components and summary banners are wrapped in explicit `@media print` CSS rules:
     ```css
     @media print {
         .learning-progress-summary-banner,
         .learning-checkpoint-container,
         .standalone-mode-banner {
             display: none !important;
             visibility: hidden !important;
             margin: 0 !important;
             padding: 0 !important;
             height: 0 !important;
         }
     }
     ```
   - When Playwright generates PDFs, all checkpoints and progress banners are completely omitted from the layout. Page flow, margins, typography, formulas, and headers/footers remain byte-for-byte identical.
3. **Additive Integration Only**:
   - Exactly one 8-line additive post-processing hook was placed in `notes_mcp/tools/render.py` right before saving HTML. It is wrapped in a fail-safe `try/except` block, ensuring document generation never fails if checkpoint enhancement encounters an issue.
   - FastMCP registration in `notes_mcp/server.py` simply invokes `register_progress_tools(mcp)` at the bottom of the file.

---

## 3. Directory & File Structure of Changes

```text
notes_gen_mcp_server/
│
├── database/
│   └── migrations/
│       └── create_learning_progress.sql      # [NEW] PostgreSQL table DDL & indexes
│
├── progress_templates/
│   ├── checkpoint.html                       # [NEW] HTML component template for checkpoints
│   └── checkpoint.js                         # [NEW] Standalone-aware client coordination script
│
├── src/notes_mcp/
│   ├── progress/                             # [NEW] Isolated feature package
│   │   ├── __init__.py                       # Package exports
│   │   ├── schemas.py                        # Pydantic models & status enum
│   │   ├── identifiers.py                    # Deterministic stable ID generator
│   │   ├── repository.py                     # Parameterized SQL repository (asyncpg & SQLite)
│   │   ├── service.py                        # Progress calculation & orchestration service
│   │   ├── tools.py                          # 5 new FastMCP tools
│   │   └── html_enhancer.py                  # Isolated HTML post-processor & print isolation
│   │
│   ├── server.py                             # [UPDATED] Registered new tools via additive import
│   └── tools/
│       └── render.py                         # [UPDATED] Additive HTML post-processing hook
│
├── tests/
│   └── progress/                             # [NEW] 16 comprehensive unit & integration tests
│       ├── __init__.py
│       ├── test_schemas.py
│       ├── test_identifiers.py
│       ├── test_repository.py
│       ├── test_service.py
│       ├── test_tools.py
│       └── test_html_enhancer.py
│
└── CHANGES_README.md                         # [NEW] Detailed documentation of changes
```

---

## 4. Database Schema & Migration

**File**: `database/migrations/create_learning_progress.sql`

```sql
CREATE TABLE IF NOT EXISTS learning_progress (
    id BIGSERIAL PRIMARY KEY,
    user_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    subtopic_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    topic TEXT NOT NULL,
    subtopic_title TEXT NOT NULL,

    status TEXT NOT NULL DEFAULT 'zero'
        CHECK (status IN ('zero', 'partial', 'complete')),

    revision_note TEXT,

    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),

    UNIQUE (user_id, document_id, subtopic_id)
);

CREATE INDEX IF NOT EXISTS idx_learning_progress_user ON learning_progress(user_id);
CREATE INDEX IF NOT EXISTS idx_learning_progress_document ON learning_progress(document_id);
CREATE INDEX IF NOT EXISTS idx_learning_progress_subject_topic ON learning_progress(subject, topic);
CREATE INDEX IF NOT EXISTS idx_learning_progress_updated_at ON learning_progress(updated_at);
```

### Key Schema Properties:
- **Composite Unique Constraint**: `(user_id, document_id, subtopic_id)` prevents duplicate records and facilitates atomic `ON CONFLICT DO UPDATE` (UPSERT) or `ON CONFLICT DO NOTHING` (idempotent init).
- **Status Constraints**: Guaranteed `CHECK (status IN ('zero', 'partial', 'complete'))`.
- **Query Optimization**: Composite indexes tailored for student summary lookups and topic-level aggregation.

---

## 5. Stable Subtopic Identification Algorithm

**File**: `src/notes_mcp/progress/identifiers.py`

### Requirements Addressed:
1. **No Array-Index IDs**: IDs are never generated from `loop.index` or array positioning.
2. **Reordering Invariance**: Changing section order does not change subtopic IDs.
3. **Numbering Invariance**: Headings like `"1.1 Page Table Size Overhead"` and `"Page Table Size Overhead"` resolve to the exact same canonical slug.
4. **Duplicate Title Disambiguation**: Subtopics with identical titles under different parent sections are disambiguated by incorporating parent section context into the canonical key.
5. **Deterministic Hashing**:
   $$\text{Canonical Key} = \text{Subject} \parallel \text{Topic} \parallel \text{Parent Heading} \parallel \text{Clean Title}$$
   $$\text{Subtopic ID} = \texttt{sub\_} + \text{slug}(\text{Title})_{[:25]} + \texttt{\_} + \text{SHA256}(\text{Canonical Key})_{[:10]}$$

---

## 6. Business Logic & Progress Calculation

**File**: `src/notes_mcp/progress/service.py`

### Authoritative Calculation Formula:
$$\text{Completion Percentage} = \left(\frac{\text{Completed Subtopics}}{\text{Total Subtopics}}\right) \times 100$$
- **Partial subtopics (`partial`) do NOT count as completed**; they indicate topics requiring revision.
- Handled safely when $\text{Total Subtopics} = 0$, returning `0.0%`.
- Reconciles across regenerated document versions: deduplicates by `subtopic_id` across documents when aggregating topic-level or student-level progress.

---

## 7. FastMCP Tools Specification

**File**: `src/notes_mcp/progress/tools.py`

| Tool Name | Parameters | Returns | Description |
|---|---|---|---|
| `initialize_learning_progress` | `user_id: str`, `document_id: str` | `DocumentProgressResponse` | Idempotently initializes checkpoint records with status `zero`. Never overwrites existing progress. |
| `update_subtopic_progress` | `user_id: str`, `document_id: str`, `subtopic_id: str`, `status: str`, `revision_note: str = ""` | Updated `Checkpoint` | Validates status and existence, updates timestamp, and isolates by user ID. |
| `get_learning_progress` | `user_id: str`, `document_id: str` | `DocumentProgressResponse` | Returns checkpoints, completed/partial/zero counts, and completion %. |
| `get_topic_progress` | `user_id: str`, `subject: str`, `topic: str` | `TopicProgressResponse` | Aggregated progress across student documents for a specific topic without double-counting. |
| `get_student_learning_summary` | `user_id: str` | `StudentSummaryResponse` | Total subjects, topics, subtopics, overall coverage %, recently updated topics, and topics needing revision. |

All 11 tools (6 pre-existing + 5 new progress tools) are active on `notes_mcp.server.mcp`.

---

## 8. HTML Checkpoint Interface & Standalone Support

**Files**:
- `src/notes_mcp/progress/html_enhancer.py`
- `progress_templates/checkpoint.html`
- `progress_templates/checkpoint.js`

### Visual Indicators:
- **Zero** (`grey` / `#6c757d`): Not studied or not understood.
- **Partial** (`orange` / `#fd7e14`): Partially understood; requires revision.
- **Complete** (`green` / `#198754`): Understood / mastered by the student.

### Topic-Level Progress Summary:
A live summary banner is injected directly below the document header displaying:
- Total Subtopics
- Mastered count
- Needs Revision count
- Not Started count
- Dynamic animated progress bar and percentage display

### Standalone Behavior:
When an exported HTML file is opened directly in a browser (e.g. via `file:///` protocol or without an active backend):
- The document functions normally as a readable study guide.
- An alert banner is displayed: *"ℹ️ Standalone Mode: Progress changes are stored locally in your active browser view. Connect to the authenticated GATE Intelligent Tutor session for persistent portfolio tracking."*
- Unauthenticated browsers cannot overwrite student records in PostgreSQL.

---

## 9. HTTP API Integration Contract

When the main GATE application serves the HTML notes to an authenticated student, it exposes endpoints that communicate with the MCP Server:

### 1. Document Progress Retrieval
- **HTTP Method**: `GET`
- **Path**: `/api/progress/documents/{document_id}`
- **Security**: Derives `user_id` from the authenticated session token.
- **MCP Call**: `get_learning_progress(user_id=session.user_id, document_id=document_id)`

### 2. Checkpoint Update
- **HTTP Method**: `PUT`
- **Path**: `/api/progress/documents/{document_id}/checkpoints/{subtopic_id}`
- **Request Body**:
  ```json
  {
      "status": "complete",
      "revision_note": "Reviewed page table size calculation"
  }
  ```
- **Security**: Strict student isolation; browser-supplied `user_id` is rejected.
- **MCP Call**: `update_subtopic_progress(...)`

---

## 10. Automated Test Results

The entire test suite was executed and confirmed passing:

```text
============================= test session starts =============================
platform win32 -- Python 3.13.10, pytest-9.2.0, pluggy-1.7.0
rootdir: E:\Final year\edai\notes_gen_mcp_server
configfile: pyproject.toml
testpaths: tests
collected 40 items

tests\progress\test_html_enhancer.py .                                   [  2%]
tests\progress\test_identifiers.py ....                                  [ 12%]
tests\progress\test_repository.py .                                      [ 15%]
tests\progress\test_schemas.py ......                                    [ 30%]
tests\progress\test_service.py ..                                        [ 35%]
tests\progress\test_tools.py ..                                          [ 40%]
tests\test_diagram_renderer.py ...                                       [ 47%]
tests\test_export_markdown.py .                                          [ 50%]
tests\test_formula_renderer.py ....                                      [ 60%]
tests\test_image_processor.py ..                                         [ 65%]
tests\test_mcp_tools.py .                                                [ 67%]
tests\test_pdf_export.py ..                                              [ 72%]
tests\test_render.py ..                                                  [ 77%]
tests\test_schemas.py .....                                              [ 90%]
tests\test_validation.py ....                                            [100%]

============================= 40 passed in 18.59s =============================
```

- **16 New Feature Tests**: 100% passing (schemas, stable identifiers, repository idempotency and isolation, service calculation, MCP tools, and HTML enhancer).
- **24 Original Regression Tests**: 100% passing (diagrams, Markdown export, formulas, SSRF image validation, original MCP tools, PDF generation, HTML render, and schema validation).
