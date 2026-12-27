-- 1. Enable pgvector extension
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. Create dedicated schema for RAG data
CREATE SCHEMA IF NOT EXISTS rag;

-- 3. Document status tracking table
CREATE TABLE IF NOT EXISTS rag.documents (
    document_id      TEXT PRIMARY KEY,
    rfp_id           TEXT,
    vendor_id        TEXT,
    product_id       TEXT,
    document_type    TEXT NOT NULL DEFAULT 'rfp_proposal',
    document_version INT NOT NULL DEFAULT 1,
    filename         TEXT,
    status           TEXT NOT NULL DEFAULT 'PROCESSING', -- PROCESSING | READY | FAILED
    error_message    TEXT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. Chunks + embeddings + full-text search vector
CREATE TABLE IF NOT EXISTS rag.vendor_document_chunks (
    id               BIGSERIAL PRIMARY KEY,
    document_id      TEXT NOT NULL REFERENCES rag.documents(document_id) ON DELETE CASCADE,
    rfp_id           TEXT,
    vendor_id        TEXT,
    product_id       TEXT,
    document_type    TEXT NOT NULL DEFAULT 'rfp_proposal',
    document_version INT NOT NULL DEFAULT 1,
    page_number      INT NOT NULL,
    chunk_index      INT NOT NULL,
    content          TEXT NOT NULL,
    embedding        vector(1536) NOT NULL, -- OpenAI text-embedding-3-small
    tsv              tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 5. Filter & search indexes
CREATE INDEX IF NOT EXISTS idx_chunks_rfp_vendor
    ON rag.vendor_document_chunks (rfp_id, vendor_id);

CREATE INDEX IF NOT EXISTS idx_chunks_doc_version
    ON rag.vendor_document_chunks (document_id, document_version);

CREATE INDEX IF NOT EXISTS idx_chunks_vendor_product
    ON rag.vendor_document_chunks (vendor_id, product_id);

CREATE INDEX IF NOT EXISTS idx_chunks_vendor_type
    ON rag.vendor_document_chunks (vendor_id, document_type);

CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw
    ON rag.vendor_document_chunks
    USING hnsw (embedding vector_cosine_ops);

CREATE INDEX IF NOT EXISTS idx_chunks_tsv_gin
    ON rag.vendor_document_chunks
    USING gin (tsv);