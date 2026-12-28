"""Unit tests for app.services.chat_service.stream_chat.

Stubs the OpenAI Chat Completions stream with simple objects mimicking the
SDK's chunk shape (chunk.choices[0].delta.content / .tool_calls,
chunk.choices[0].finish_reason).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

from app.services.chat_service import stream_chat


@dataclass
class _Delta:
    content: str | None = None
    tool_calls: list = field(default_factory=list)


@dataclass
class _Choice:
    delta: _Delta
    finish_reason: str | None = None


@dataclass
class _Chunk:
    choices: list[_Choice]


def _text_chunk(text: str, finish: str | None = None) -> _Chunk:
    return _Chunk(choices=[_Choice(delta=_Delta(content=text), finish_reason=finish)])


def _final_chunk(finish: str = "stop") -> _Chunk:
    return _Chunk(choices=[_Choice(delta=_Delta(), finish_reason=finish)])


class _FakeCompletions:
    def __init__(self, chunks: list[_Chunk]) -> None:
        self._chunks = chunks

    def create(self, **kwargs) -> list[_Chunk]:
        return self._chunks


class _FakeChat:
    def __init__(self, chunks: list[_Chunk]) -> None:
        self.completions = _FakeCompletions(chunks)


class _FakeOpenAI:
    def __init__(self, chunks: list[_Chunk]) -> None:
        self.chat = _FakeChat(chunks)


def test_stream_chat_text_only_emits_deltas_then_final_then_done() -> None:
    chunks = [
        _text_chunk("Hel"),
        _text_chunk("lo "),
        _text_chunk("world", finish="stop"),
    ]
    client = _FakeOpenAI(chunks)
    events = list(
        stream_chat(
            client,  # type: ignore[arg-type]
            history=[],
            user_input="hi",
            model="m",
        )
    )
    types = [e["type"] for e in events]
    assert types == ["delta", "delta", "delta", "final", "done"]
    assert "".join(e["content"] for e in events if e["type"] == "delta") == "Hello world"
    final = next(e for e in events if e["type"] == "final")
    assert final["assistant_text"] == "Hello world"


def test_stream_chat_finish_reason_on_separate_chunk() -> None:
    chunks = [_text_chunk("ok"), _final_chunk("stop")]
    client = _FakeOpenAI(chunks)
    events = list(
        stream_chat(client, history=[], user_input="hi", model="m")  # type: ignore[arg-type]
    )
    assert [e["type"] for e in events] == ["delta", "final", "done"]


def test_text_before_and_after_a_search_is_two_paragraphs() -> None:
    call = SimpleNamespace(
        index=0, id="c1", function=SimpleNamespace(name="search", arguments="{}")
    )
    searching = _Chunk(choices=[_Choice(delta=_Delta(tool_calls=[call]), finish_reason="tool_calls")])
    turns = iter([[_text_chunk("Checking."), searching], [_text_chunk("Five "), _text_chunk("years.")]])
    client = _FakeOpenAI([])
    client.chat.completions.create = lambda **_: next(turns)
    events = list(
        stream_chat(
            client,  # type: ignore[arg-type]
            history=[],
            user_input="hi",
            model="m",
            tools=[{}],
            tool_dispatch={"search": lambda _: {}},
        )
    )
    assert "".join(e["content"] for e in events if e["type"] == "delta") == "Checking.\n\nFive years."
    assert events[-2]["assistant_text"] == "Checking.\n\nFive years."
