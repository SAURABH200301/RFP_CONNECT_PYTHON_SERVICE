-- 1. Update rag.documents
ALTER TABLE rag.documents
    ALTER COLUMN rfp_id DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS product_id TEXT,
    ADD COLUMN IF NOT EXISTS document_type TEXT NOT NULL DEFAULT 'rfp_proposal';
    -- e.g. 'rfp_proposal' | 'capability_statement' | 'certificate' | 'product_catalog' | 'brochure'

-- 2. Update rag.vendor_document_chunks
ALTER TABLE rag.vendor_document_chunks
    ALTER COLUMN rfp_id DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS product_id TEXT,
    ADD COLUMN IF NOT EXISTS document_type TEXT NOT NULL DEFAULT 'rfp_proposal';

-- 3. Add a fast index for vendor + product lookups (when rfp_id is NULL)
CREATE INDEX IF NOT EXISTS idx_chunks_vendor_product
    ON rag.vendor_document_chunks (vendor_id, product_id);

-- 4. Index for filtering by vendor_id + document_type
CREATE INDEX IF NOT EXISTS idx_chunks_vendor_type
    ON rag.vendor_document_chunks (vendor_id, document_type);