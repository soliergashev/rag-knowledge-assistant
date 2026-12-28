import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import chat, documents, health, messages, models, threads, workspace
from app.routers.document_api import api as document_api
from app.services.ingestion_service import process_document
from app.services.processing_queue import start_workers, stop_workers
from app.tracing import init_tracing

logging.basicConfig(level=logging.INFO)
# One line per request to Supabase, also when the workers find nothing to do.
logging.getLogger("httpx").setLevel(logging.WARNING)

init_tracing()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    start_workers(process_document)
    yield
    await run_in_threadpool(stop_workers)


app = FastAPI(title="RAG Knowledge Assistant", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(threads.router)
app.include_router(chat.router)
app.include_router(messages.router)
app.include_router(models.router)
app.include_router(documents.router)
app.include_router(workspace.router)
app.include_router(workspace.invitations_router)
# Separate, so that its reference page (/api/v1/docs) lists only the public calls.
app.mount("/api/v1", document_api)
