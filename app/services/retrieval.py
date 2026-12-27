from app.db.session import get_pool

async def hybrid_search(
    allowed_vendor_ids: list[str],
    query_text: str,
    query_embedding: list[float],
    rfp_id: str | None = None,
    product_id: str | None = None,
    top_k: int = 6,
    rrf_k: int = 60,
) -> list[dict]:
    pool = get_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            WITH semantic AS (
                SELECT
                    id,
                    ROW_NUMBER() OVER (ORDER BY embedding <=> $1::vector) AS rank
                FROM rag.vendor_document_chunks
                WHERE vendor_id = ANY($3::text[])
                  AND (rfp_id IS NULL OR rfp_id = $2)
                  AND ($7::text IS NULL OR product_id = $7)
                ORDER BY embedding <=> $1::vector
                LIMIT 30
            ),
            lexical AS (
                SELECT
                    id,
                    ROW_NUMBER() OVER (
                        ORDER BY ts_rank_cd(tsv, plainto_tsquery('english', $4)) DESC
                    ) AS rank
                FROM rag.vendor_document_chunks
                WHERE vendor_id = ANY($3::text[])
                  AND (rfp_id IS NULL OR rfp_id = $2)
                  AND ($7::text IS NULL OR product_id = $7)
                  AND tsv @@ plainto_tsquery('english', $4)
                ORDER BY ts_rank_cd(tsv, plainto_tsquery('english', $4)) DESC
                LIMIT 30
            ),
            combined AS (
                SELECT
                    COALESCE(s.id, l.id) AS id,
                    COALESCE(1.0 / ($5 + s.rank), 0.0) +
                    COALESCE(1.0 / ($5 + l.rank), 0.0) AS rrf_score
                FROM semantic s
                FULL OUTER JOIN lexical l ON s.id = l.id
            )
            SELECT
                c.document_id,
                c.vendor_id,
                c.product_id,
                c.document_type,
                c.page_number,
                c.content,
                cb.rrf_score
            FROM combined cb
            JOIN rag.vendor_document_chunks c ON c.id = cb.id
            ORDER BY cb.rrf_score DESC
            LIMIT $6
            """,
            query_embedding,
            rfp_id,
            allowed_vendor_ids,
            query_text,
            rrf_k,
            top_k,
            product_id,
        )
    return [dict(r) for r in rows]