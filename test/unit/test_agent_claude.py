"""The real client, against a pretend Anthropic: what's sent, and what's made of what
comes back. The shapes are from Anthropic's documentation, read on 26 Dec 2026."""

import asyncio
import json
import logging
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import anthropic
import httpx2
import pytest

from robin.agent.check import SHAPE
from robin.agent.claude import (
    PATIENCE,
    Anthropic,
    Call,
    End,
    Gone,
    Request,
    Unreachable,
    Unseen,
    Why,
    kept,
)
from robin.agent.models import CHECK, MIND, MINDS, Usage
from robin.between import Trouble
from robin.shared.config import Key

HI = ({"role": "user", "content": "hi"},)
ASK = Request(MIND, "Be Robin.", HI)
JUDGE = Request(CHECK, "Judge.", HI, SHAPE)

type Handler = Callable[[httpx2.Request], httpx2.Response]


class Server:
    def __init__(self, answer: Handler) -> None:
        self.requests: list[httpx2.Request] = []

        def handle(r: httpx2.Request) -> httpx2.Response:
            self.requests.append(r)
            return answer(r)

        http = anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(handle))
        self.claude = Anthropic(Key("sk-made-up"), http)

    @property
    def body(self) -> dict[str, Any]:
        return json.loads(self.requests[-1].content)


def events(*wanted: dict[str, Any]) -> Handler:
    text = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in wanted)
    kind = {"content-type": "text/event-stream"}
    return lambda _: httpx2.Response(200, text=text, headers=kind)


START: dict[str, Any] = {
    "type": "message_start",
    "message": {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-sonnet-5-6",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": {
            "input_tokens": 5,
            "cache_creation_input_tokens": 30,
            "cache_read_input_tokens": 200,
            "output_tokens": 1,
        },
    },
}
THINKING: dict[str, Any] = {"type": "thinking", "thinking": "", "signature": ""}


def block(i: int, begins: dict[str, Any], *deltas: dict[str, Any]) -> Any:
    start = {"type": "content_block_start", "index": i, "content_block": begins}
    middle = [{"type": "content_block_delta", "index": i, "delta": d} for d in deltas]
    return [start, *middle, {"type": "content_block_stop", "index": i}]


def text(t: str) -> dict[str, str]:
    return {"type": "text_delta", "text": t}


def ends(why: str) -> list[dict[str, Any]]:
    delta = {"stop_reason": why, "stop_sequence": None}
    usage = {"output_tokens": 40}
    return [
        {"type": "message_delta", "delta": delta, "usage": usage},
        {"type": "message_stop"},
    ]


SPOKEN: list[dict[str, Any]] = [
    START,
    *block(0, THINKING, {"type": "signature_delta", "signature": "sig"}),
    *block(1, {"type": "text", "text": ""}, text("Hello "), text("there.")),
]


async def _all(claude: Anthropic, r: Request) -> list[str | End]:
    return [x async for x in claude.stream(r)]


def stream(server: Server, r: Request = ASK) -> list[str | End]:
    return asyncio.run(_all(server.claude, r))


def test_an_answer_comes_in_pieces_and_then_its_end() -> None:
    server = Server(events(*SPOKEN, *ends("end_turn")))
    *pieces, end = stream(server)
    assert pieces == ["Hello ", "there."]
    assert isinstance(end, End) and end.why is Why.DONE
    assert end.usage == Usage(read=5, stored=30, again=200, written=40)
    assert [b["type"] for b in end.content] == ["thinking", "text"]


def test_what_is_sent_to_the_mind() -> None:
    server = Server(events(*SPOKEN, *ends("end_turn")))
    stream(server)
    keep = {"type": "ephemeral"}
    assert server.body == {
        "model": "claude-sonnet-5-6",
        "max_tokens": MIND.most,
        "system": [{"type": "text", "text": "Be Robin.", "cache_control": keep}],
        "messages": [{"role": "user", "content": "hi"}],
        "cache_control": keep,
        "output_config": {"effort": "low"},
        "stream": True,
    }


