from pydantic import BaseModel, Field


class QueryRequest(BaseModel):
    rfpId: str
    allowedVendorIds: list[str] = Field(..., min_length=1)
    question: str = Field(..., min_length=3)
    topK: int = Field(default=6, ge=1, le=20)


class SourceCitation(BaseModel):
    documentId: str
    vendorId: str
    pageNumber: int
    snippet: str
    score: float


class QueryResponse(BaseModel):
    answer: str
    sources: list[SourceCitation]