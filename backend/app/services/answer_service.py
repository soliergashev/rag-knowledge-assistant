"""Answer modes: documents only, or documents first with a general AI fallback.

Every answer gets an explicit origin, decided from what the backend did:
  - "documents": the answer cites at least one retrieved passage
  - "not_found": documents were searched and nothing was cited
  - "general":   a separate call without documents wrote the answer
  - None:        no search ran (small talk), or the search itself failed
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Literal

from openai import OpenAI

from app.services.chat_service import SYSTEM_PROMPT, stream_chat
from app.services.citation_service import Citations
from app.services.history_service import has_general_answer, without_searches
from app.services.search_check import missing_search, with_search_check

AnswerMode = Literal["documents", "auto"]
Origin = Literal["documents", "general", "not_found"]

GENERAL_PROMPT = (
    "The user's uploaded documents did not contain an answer to their question, and the "
    "app already tells them so. Answer from general knowledge, briefly and directly. Say "
    "when something varies by provider, place, or date, or when you are unsure. Never "
    "claim that a statement comes from the user's documents and never use bracketed "
    "source numbers."
)

# Only for chats that contain a fallback answer. Without it, the model takes that
# answer for its own rule-breaking and apologizes for it.
FALLBACK_NOTE = (
    " This conversation contains an answer from general knowledge. The user turned on a "
    "mode that allows this, the app wrote that answer in a separate step, and the user saw "
    "it labeled as general AI. It was not a mistake, so do not apologize for it or take it "
    "back. If asked, say it came from general knowledge. Your own answers still follow the "
    "rules above. Reply to thanks in one short sentence."
)


@dataclass
class Answer:
    """What has been shown to the user so far; readable at any point."""

    text: str = ""
    origin: Origin | None = None


def stream_answer(
    chat_client: OpenAI,
    *,
    answer: Answer,
    mode: AnswerMode,
    citations: Citations,
    search: Callable[[dict], dict],
    search_tool: dict,
    history: list[dict],
    user_input: str,
    model: str,
    max_tool_turns: int,
    max_tokens: int,
    reasoning_effort: str | None = None,
    check_search: bool = False,
) -> Iterator[dict]:
    """Yield stream events and keep `answer` up to date.

    In auto mode, text is held back until it cites a passage. Otherwise the user
    would see "not found" and then watch it be replaced by the fallback answer.
    `check_search` is for models that cannot be trusted to search when they should.
    """
    searched = failed = False

    def tracked_search(args: dict) -> dict:
        nonlocal searched, failed
        searched = True
        try:
            return search(args)
        except Exception:
            failed = True
            raise

    held: list[str] = []
    holding = mode == "auto"

    def show(text: str) -> dict:
        answer.text += text
        return {"type": "delta", "content": text}

    def ask(first_query: str | None = None) -> Iterator[dict]:
        return stream_chat(
            chat_client,
            history=history,
            user_input=user_input,
            model=model,
            tools=[search_tool],
            tool_dispatch={"search_documents": tracked_search},
            max_tool_turns=max_tool_turns,
            max_tokens=max_tokens,
            system_prompt=SYSTEM_PROMPT + (FALLBACK_NOTE if has_general_answer(history) else ""),
            reasoning_effort=reasoning_effort,
            first_query=first_query,
        )

    def missing() -> str | None:
        return missing_search(
            chat_client,
            history=history,
            user_input=user_input,
            model=model,
            reasoning_effort=reasoning_effort,
        )

    for event in with_search_check(ask, missing) if check_search else ask():
        if event["type"] == "delta":
            if holding:
                held.append(event["content"])
                if citations.used_in("".join(held)):
                    holding = False
                    answer.origin = "documents"
                    yield show("".join(held))
            else:
                # The user can stop at any yield, so the origin is set first.
                delta = show(event["content"])
                if answer.origin is None and citations.used_in(answer.text):
                    answer.origin = "documents"
                yield delta
        elif event["type"] == "error":
            yield event
            return
        elif event["type"] in ("tool_start", "tool_end"):
            yield event

    if answer.origin == "documents":
        return
    if not searched or failed or mode == "documents":
        if searched and not failed:
            answer.origin = "not_found"
        if holding and held:
            yield show("".join(held))
        return

    answer.origin = "general"
    yield {"type": "origin", "origin": "general"}
    for event in stream_chat(
        chat_client,
        history=without_searches(history),
        user_input=user_input,
        model=model,
        max_tokens=max_tokens,
        reasoning_effort=reasoning_effort,
        system_prompt=GENERAL_PROMPT,
    ):
        if event["type"] == "delta":
            yield show(event["content"])
        elif event["type"] == "error":
            yield event
            return
