from functools import lru_cache

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class ChatModel(BaseModel):
    id: str
    label: str
    # Served from LOCAL_BASE_URL instead of OpenRouter.
    local: bool = False


class Settings(BaseSettings):
    OPENAI_API_KEY: str

    OPENROUTER_API_KEY: str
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

    STORAGE_BUCKET: str = "documents"
    MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024  # 5 MiB
    ALLOWED_EXTENSIONS: list[str] = [".md", ".txt", ".pdf", ".docx", ".html", ".htm"]

    SUPABASE_URL: str
    SUPABASE_ANON_KEY: str
    SUPABASE_SERVICE_ROLE_KEY: str
    SUPABASE_JWT_SECRET: str | None = None

    LANGSMITH_API_KEY: str | None = None
    LANGSMITH_PROJECT: str = "rag-knowledge-assistant"
    LANGSMITH_TRACING: bool = True

    CORS_ORIGINS: list[str] = ["http://localhost:5173"]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