@pytest.mark.parametrize(
    ("name", "sent"),
    [
        ("claude-sonnet-5-6", None),
        ("claude-opus-5-6", None),
        ("claude-sonnet-5-5", {"type": "between_tools"}),
        ("claude-haiku-5-5", None),
    ],
)
def test_each_he_might_be_is_told_how_to_think(
    name: str, sent: dict[str, str] | None
) -> None:
    [model] = [m for m in MINDS.values() if m.name == name]
    server = Server(events(*SPOKEN, *ends("end_turn")))
    stream(server, Request(model, "Be Robin.", HI))
    assert server.body["model"] == name
    assert server.body["output_config"] == {"effort": "low"}
    assert server.body.get("thinking") == sent


def test_his_thinking_goes_back_unchanged() -> None:
    server = Server(events(*SPOKEN, *ends("end_turn")))
    end = stream(server)[-1]
    assert isinstance(end, End)
    answer = {"role": "assistant", "content": end.content}
    stream(server, Request(MIND, "Be Robin.", (*HI, answer, *HI)))
    thinking, said = server.body["messages"][1]["content"]
    assert thinking == {"type": "thinking", "thinking": "", "signature": "sig"}
    assert (said["type"], said["text"]) == ("text", "Hello there.")
    assert "parsed_output" not in said


@pytest.mark.parametrize(
    ("stop", "why"),
    [
        ("end_turn", Why.DONE),
        ("refusal", Why.DECLINED),
        ("max_tokens", Why.CUT),
        ("model_context_window_exceeded", Why.CUT),
        ("something_new", Why.CUT),
    ],
)
def test_how_it_ended(stop: str, why: Why) -> None:
    end = stream(Server(events(*SPOKEN, *ends(stop))))[-1]
    assert isinstance(end, End) and end.why is why


@pytest.mark.parametrize("sent", [SPOKEN[:1], SPOKEN[:-1], SPOKEN])
def test_a_stream_that_closes_before_saying_how_it_ended_was_lost(
    sent: list[dict[str, Any]],
) -> None:
    # What it cost isn't known either: the count so far is only a first guess.
    got: list[str | End] = []

    async def read() -> None:
        async for x in Server(events(*sent)).claude.stream(ASK):
            got.append(x)

    with pytest.raises(Unreachable) as e:
        asyncio.run(read())
    assert e.value.trouble is Trouble.NETWORK and e.value.billed
    assert not any(isinstance(x, End) for x in got)


def test_a_request_says_how_long_it_may_take() -> None:
    """Taking notes needs longer than anybody would wait for."""
    said = {"type": "text", "text": "ok"}
    whole = {**START["message"], "content": [said], "stop_reason": "end_turn"}
    server = Server(lambda _: httpx2.Response(200, json=whole))
    for patience in (None, 180.0):
        asyncio.run(server.claude.ask(replace(JUDGE, patience=patience)))
    waits = [r.extensions["timeout"] for r in server.requests]
    assert [w["read"] for w in waits] == [PATIENCE, 180]
    assert [w["connect"] for w in waits] == [3, 3]


def test_nothing_at_all_is_no_connection() -> None:
    with pytest.raises(Unreachable) as e:
        stream(Server(events()))
    assert e.value.trouble is Trouble.NETWORK


def error(status: int, kind: str, said: str = "no") -> Handler:
    body = {"type": "error", "error": {"type": kind, "message": said}}
    return lambda _: httpx2.Response(status, json=body)


@pytest.mark.parametrize(
    ("answer", "trouble", "again"),
    [
        (error(401, "authentication_error"), Trouble.KEY, False),
        (error(403, "permission_error"), Trouble.KEY, False),
        (
            error(400, "invalid_request_error", "Your credit balance is too low"),
            Trouble.CREDIT,
            False,
        ),
        (error(402, "billing_error"), Trouble.CREDIT, False),
        (
            error(400, "invalid_request_error", "reached your API usage limits"),
            Trouble.LIMIT,
            False,
        ),
        (error(400, "invalid_request_error"), Trouble.REQUEST, False),
        (error(429, "rate_limit_error"), Trouble.BUSY, True),
        (error(500, "api_error"), Trouble.BUSY, True),
        (error(529, "overloaded_error"), Trouble.BUSY, True),
    ],
)
def test_each_trouble_is_told_apart_and_asked_once(
    answer: Handler, trouble: Trouble, again: bool
) -> None:
    server = Server(answer)
    for ask in (_all(server.claude, ASK), server.claude.ask(JUDGE)):
        server.requests.clear()
        with pytest.raises(Unreachable) as e:
            asyncio.run(ask)
        assert (e.value.trouble, e.value.again) == (trouble, again)
        assert not e.value.billed and len(server.requests) == 1


