"""Rebuild a saved chat as messages for the model."""

import json

from app.services.citation_service import Citations, renumber, strip_markers

# Passages are sent again only for the latest answers, to keep requests small.
_ANSWERS_WITH_PASSAGES = 5

GENERAL_NOTE = (
    "No passage answered the question. The app then answered from general knowledge and "
    "clearly labeled the answer that way for the user."
)


def build_history(rows: list[dict], citations: Citations) -> list[dict]:
    """Turn saved messages into chat messages, oldest first.

    Recent answers come with the search behind them and the passages they cited.
    Without those, a model can conclude that it answered without evidence and
    retract a correct answer. The passages join `citations`, so numbers mean the
    same thing in the whole conversation, including the next answer.
    """
    searched = [i for i, r in enumerate(rows) if r["role"] == "assistant" and _has_search(r)]
    recent = set(searched[-_ANSWERS_WITH_PASSAGES:])
    messages: list[dict] = []
    question = ""
    for i, row in enumerate(rows):
        content = row["content"]
        if row["role"] == "user":
            question = content
        elif i not in recent:
            content = strip_markers(content)
        else:
            numbers, results = {}, []
            for source in row.get("sources") or []:
                passage = {k: v for k, v in source.items() if k not in ("number", "excerpt")}
                passage["content"] = source["excerpt"]
                numbers[source["number"]] = number = citations.add(passage)
                results.append(
                    {
                        "number": number,
                        "document_name": source["document_name"],
                        "content": source["excerpt"],
                    }
                )
            messages += _search(
                f"earlier_{i}",
                question,
                {"results": results}
                if row["origin"] != "general"
                else {"results": [], "note": GENERAL_NOTE},
            )
            content = renumber(content, numbers)
        messages.append({"role": row["role"], "content": content})
    return messages


def without_searches(history: list[dict]) -> list[dict]:
    """For calls that offer no tools: some providers then reject tool messages."""
    return [
        {**m, "content": strip_markers(m["content"])} if m["role"] == "assistant" else m
        for m in history
        if m["role"] != "tool" and "tool_calls" not in m
    ]


def has_general_answer(history: list[dict]) -> bool:
    return any(m["role"] == "tool" and GENERAL_NOTE in m["content"] for m in history)


def _has_search(row: dict) -> bool:
    """Answers saved before excerpts were kept have nothing to show."""
    if not row.get("origin"):
        return False
    return all(s.get("excerpt") and s.get("number") for s in row.get("sources") or [])


def _search(call_id: str, query: str, output: dict) -> list[dict]:
    function = {"name": "search_documents", "arguments": json.dumps({"query": query})}
    call = {"id": call_id, "type": "function", "function": function}
    return [
        {"role": "assistant", "content": None, "tool_calls": [call]},
        {"role": "tool", "tool_call_id": call_id, "content": json.dumps(output)},
    ]
