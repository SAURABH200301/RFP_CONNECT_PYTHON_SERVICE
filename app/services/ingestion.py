import logging
from app.db.session import get_pool
from app.services.parser import extract_pages
from app.services.chunker import chunk_pages
from app.services.embeddings import embed_documents

logger = logging.getLogger(__name__)


async def create_document_record(
    document_id: str,
    vendor_id: str | None,
    filename: str,
    rfp_id: str | None = None,
    product_id: str | None = None,
    document_type: str = "rfp_proposal",
    document_version: int = 1,
) -> None:
    pool = get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO rag.documents (
                document_id, rfp_id, vendor_id, product_id, document_type,
                document_version, filename, status
            )
            VALUES ($1, $2, $3, $4, $5, $6, $7, 'PROCESSING')
            ON CONFLICT (document_id) DO UPDATE
            SET rfp_id = EXCLUDED.rfp_id,
                product_id = EXCLUDED.product_id,
                document_type = EXCLUDED.document_type,
                status = 'PROCESSING',
                error_message = NULL,
                updated_at = NOW()
            """,
            document_id,
            rfp_id,
            vendor_id,
            product_id,
            document_type,
            document_version,
            filename,
        )


async def _mark_status(
    document_id: str,
    status: str,
    error_message: str | None = None,
) -> None:
    pool = get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE rag.documents
            SET status = $2,
                error_message = $3,
                updated_at = NOW()
            WHERE document_id = $1
            """,
            document_id,
            status,
            error_message,
        )

async def process_document(
    document_id: str,
    vendor_id: str | None,
    filename: str,
    file_bytes: bytes,
    content_type: str,
    rfp_id: str | None = None,
    product_id: str | None = None,
    document_type: str = "rfp_proposal",
    document_version: int = 1,
) -> None:
    try:
        # 1. Extract text page-by-page
        pages = extract_pages(file_bytes, content_type)
        if not pages:
            logger.warning(
                "Document ingestion produced no readable text document_id=%s rfp_id=%s product_id=%s",
                document_id,
                rfp_id,
                product_id,
            )
            await _mark_status(document_id, "FAILED", "No readable text found in document.")
            return

        # 2. Split into overlapping chunks with metadata
        chunks = chunk_pages(
            pages=pages,
            document_id=document_id,
            rfp_id=rfp_id,
            vendor_id=vendor_id,
            document_version=document_version,
        )
        if not chunks:
            logger.warning(
                "Document ingestion produced zero chunks document_id=%s rfp_id=%s product_id=%s",
                document_id,
                rfp_id,
                product_id,
            )
            await _mark_status(document_id, "FAILED", "Document produced zero chunks.")
            return

        # 3. Generate normalized 1536-dim Gemini embeddings
        texts = [c["content"] for c in chunks]
        embeddings = await embed_documents(texts)

        # 4. Bulk insert chunks + vectors inside a transaction
        rows = [
            (
                c["document_id"],
                rfp_id,
                c["vendor_id"],
                product_id,
                document_type,
                c["document_version"],
                c["page_number"],
                c["chunk_index"],
                c["content"],
                vec,
            )
            for c, vec in zip(chunks, embeddings)
        ]

        pool = get_pool()
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.executemany(
                    """
                    INSERT INTO rag.vendor_document_chunks (
                        document_id,
                        rfp_id,
                        vendor_id,
                        product_id,
                        document_type,
                        document_version,
                        page_number,
                        chunk_index,
                        content,
                        embedding
                    )
                    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10)
                    """,
                    rows,
                )
                await conn.execute(
                    """
                    UPDATE rag.documents
                    SET status = 'READY',
                        error_message = NULL,
                        updated_at = NOW()
                    WHERE document_id = $1
                    """,
                    document_id,
                )

        logger.info(
            "Indexed %s (%d chunks) for rfp=%s vendor=%s product=%s type=%s",
            document_id,
            len(rows),
            rfp_id,
            vendor_id,
            product_id,
            document_type,
        )

    except Exception as exc:
        logger.exception("Ingestion failed for %s", document_id)
        await _mark_status(document_id, "FAILED", str(exc)[:500])