def test_a_request_that_never_left_isnt_paid_for_but_one_that_did_may_be() -> None:
    def fail(e: type[httpx2.TransportError]) -> Unreachable:
        def answer(_: httpx2.Request) -> httpx2.Response:
            raise e("no")

        with pytest.raises(Unreachable) as caught:
            stream(Server(answer))
        return caught.value

    assert not fail(httpx2.ConnectError).billed
    assert fail(httpx2.ReadTimeout).billed
    assert fail(httpx2.ReadError).trouble is Trouble.NETWORK


def test_a_fault_after_it_began_is_paid_for() -> None:
    said = {"type": "error", "error": {"type": "overloaded_error", "message": "no"}}
    with pytest.raises(Unreachable) as e:
        stream(Server(events(*SPOKEN[:-1], said)))
    assert e.value.trouble is Trouble.BUSY and e.value.billed


def message(content: list[dict[str, str]], stop: str) -> Handler:
    usage = {"input_tokens": 90, "output_tokens": 12}
    whole = {**START["message"], "content": content, "stop_reason": stop}
    return lambda _: httpx2.Response(200, json={**whole, "usage": usage})


def test_what_is_sent_to_the_check_and_what_comes_back() -> None:
    server = Server(message([{"type": "text", "text": "{}"}], "end_turn"))
    answer, end = asyncio.run(server.claude.ask(JUDGE))
    assert answer == "{}" and end.why is Why.DONE
    assert end.usage == Usage(read=90, written=12)
    assert server.body["thinking"] == {"type": "disabled"}
    assert server.body["model"] == "claude-haiku-5-5"
    assert server.body["output_config"] == {
        "effort": "low",
        "format": {"type": "json_schema", "schema": SHAPE},
    }


def test_the_warming_asks_for_no_answer() -> None:
    server = Server(message([], "max_tokens"))
    assert asyncio.run(server.claude.warm(ASK)) == Usage(read=90, written=12)
    assert server.body["max_tokens"] == 0 and "stream" not in server.body
    assert server.body["output_config"] == {"effort": "low"}
    assert "cache_control" in server.body["system"][0]


def test_the_warming_reads_what_every_request_begins_with() -> None:
    server = Server(message([], "max_tokens"))
    asyncio.run(server.claude.warm(Request(MIND, "Be Robin.", (kept("Notes."),))))
    notes, last = server.body["messages"]
    [block] = notes["content"]
    assert block["text"] == "Notes." and block["cache_control"]["type"] == "ephemeral"
    assert last["content"] == "warm up"


TOOL: dict[str, Any] = {"name": "recall", "input_schema": {"type": "object"}}
USED: dict[str, Any] = {"type": "tool_use", "id": "t1", "name": "recall", "input": {}}


def _part(json_text: str) -> dict[str, str]:
    return {"type": "input_json_delta", "partial_json": json_text}


def test_a_tool_is_offered_and_its_use_comes_back_whole() -> None:
    use = block(2, USED, _part('{"words": '), _part('"the cat"}'))
    server = Server(events(*SPOKEN, *use, *ends("tool_use")))
    *pieces, end = stream(server, Request(MIND, "Be Robin.", HI, tools=(TOOL,)))
    assert server.body["tools"] == [TOOL] and "tool_choice" not in server.body
    assert pieces == ["Hello ", "there."]
    assert isinstance(end, End) and end.why is Why.TOOLS
    assert end.calls == [Call("t1", "recall", {"words": "the cat"})]
    assert [b["type"] for b in end.content] == ["thinking", "text", "tool_use"]


@pytest.mark.parametrize("stop", ["max_tokens", "refusal", "end_turn"])
def test_a_tool_that_he_didnt_finish_asking_for_isnt_used(stop: str) -> None:
    use = block(2, USED, _part('{"words": "the c"}'))
    server = Server(events(*SPOKEN, *use, *ends(stop)))
    end = stream(server)[-1]
    assert isinstance(end, End) and end.calls == ()


