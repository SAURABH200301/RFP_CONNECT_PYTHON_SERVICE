import uuid
import logging
from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile, status
from app.db.session import get_pool
from app.services.ingestion import create_document_record, process_document

router = APIRouter(prefix="/documents", tags=["documents"])
logger = logging.getLogger(__name__)

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    rfp_id: str = Form(...),
    vendor_id: str = Form(...),
    file: UploadFile = File(...),
):
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        logger.warning( 
            "Document upload rejected rfp_id=%s vendor_id=%s reason=unsupported_content_type content_type=%s",
            rfp_id,
            vendor_id,
            file.content_type,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF and DOCX files are supported.",
        )

    file_bytes = await file.read()
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        logger.warning(
            "Document upload rejected rfp_id=%s vendor_id=%s reason=file_too_large size_bytes=%d",
            rfp_id,
            vendor_id,
            len(file_bytes),
        )
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds 15 MB limit.",
        )

    document_id = f"doc_{uuid.uuid4().hex[:12]}"
    filename = file.filename or "upload"

    # Create the tracking row BEFORE returning 202 so GET immediately finds it
    await create_document_record(
        document_id=document_id,
        rfp_id=rfp_id,
        vendor_id=vendor_id,
        filename=filename,
    )
    logger.info(
        "Document upload accepted document_id=%s rfp_id=%s vendor_id=%s filename=%s",
        document_id,
        rfp_id,
        vendor_id,
        filename,
    )

    background_tasks.add_task(
        process_document,
        document_id=document_id,
        rfp_id=rfp_id,
        vendor_id=vendor_id,
        filename=filename,
        file_bytes=file_bytes,
        content_type=file.content_type,
    )

    return {
        "documentId": document_id,
        "rfpId": rfp_id,
        "vendorId": vendor_id,
        "filename": filename,
        "status": "PROCESSING",
    }


@router.get("/{document_id}")
async def get_document_status(document_id: str):
    pool = get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                d.document_id,
                d.rfp_id,
                d.vendor_id,
                d.document_version,
                d.status,
                d.error_message,
                d.updated_at,
                COUNT(c.id) AS chunk_count
            FROM rag.documents d
            LEFT JOIN rag.vendor_document_chunks c
                ON c.document_id = d.document_id
               AND c.document_version = d.document_version
            WHERE d.document_id = $1
            GROUP BY d.document_id
            """,
            document_id,
        )

    if not row:
        logger.warning("Document status lookup returned not_found document_id=%s", document_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )

    return {
        "documentId": row["document_id"],
        "rfpId": row["rfp_id"],
        "vendorId": row["vendor_id"],
        "documentVersion": row["document_version"],
        "status": row["status"],
        "chunkCount": row["chunk_count"],
        "error": row["error_message"],
        "updatedAt": row["updated_at"].isoformat(),
    }