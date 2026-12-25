import asyncio
import math
from app.core.config import settings
from google import genai
from google.genai import types

_client: genai.Client | None = None
EMBEDDING_MODEL = settings.embedding_model
EMBEDDING_DIM = 1536


def get_gemini_client() -> genai.Client:
    global _client
    if _client is None:
        api_key = settings.gemini_api_key
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not set in environment")
        _client = genai.Client(api_key=api_key)
    return _client


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vec))
    return [x / norm for x in vec] if norm > 0 else vec


def _embed_sync(texts: list[str], task_type: str, batch_size: int = 100) -> list[list[float]]:
    client = get_gemini_client()
    all_embeddings: list[list[float]] = []

    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        resp = client.models.embed_content(
            model=EMBEDDING_MODEL,
            contents=batch,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=EMBEDDING_DIM,
            ),
        )
        if resp.embeddings is None:
            raise RuntimeError("Embedding API returned no embeddings")
        for item in resp.embeddings:
            if item.values is None:
                raise RuntimeError("Embedding API returned an embedding with no values")
            all_embeddings.append(_normalize(list(item.values)))

    return all_embeddings


async def embed_documents(texts: list[str]) -> list[list[float]]:
    return await asyncio.to_thread(_embed_sync, texts, "RETRIEVAL_DOCUMENT")


async def embed_query(text: str) -> list[float]:
    vectors = await asyncio.to_thread(_embed_sync, [text], "RETRIEVAL_QUERY")
    return vectors[0]