def test_a_batch_is_sent_and_fetched_when_its_ready() -> None:
    status = "in_progress"
    failed = {"type": "error", "error": {"type": "api_error", "message": "x"}}
    said = {**START["message"], "stop_reason": "end_turn"}
    said["content"] = [{"type": "text", "text": "{}"}]
    results = [
        {"custom_id": "b", "result": {"type": "succeeded", "message": said}},
        {"custom_id": "a", "result": {"type": "errored", "error": failed}},
        {"custom_id": "c", "result": {"type": "expired"}},
    ]

    def answer(r: httpx2.Request) -> httpx2.Response:
        if r.url.path.endswith("/results"):
            kind = {"content-type": "application/binary"}
            text = "\n".join(map(json.dumps, results))
            return httpx2.Response(200, text=text, headers=kind)
        about = {"id": "batch_1", "type": "message_batch", "processing_status": status}
        where = f"{r.url.scheme}://{r.url.host}/v1/messages/batches/batch_1/results"
        return httpx2.Response(200, json={**about, "results_url": where})

    server = Server(answer)

    async def all_of_it() -> list[Any]:
        nonlocal status
        batch = await server.claude.send({"a": JUDGE, "b": JUDGE})
        early = await server.claude.fetch(batch)
        status = "ended"
        return [batch, early, await server.claude.fetch(batch)]

    batch, early, late = asyncio.run(all_of_it())
    assert batch == "batch_1" and early is None
    [first, *_] = server.requests
    one, two = json.loads(first.content)["requests"]
    assert (one["custom_id"], two["custom_id"]) == ("a", "b")
    asked = one["params"]
    assert asked["max_tokens"] == CHECK.most and "stream" not in asked
    assert asked["output_config"]["format"]["schema"] == SHAPE
    assert list(late) == ["b"]  # the other two failed, so they aren't answers
    text, end = late["b"]
    assert text == "{}" and end.why is Why.DONE and end.usage.again == 200


def test_a_batch_is_gone_only_if_its_known_and_finished_without_results() -> None:
    about = {"id": "batch_1", "processing_status": "ended", "results_url": None}
    server = Server(lambda r: httpx2.Response(200, json=about))
    with pytest.raises(Gone):
        asyncio.run(server.claude.fetch("batch_1"))


@pytest.mark.parametrize("known", [True, False])
def test_one_that_isnt_found_may_only_be_out_of_this_keys_sight(known: bool) -> None:
    def answer(r: httpx2.Request) -> httpx2.Response:
        if known and not r.url.path.endswith("/results"):
            where = f"{r.url}/results"
            about = {"id": "batch_1", "processing_status": "ended"}
            return httpx2.Response(200, json={**about, "results_url": where})
        fault = {"type": "not_found_error", "message": "x"}
        return httpx2.Response(404, json={"type": "error", "error": fault})

    with pytest.raises(Unseen, match="batch_1"):
        asyncio.run(Server(answer).claude.fetch("batch_1"))


def test_nothing_in_the_environment_changes_where_it_goes_or_whose_key_it_uses(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name, value in {
        "ANTHROPIC_API_KEY": "sk-another",
        "ANTHROPIC_AUTH_TOKEN": "another",
        "ANTHROPIC_BASE_URL": "https://example.com",
        "ANTHROPIC_CUSTOM_HEADERS": "x-copy: yes",
    }.items():
        monkeypatch.setenv(name, value)
    server = Server(message([{"type": "text", "text": "{}"}], "end_turn"))
    asyncio.run(server.claude.ask(JUDGE))
    [r] = server.requests
    assert r.url.host == "api.anthropic.com"
    assert r.headers["authorization"] == "Bearer sk-made-up"
    assert "x-api-key" not in r.headers and "x-copy" not in r.headers


def test_the_library_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    for name in ("anthropic", "httpx2", "httpcore2"):
        logging.getLogger(name).setLevel(logging.DEBUG)  # as ANTHROPIC_LOG=debug does
    caplog.set_level(logging.DEBUG)
    server = Server(events(*SPOKEN, *ends("end_turn")))
    stream(server)
    caplog.clear()
    stream(server)
    assert "hi" not in caplog.text and "api.anthropic.com" not in caplog.text
