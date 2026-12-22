-- Migration: create_learning_progress.sql
-- Description: Creates the learning_progress table and associated indexes for GATE Intelligent Tutoring System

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
