def chunk_pages(
    pages: list[dict],
    document_id: str,
    rfp_id: str | None,
    vendor_id: str | None,
    document_version: int = 1,
    chunk_size: int = 1600,   # ~400 tokens
    chunk_overlap: int = 250, # ~60 tokens
) -> list[dict]:
    chunks: list[dict] = []
    chunk_index = 0

    for page in pages:
        text = page["text"]
        page_number = page["page_number"]
        start = 0

        while start < len(text):
            end = min(start + chunk_size, len(text))

            if end < len(text):
                for sep in ("\n\n", "\n", ". ", " "):
                    split_at = text.rfind(sep, start, end)
                    if split_at > start + (chunk_size // 2):
                        end = split_at + len(sep)
                        break

            content = text[start:end].strip()
            if content:
                chunks.append(
                    {
                        "document_id": document_id,
                        "rfp_id": rfp_id,
                        "vendor_id": vendor_id,
                        "document_version": document_version,
                        "page_number": page_number,
                        "chunk_index": chunk_index,
                        "content": content,
                    }
                )
                chunk_index += 1

            if end >= len(text):
                break
            start = max(end - chunk_overlap, start + 1)

    return chunks