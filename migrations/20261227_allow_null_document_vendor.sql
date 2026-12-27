ALTER TABLE rag.documents
    ALTER COLUMN vendor_id DROP NOT NULL;

ALTER TABLE rag.vendor_document_chunks
    ALTER COLUMN vendor_id DROP NOT NULL;
