import asyncio
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.api.v1 import documents


def test_document_ingest_request_allows_buyer_document_without_vendor():
    payload = documents.DocumentIngestRequest(
        documentId="doc_123",
        filename="buyer-rfp.pdf",
        contentType="application/pdf",
        fileUrl="https://example.com/buyer-rfp.pdf",
        rfpId="rfp_123",
        documentType="buyer_rfp",
    )

    assert payload.vendorId is None


class _Pool:
    def __init__(self, connection):
        self.connection = connection

    def acquire(self):
        return self

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, _exc_type, _exc_value, _traceback):
        return None


def test_delete_document_returns_no_content(monkeypatch):
    connection = AsyncMock()
    connection.fetchval.return_value = "doc_123"
    monkeypatch.setattr(documents, "get_pool", lambda: _Pool(connection))

    response = asyncio.run(documents.delete_document("doc_123"))

    assert response.status_code == 204
    connection.fetchval.assert_awaited_once()
    assert "DELETE FROM rag.documents" in connection.fetchval.call_args.args[0]
    assert connection.fetchval.call_args.args[1] == "doc_123"


def test_delete_document_returns_not_found(monkeypatch):
    connection = AsyncMock()
    connection.fetchval.return_value = None
    monkeypatch.setattr(documents, "get_pool", lambda: _Pool(connection))

    with pytest.raises(HTTPException) as error:
        asyncio.run(documents.delete_document("missing"))

    assert error.value.status_code == 404
