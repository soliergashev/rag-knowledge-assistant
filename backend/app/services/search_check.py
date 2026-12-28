"""Catch answers from models that skip the document search.

Small open models sometimes reply "I searched and found nothing" without searching.
Ollama cannot force a tool call, so the app asks a separate, narrower question and
runs the search itself when one was needed.
"""

import logging
from collections.abc import Callable, Iterator
from typing import Literal

from langsmith import traceable
from openai import OpenAI
from pydantic import BaseModel

from app.services.history_service import without_searches

logger = logging.getLogger(__name__)

_PROMPT = (
    "Sort the user's last message to a document assistant into one kind:\n"
    "- small_talk: only a greeting, thanks, praise, or goodbye.\n"
    "- edit_answer: asks to shorten, rewrite, translate, or reformat the assistant's "
    "previous answer.\n"
    "- question: everything else. Any question or request for information, on any topic, "
    "including the user's own work, projects, plans, and files, or a doubt about an "
    "earlier answer.\n"
    "If unsure, choose question. For a question, also write a search query that makes "
    "sense without the conversation. Otherwise leave the query empty."
)
_RECENT_MESSAGES = 4


class SearchDecision(BaseModel):
    kind: Literal["small_talk", "edit_answer", "question"]
    query: str


@traceable(run_type="chain", name="missing_search")
def missing_search(
    client: OpenAI,
    *,
    history: list[dict],
    user_input: str,
    model: str,
    reasoning_effort: str | None,
) -> str | None:
    """The query that should have been searched, or None if no search was needed."""
    recent = without_searches(history)[-_RECENT_MESSAGES:]
    transcript = "\n".join(f"{m['role']}: {m['content']}" for m in recent)
    try:
        completion = client.chat.completions.parse(
            model=model,
            temperature=0,
            max_tokens=200,
            response_format=SearchDecision,
            messages=[
                {"role": "system", "content": _PROMPT},
                {
                    "role": "user",
                    "content": f"Conversation:\n{transcript}\n\nLast message: {user_input}",
                },
            ],
            **({"reasoning_effort": reasoning_effort} if reasoning_effort else {}),
        )
        decision = completion.choices[0].message.parsed
    except Exception:
        logger.exception("search check failed; keeping the model's reply")
        return None
    if decision is None or decision.kind != "question":
        return None
    return decision.query.strip() or user_input


def with_search_check(
    start: Callable[[str | None], Iterator[dict]], missing: Callable[[], str | None]
) -> Iterator[dict]:
    """Run `start(None)`, and `start(query)` instead if a needed search was skipped.

    Text is held back until a search starts, so a false claim is never shown.
    """
    pending: list[dict] = []
    events = start(None)
    for event in events:
        if event["type"] == "delta":
            pending.append(event)
        elif event["type"] in ("tool_start", "error"):
            yield from pending
            yield event
            yield from events
            return
    query = missing()
    yield from start(query) if query else pending
