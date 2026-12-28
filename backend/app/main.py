import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import chat, documents, health, messages, models, threads, workspace
from app.tracing import init_tracing

logging.basicConfig(level=logging.INFO)

init_tracing()

app = FastAPI(title="RAG Knowledge Assistant")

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
