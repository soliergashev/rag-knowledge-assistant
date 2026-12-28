import os
import sys
from pathlib import Path

# Make `app` importable when running pytest from repo root or backend/.
sys.path.insert(0, str(Path(__file__).parent.parent))

# Provide fake env vars so `Settings()` can construct in unit tests.
os.environ.setdefault("OPENAI_API_KEY", "sk-test")
os.environ.setdefault("OPENROUTER_API_KEY", "sk-or-test")
os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "anon-test")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "srv-test")
os.environ.setdefault("LANGSMITH_TRACING", "false")
os.environ["INGESTION_WORKERS"] = "0"
