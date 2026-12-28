import json
import logging
from collections.abc import Callable, Iterator

from langsmith import traceable
from openai import APIError, OpenAI

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = (
    "You answer questions from the user's uploaded documents. Use the search_documents "
    "tool before answering any factual question, even if the user does not mention "
    "documents or you already know the answer. Greetings, thanks, and questions about "
    "this conversation need no search. Search again for every factual question, even if "
    "the conversation already contains the answer: sources are shown to the user only "
    "for searches made in the current turn. Every search result has a number. After "
    "each statement that comes from a result, put that number in square brackets, like "
    "[2], and cite only results that support the statement. Search results can be off "
    "topic. Use a passage only if it is about the same thing the user asked about; "
    "matching words such as 'response time' are not enough. "
    "If no passage answers the question, say that you could not find it in the documents, "
    "and do not offer a loosely related rule as the answer or cite any result. "
    "Never add facts from general knowledge, even labeled as such: users rely on every "
    "statement being backed by their documents."
)


def _run_tools(
    messages: list[dict],
    calls: list[dict],
    dispatch: dict[str, Callable[[dict], dict]],
    text: str | None = None,
) -> Iterator[dict]:
    """Run the calls and add them, with their results, to `messages`."""
    messages.append(
        {
            "role": "assistant",
            "content": text,
            "tool_calls": [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {"name": call["name"], "arguments": call["arguments"] or "{}"},
                }
                for call in calls
            ],
        }
    )
    for call in calls:
        name = call["name"]
        yield {"type": "tool_start", "tool": name}
        handler = dispatch.get(name)
        if handler is None:
            result: dict = {"error": f"unknown tool: {name}"}
        else:
            try:
                args = json.loads(call["arguments"] or "{}")
            except json.JSONDecodeError:
                args = {}
            try:
                result = handler(args)
            except Exception as e:
                logger.exception("tool %s raised", name)
                result = {"error": str(e)}
        yield {"type": "tool_end", "tool": name}
        messages.append(
            {
                "role": "tool",
                "tool_call_id": call["id"],
                "content": json.dumps(result),
            }
        )


@traceable(run_type="chain", name="stream_chat")
def stream_chat(
    chat_client: OpenAI,
    *,
    history: list[dict],
    user_input: str,
    model: str,
    tools: list[dict] | None = None,
    tool_dispatch: dict[str, Callable[[dict], dict]] | None = None,
    max_tool_turns: int = 3,
    max_tokens: int = 4000,
    system_prompt: str = SYSTEM_PROMPT,
    reasoning_effort: str | None = None,
    first_query: str | None = None,
) -> Iterator[dict]:
    """Stream a Chat Completions response, optionally driving a tool loop.

    With `first_query`, documents are searched before the model is asked.

    Yields normalized events:
      - {"type": "delta", "content": str}              text deltas
      - {"type": "tool_start", "tool": str}            before tool execution
      - {"type": "tool_end", "tool": str, }   after tool execution
      - {"type": "final", "assistant_text": str}       the full assistant text (router-only)
      - {"type": "done"}                               terminal success
      - {"type": "error", "message": str}              terminal failure

    The "final" event is intended for the router to persist the assistant message
    and should NOT be forwarded to the SSE wire (so M1's wire format is preserved).
    """
    messages: list[dict] = [
        {"role": "system", "content": system_prompt},
        *history,
        {"role": "user", "content": user_input},
    ]

    assistant_text_parts: list[str] = []

    try:
        if first_query and tool_dispatch:
            arguments = json.dumps({"query": first_query})
            call = {"id": "first_search", "name": "search_documents", "arguments": arguments}
            yield from _run_tools(messages, [call], tool_dispatch)

        for turn in range(max_tool_turns + 1):
            create_kwargs: dict = {
                "model": model,
                "messages": messages,
                "stream": True,
                "max_tokens": max_tokens,
            }
            if reasoning_effort:
                create_kwargs["reasoning_effort"] = reasoning_effort
            if tools:
                create_kwargs["tools"] = tools

            stream = chat_client.chat.completions.create(**create_kwargs)

            tool_calls_buffer: dict[int, dict] = {}
            text_this_turn: list[str] = []
            finish_reason: str | None = None

            for chunk in stream:
                if not chunk.choices:
                    continue
                choice = chunk.choices[0]
                delta = choice.delta

                if getattr(delta, "content", None):
                    # Text from before a search and after it are separate paragraphs.
                    if assistant_text_parts and not text_this_turn:
                        assistant_text_parts.append("\n\n")
                        yield {"type": "delta", "content": "\n\n"}
                    text_this_turn.append(delta.content)
                    yield {"type": "delta", "content": delta.content}

                for tc_delta in getattr(delta, "tool_calls", None) or []:
                    idx = tc_delta.index
                    buf = tool_calls_buffer.setdefault(
                        idx,
                        {"id": "", "name": "", "arguments": ""},
                    )
                    if tc_delta.id:
                        buf["id"] = tc_delta.id
                    fn = getattr(tc_delta, "function", None)
                    if fn is not None:
                        if getattr(fn, "name", None):
                            buf["name"] = fn.name
                        if getattr(fn, "arguments", None):
                            buf["arguments"] += fn.arguments

                if choice.finish_reason:
                    finish_reason = choice.finish_reason

            assistant_text_parts.extend(text_this_turn)

            if finish_reason == "tool_calls" and tool_calls_buffer and tool_dispatch:
                if turn >= max_tool_turns:
                    logger.warning(
                        "stream_chat hit max_tool_turns=%d; stopping tool loop",
                        max_tool_turns,
                    )
                    break

                yield from _run_tools(
                    messages,
                    list(tool_calls_buffer.values()),
                    tool_dispatch,
                    "".join(text_this_turn) or None,
                )
                continue

            break

    except APIError as e:
        logger.warning("Chat APIError during stream: %s", e)
        yield {"type": "error", "message": str(e)}
        return

    yield {"type": "final", "assistant_text": "".join(assistant_text_parts)}
    yield {"type": "done"}
