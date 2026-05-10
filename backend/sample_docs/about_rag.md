# About Retrieval-Augmented Generation (RAG)

Retrieval-Augmented Generation (RAG) is an architecture pattern for building
LLM applications that need to ground their answers in a specific knowledge base.
Instead of relying solely on the model's training data, a RAG system retrieves
relevant documents at query time and supplies them as context to the LLM.

## Why RAG

LLMs have three well-known limitations that RAG addresses directly:

1. **Knowledge cutoff** — a model only knows what was in its training corpus.
   RAG injects fresh, private, or proprietary documents at runtime.
2. **Hallucination** — without grounding, models will fabricate plausible-sounding
   but wrong answers. RAG forces answers to be supported by retrieved evidence.
3. **Attribution** — RAG returns the source documents alongside the answer, so
   users can verify claims and follow up.

## The Core Pipeline

A minimal RAG pipeline has four stages:

1. **Ingestion** — split documents into chunks, generate vector embeddings, and
   store them in a vector database.
2. **Retrieval** — embed the user's query and find the most similar chunks.
3. **Augmentation** — build a prompt that includes the retrieved chunks as context.
4. **Generation** — call the LLM with the augmented prompt and return its response.

Production RAG systems extend this with reranking, hybrid search (vector +
keyword), metadata filtering, and agentic patterns where the LLM decides when
and how to search.
