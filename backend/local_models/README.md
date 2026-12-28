# Local models

**Experimental.** In the [benchmark](../benchmark), both models answered 34 of 42 questions correctly, against 39 to 41 for the best cloud models. Check important answers against their sources.

With [Ollama](https://ollama.com) running, install one or both models from the `backend` folder:

```bash
ollama create rag-gemma4 -f local_models/gemma4.Modelfile
ollama create rag-qwen3.5 -f local_models/qwen3.5.Modelfile
```

The first command for a model downloads it (6 to 10 GB). They then appear in the chat's model menu.

The files only raise the context length to 16k tokens. Ollama's default can be as low as 4k, which silently cuts off the passages this app sends.

## Local search

A local chat model alone does not keep data in house: OpenAI still receives search queries and uploaded text, to index, search and label documents. To do that locally too, install the search model:

```bash
ollama pull qwen3-embedding:0.6b
```

Then set one of these in `.env` and restart the backend:

| Setting | Effect |
|---|---|
| `LOCAL_SEARCH=true` | Documents are indexed, searched and labeled locally. Users can still choose a cloud chat model, which then receives their question and the passages found. |
| `LOCAL_ONLY=true` | Also removes cloud chat models, turns LangSmith tracing off, and needs no OpenAI or OpenRouter key. The app refuses to start if `LOCAL_BASE_URL` is a public address or a listed model runs in Ollama's cloud. |

Vectors from different models cannot be compared, so documents indexed before the change show **Needs reprocessing** in the library and are not searched until you reprocess them there. To do all of them at once, preview first and then apply:

```bash
python -m scripts.rebuild_chunks
python -m scripts.rebuild_chunks --apply
```

`LOCAL_ONLY` covers AI services only. Files, text and chats are stored in your Supabase project, so host Supabase yourself if they must stay in house as well.

## Other servers

Another OpenAI-compatible server, such as vLLM, works too: set `LOCAL_BASE_URL` and list its models in `CHAT_MODELS`.
