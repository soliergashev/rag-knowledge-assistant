"""Numbered citations: which retrieved passages did an answer actually use?"""

import re

_MARKER = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


class Citations:
    """Numbers the passages shown to the model.

    A passage found by several searches keeps its first number.
    """

    def __init__(self) -> None:
        self._sources: dict[tuple[str, int, str], dict] = {}

    def add(self, passage: dict) -> int:
        # The text is part of the key: a document can change during a conversation.
        key = (passage["document_id"], passage["chunk_index"], passage["content"])
        if key not in self._sources:
            source = {k: v for k, v in passage.items() if k != "content"}
            # Kept with the answer, so a citation always opens the text the model saw.
            source["excerpt"] = passage["content"]
            self._sources[key] = {**source, "number": len(self._sources) + 1}
        return self._sources[key]["number"]

    def used_in(self, answer: str) -> list[dict]:
        """Sources whose number appears in `answer`, in order of first mention."""
        by_number = {s["number"]: s for s in self._sources.values()}
        mentioned = [int(n) for m in _MARKER.findall(answer) for n in m.split(",")]
        return [by_number[n] for n in dict.fromkeys(mentioned) if n in by_number]


def renumber(answer: str, numbers: dict[int, int]) -> str:
    """Replace each source number; numbers that name no source are dropped."""

    def replace(match: re.Match[str]) -> str:
        known = [numbers[n] for n in map(int, match[1].split(",")) if n in numbers]
        return f"[{', '.join(map(str, known))}]" if known else ""

    return _MARKER.sub(replace, answer)


def strip_markers(answer: str) -> str:
    """Remove all source markers from an answer."""
    return re.sub(r"[ \t]*" + _MARKER.pattern, "", answer)
