import logging
from fastapi import APIRouter, HTTPException, status
from app.schemas.query import QueryRequest, QueryResponse, SourceCitation
from app.services.embeddings import embed_query
from app.services.retrieval import hybrid_search
from app.services.llm import generate_grounded_answer

router = APIRouter(prefix="/query", tags=["query"])
logger = logging.getLogger(__name__)


@router.post("", response_model=QueryResponse)
async def query_rfp_documents(payload: QueryRequest):
    try:
        logger.info(
            "RFP query started rfp_id=%s vendor_count=%d top_k=%d",
            payload.rfpId,
            len(payload.allowedVendorIds),
            payload.topK,
        )
        query_embedding = await embed_query(payload.question)

        chunks = await hybrid_search(
            rfp_id=payload.rfpId,
            allowed_vendor_ids=payload.allowedVendorIds,
            query_text=payload.question,
            query_embedding=query_embedding,
            top_k=payload.topK,
        )

        if not chunks:
            logger.warning(
                "RFP query returned no relevant chunks rfp_id=%s",
                payload.rfpId,
            )
            return QueryResponse(
                answer="No relevant information was found in the allowed vendor proposals.",
                sources=[],
            )

        answer = await generate_grounded_answer(
            question=payload.question,
            chunks=chunks,
        )

        sources = [
            SourceCitation(
                documentId=c["document_id"],
                vendorId=c["vendor_id"],
                pageNumber=c["page_number"],
                snippet=c["content"][:300],
                score=round(float(c["rrf_score"]), 4),
            )
            for c in chunks
        ]

        logger.info(
            "RFP query completed rfp_id=%s chunk_count=%d",
            payload.rfpId,
            len(chunks),
        )
        return QueryResponse(answer=answer, sources=sources)
    except HTTPException:
        raise
    except Exception:
        logger.exception("RFP query failed rfp_id=%s", payload.rfpId)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to process the RFP query.",
        )