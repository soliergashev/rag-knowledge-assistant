# Local models

With [Ollama](https://ollama.com) running, install one or both models from the `backend` folder:

```bash
ollama create rag-gemma4 -f local_models/gemma4.Modelfile
ollama create rag-qwen3.5 -f local_models/qwen3.5.Modelfile
```

The first command for a model downloads it (6 to 10 GB). They then appear in the chat's model menu.

The files only raise the context length to 16k tokens. Ollama's default can be as low as 4k, which silently cuts off the passages this app sends.

**What stays on your computer:** with a local model, the question, passages and answer are processed locally, including reranking. Search still sends each question to OpenAI for its embedding, and uploads still use OpenAI for embeddings and labels. If LangSmith tracing is on, traces go to LangSmith.

Another OpenAI-compatible server, such as vLLM, works too: set `LOCAL_BASE_URL` and list its models in `CHAT_MODELS`.
