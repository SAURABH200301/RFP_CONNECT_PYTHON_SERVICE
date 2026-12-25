import asyncio
from google import genai
from app.core.config import settings
from google.genai import types
from app.services.embeddings import get_gemini_client

LLM_MODEL = settings.llm_model


def _generate_sync(question: str, chunks: list[dict]) -> str:
    client = get_gemini_client()

    context_blocks = [
        f"[Source {idx} | doc={c['document_id']} | vendor={c['vendor_id']} | page={c['page_number']}]\n{c['content']}"
        for idx, c in enumerate(chunks, start=1)
    ]
    context = "\n\n".join(context_blocks)

    prompt = (
        f"Context excerpts from vendor RFP proposals:\n\n{context}\n\n"
        f"Question: {question}"
    )

    resp = client.models.generate_content(
        model=LLM_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=(
                "You are an RFP analysis assistant. Answer ONLY using the provided "
                "context excerpts. Cite the document ID and page number for every claim. "
                "If the answer is not in the excerpts, say you could not find it in the "
                "provided proposals."
            ),
            temperature=settings.model_temperature,
        ),
    )
    return resp.text or "No answer generated."


async def generate_grounded_answer(question: str, chunks: list[dict]) -> str:
    return await asyncio.to_thread(_generate_sync, question, chunks)