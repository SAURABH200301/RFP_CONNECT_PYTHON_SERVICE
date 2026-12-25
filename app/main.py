from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api.v1 import documents, query
from app.db.session import init_db_pool, close_db_pool
from app.core.logging_config import configure_logging, log_http_request

configure_logging()
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Service startup beginning")
    await init_db_pool()
    logger.info("Database pool initialized")
    try:
        yield
    finally:
        await close_db_pool()
        logger.info("Database pool closed")


app = FastAPI(title="RFP RAG Service", version="0.1.0", lifespan=lifespan)

@app.middleware("http")
async def request_logging_middleware(request, call_next):
    return await log_http_request(request, call_next)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.app_backend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health_check():
    return {"status": "ok"}


app.include_router(
    documents.router,
    prefix="/v1",
)
app.include_router(
    query.router,
    prefix="/v1",
)