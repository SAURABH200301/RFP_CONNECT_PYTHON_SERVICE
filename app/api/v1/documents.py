import uuid
import logging
import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, HttpUrl
from app.core.auth import verify_service_token
from app.db.session import get_pool
from app.services.ingestion import create_document_record, process_document, _mark_status

router = APIRouter(prefix="/documents", tags=["documents"])
logger = logging.getLogger(__name__)

ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
MAX_FILE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB


# Request model for Node.js (S3 presigned URL ingestion)
class DocumentIngestRequest(BaseModel):
    documentId: str
    vendorId: str | None = None
    filename: str
    contentType: str
    fileUrl: HttpUrl
    rfpId: str | None = None
    productId: str | None = None
    documentType: str = "rfp_proposal"
    documentVersion: int = 1


async def download_and_process(payload: DocumentIngestRequest) -> None:
    try:
        async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
            resp = await client.get(str(payload.fileUrl))
            resp.raise_for_status()
            file_bytes = resp.content

        if len(file_bytes) > MAX_FILE_SIZE_BYTES:
            raise ValueError("File exceeds 15 MB limit.")

        await process_document(
            document_id=payload.documentId,
            vendor_id=payload.vendorId,
            rfp_id=payload.rfpId,
            product_id=payload.productId,
            document_type=payload.documentType,
            filename=payload.filename,
            file_bytes=file_bytes,
            content_type=payload.contentType,
            document_version=payload.documentVersion,
        )
    except Exception as exc:
        logger.exception("URL ingestion failed document_id=%s", payload.documentId)
        await _mark_status(payload.documentId, "FAILED", str(exc)[:500])


# 1. Node.js -> Python (S3 presigned URL ingestion)
@router.post(
    "",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_service_token)],
)
async def ingest_document_from_url(
    payload: DocumentIngestRequest,
    background_tasks: BackgroundTasks,
):
    if payload.contentType not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF and DOCX files are supported.",
        )

    await create_document_record(
        document_id=payload.documentId,
        vendor_id=payload.vendorId,
        rfp_id=payload.rfpId,
        product_id=payload.productId,
        document_type=payload.documentType,
        filename=payload.filename,
        document_version=payload.documentVersion,
    )

    background_tasks.add_task(download_and_process, payload)

    return {
        "documentId": payload.documentId,
        "rfpId": payload.rfpId,
        "vendorId": payload.vendorId,
        "productId": payload.productId,
        "documentType": payload.documentType,
        "status": "PROCESSING",
    }


# 2. Direct file upload (for Swagger testing)
@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    vendor_id: str = Form(...),
    rfp_id: str | None = Form(default=None),
    product_id: str | None = Form(default=None),
    document_type: str = Form(default="rfp_proposal"),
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

    await create_document_record(
        document_id=document_id,
        vendor_id=vendor_id,
        rfp_id=rfp_id,
        product_id=product_id,
        document_type=document_type,
        filename=filename,
    )
    logger.info(
        "Document upload accepted document_id=%s rfp_id=%s vendor_id=%s product_id=%s filename=%s",
        document_id,
        rfp_id,
        vendor_id,
        product_id,
        filename,
    )

    background_tasks.add_task(
        process_document,
        document_id=document_id,
        vendor_id=vendor_id,
        rfp_id=rfp_id,
        product_id=product_id,
        document_type=document_type,
        filename=filename,
        file_bytes=file_bytes,
        content_type=file.content_type,
    )

    return {
        "documentId": document_id,
        "rfpId": rfp_id,
        "vendorId": vendor_id,
        "productId": product_id,
        "documentType": document_type,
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
                d.product_id,
                d.document_type,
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
        "productId": row["product_id"],
        "documentType": row["document_type"],
        "documentVersion": row["document_version"],
        "status": row["status"],
        "chunkCount": row["chunk_count"],
        "error": row["error_message"],
        "updatedAt": row["updated_at"].isoformat(),
    }


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: str) -> Response:
    pool = get_pool()
    async with pool.acquire() as conn:
        deleted_document_id = await conn.fetchval(
            """
            DELETE FROM rag.documents
            WHERE document_id = $1
            RETURNING document_id
            """,
            document_id,
        )

    if deleted_document_id is None:
        logger.warning("Document deletion returned not_found document_id=%s", document_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document '{document_id}' not found",
        )

    logger.info("Document deleted document_id=%s", document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)