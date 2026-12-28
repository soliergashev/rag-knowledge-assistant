import ipaddress
import socket
from functools import lru_cache
from typing import Self
from urllib.parse import urlsplit

from pydantic import BaseModel, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ChatModel(BaseModel):
    id: str
    label: str
    # Served from LOCAL_BASE_URL instead of OpenRouter.
    local: bool = False


class Settings(BaseSettings):
    # Search, reranking and document labels. Not needed with LOCAL_ONLY.
    OPENAI_API_KEY: str = ""

    # Cloud chat models. Not needed with LOCAL_ONLY.
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    CHAT_MODEL: str = "anthropic/claude-haiku-5.5"
    # Models users can choose in the chat. CHAT_MODEL is the default.
    CHAT_MODELS: list[ChatModel] = [
        ChatModel(id="anthropic/claude-haiku-5.5", label="Claude Haiku 5.5"),
        ChatModel(id="openai/gpt-6-luna", label="GPT-6 Luna"),
        ChatModel(id="rag-qwen3.5", label="Qwen 3.5 9B", local=True),
        ChatModel(id="rag-gemma4", label="Gemma 4 E4B", local=True),
    ]
    # Ollama, or any other server with an OpenAI-compatible API.
    LOCAL_BASE_URL: str = "http://localhost:11434/v1"
    LOCAL_API_KEY: str = "local"
    # Index documents, search and label them with local models instead of OpenAI.
    # Documents indexed before a change must be reprocessed in the library.
    LOCAL_SEARCH: bool = False
    LOCAL_EMBEDDING_MODEL: str = "qwen3-embedding:0.6b"
    LOCAL_EMBEDDING_QUERY_PREFIX: str = (
        "Instruct: Given a web search query, retrieve relevant passages that answer the "
        "query\nQuery: "
    )
    LOCAL_METADATA_MODEL: str = "rag-gemma4"
    # Never contact a cloud AI service or LangSmith. Includes LOCAL_SEARCH.
    LOCAL_ONLY: bool = False
    MAX_TOOL_TURNS: int = 3
    # Per model call. OpenRouter reserves credit for the longest possible answer,
    # so with no limit a small balance is refused after a few parallel requests.
    CHAT_MAX_TOKENS: int = 4000

    METADATA_MODEL: str = "gpt-4o-mini"

    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIM: int = 1536
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200
    RETRIEVAL_TOP_K: int = 5
    # Chunks fetched for reranking. Set to RETRIEVAL_TOP_K to turn reranking off.
    RERANK_CANDIDATES: int = 20
    RERANK_MODEL: str = "gpt-4o-mini"
    # Local chat models get more passages, in similarity order. In the benchmark, small
    # local models ranked passages worse than the vector search already does.
    LOCAL_RETRIEVAL_TOP_K: int = 10

    # Documents processed at the same time, by each running backend.
    INGESTION_WORKERS: int = 2
    STORAGE_BUCKET: str = "documents"
    MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024  # 5 MiB
    # The document API. Requests are counted per key, by each running backend.
    API_REQUESTS_PER_MINUTE: int = 60
    MAX_DOCUMENTS_PER_WORKSPACE: int = 1000
    ALLOWED_EXTENSIONS: list[str] = [".md", ".txt", ".pdf", ".docx", ".html", ".htm"]

    SUPABASE_URL: str
    SUPABASE_ANON_KEY: str
    SUPABASE_SERVICE_ROLE_KEY: str
    SUPABASE_JWT_SECRET: str | None = None

    LANGSMITH_API_KEY: str | None = None
    LANGSMITH_PROJECT: str = "rag-knowledge-assistant"
    LANGSMITH_TRACING: bool = True

    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    # Off: only the first account gets a workspace. Everyone else needs an invitation,
    # so strangers who sign up cannot use the app or its AI credit.
    ALLOW_NEW_WORKSPACES: bool = True

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def use_local_search(self) -> bool:
        return self.LOCAL_SEARCH or self.LOCAL_ONLY

    @model_validator(mode="after")
    def _check_ai_services(self) -> Self:
        if self.LOCAL_ONLY:
            _require_private_address(self.LOCAL_BASE_URL)
            names = [m.id for m in self.CHAT_MODELS if m.local]
            if not names:
                raise ValueError("LOCAL_ONLY needs at least one local model in CHAT_MODELS")
            for name in [*names, self.LOCAL_EMBEDDING_MODEL, self.LOCAL_METADATA_MODEL]:
                if name.endswith(("-cloud", ":cloud")):
                    raise ValueError(f"LOCAL_ONLY is on, but {name} runs in Ollama's cloud")
        elif not self.OPENAI_API_KEY or not self.OPENROUTER_API_KEY:
            raise ValueError(
                "Set OPENAI_API_KEY and OPENROUTER_API_KEY, or LOCAL_ONLY=true to use "
                "only local models"
            )
        return self


def _require_private_address(url: str) -> None:
    host = urlsplit(url).hostname or ""
    try:
        found = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except OSError as e:
        raise ValueError(f"LOCAL_ONLY is on, but LOCAL_BASE_URL has an unknown host: {host}") from e
    if not all(ipaddress.ip_address(str(ip).split("%")[0]).is_private for ip in found):
        raise ValueError(f"LOCAL_ONLY is on, but LOCAL_BASE_URL is a public address: {host}")


@lru_cache
def get_settings() -> Settings:
    return Settings()
