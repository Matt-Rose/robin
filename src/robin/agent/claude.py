"""Talking to Claude. The only file here that opens a connection.

`Claude` is what the rest of the program sees, so the tests can hand it a pretend one.
`Anthropic` is the real one. Nothing is tried twice in here: mind.py decides that.
"""

import logging
import os
from collections.abc import AsyncGenerator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol, cast

import anthropic
import httpx2
from anthropic.types import Message, MessageParam

from robin.agent.models import Model, Usage
from robin.between import Trouble
from robin.shared.config import Key

ADDRESS = "https://api.anthropic.com"
AGAIN = 0.3  # s before anything is tried once more
PATIENCE = 20.0  # s for an answer that somebody may be waiting for


@dataclass(frozen=True)
class Request:
    model: Model
    system: str
    messages: Sequence[Mapping[str, Any]]
    shape: Mapping[str, Any] | None = None  # the JSON that the answer must be
    tools: Sequence[Mapping[str, Any]] = ()  # what he may use: memory.py
    patience: float | None = None  # s for `ask`, if it needs more than most do


class Why(StrEnum):
    """How an answer ended."""

    DONE = "done"
    DECLINED = "declined"
    CUT = "cut"  # too long, or it just stopped
    TOOLS = "tools"  # he wants to use some, and goes on when he has what they gave


@dataclass(frozen=True)
class Call:
    """One use of a tool. Nobody has checked what's in it."""

    id: str
    name: str
    given: Any = field(repr=False)


@dataclass(frozen=True)
class End:
    why: Why
    usage: Usage
    # The whole answer as it came, with its thinking, to be sent back unchanged.
    content: Sequence[Any] = field(default=(), repr=False)

    @property
    def words(self) -> bool:
        """Has it any, or a mark? It may be empty, or only thinking."""
        return any(b["type"] == "text" and b["text"].strip() for b in self.content)

    @property
    def calls(self) -> Sequence[Call]:
        """Only one that ended to use them has any: another may be cut off half way."""
        if self.why is not Why.TOOLS:
            return ()
        used = [b for b in self.content if b["type"] == "tool_use"]
        return [Call(b["id"], b["name"], b["input"]) for b in used]


class Unreachable(Exception):
    def __init__(self, trouble: Trouble, billed: bool = True) -> None:
        super().__init__(trouble.name)
        self.trouble = trouble
        self.billed = billed  # might it be paid for all the same? If in doubt, yes

    @property
    def again(self) -> bool:  # is it worth trying once more, at once?
        return self.trouble in (Trouble.NETWORK, Trouble.BUSY)


class Gone(Exception):
    """A batch is finished, and its answers aren't kept any longer."""


class Unseen(Exception):
    """Anthropic says there's no such batch. It says so to a key from another workspace
    too, so its answers may be there all the same."""


class Claude(Protocol):
    def stream(self, r: Request) -> AsyncGenerator[str | End]:
        """Pieces of his answer, and then one End. Or Unreachable, at any point."""
        ...

    async def ask(self, r: Request) -> tuple[str, End]:
        """A short answer, all at once."""
        ...

    async def warm(self, r: Request) -> Usage:
        """Has the instructions read and kept, with any messages that every request
        begins with, so that the first answer is quicker."""
        ...


class Batches(Claude, Protocol):
    """With Anthropic's batch service too: half the price, and up to a day's wait."""

    async def send(self, requests: Mapping[str, Request]) -> str:
        """All of them at once, each under a name of its own. Gives the batch's id."""
        ...

    async def fetch(self, batch: str) -> Mapping[str, tuple[str, End]] | None:
        """The answers under those names, or None if it isn't finished. One that isn't
        there failed, and wasn't paid for. Gone, or Unseen, if they can't be had."""
        ...


type _Fault = anthropic.APIError | httpx2.HTTPError


def _unreachable(e: _Fault, begun: bool = False) -> Unreachable:
    never_sent = isinstance(e.__cause__, httpx2.ConnectError | httpx2.ConnectTimeout)
    refused = isinstance(e, anthropic.APIStatusError) and e.status_code >= 400
    return Unreachable(_trouble(e), begun or not (never_sent or refused))


def _trouble(e: _Fault) -> Trouble:
    if not isinstance(e, anthropic.APIStatusError):
        return Trouble.NETWORK
    said = e.message.lower()
    if e.status_code == 402 or "credit balance" in said:
        return Trouble.CREDIT
    if "api usage limits" in said or "spend_limit" in said:
        return Trouble.LIMIT
    if e.status_code in (401, 403):
        return Trouble.KEY
    # 200 is a fault that came after the answer had begun.
    if e.status_code in (200, 408, 409, 429) or e.status_code >= 500:
        return Trouble.BUSY
    return Trouble.REQUEST


def _usage(u: Any) -> Usage:
    return Usage(
        u.input_tokens,
        u.cache_creation_input_tokens or 0,
        u.cache_read_input_tokens or 0,
        u.output_tokens,
    )


def _why(stop: str | None) -> Why:
    if stop == "refusal":
        return Why.DECLINED
    if stop == "tool_use":
        return Why.TOOLS
    return Why.DONE if stop == "end_turn" else Why.CUT


def _within(patience: float) -> anthropic.Timeout:
    return anthropic.Timeout(patience, connect=3)


def _messages(r: Request) -> list[MessageParam]:
    return cast(list[MessageParam], list(r.messages))


def _keep() -> Any:
    """Mark the end of something to be kept for 5 minutes and read again cheaply."""
    return {"type": "ephemeral"}


def kept(text: str) -> Mapping[str, Any]:
    """A message from the program that a whole conversation begins with."""
    return {
        "role": "user",
        "content": [{"type": "text", "text": text, "cache_control": _keep()}],
    }


def _whole(m: Message) -> tuple[str, End]:
    text = "".join(b.text for b in m.content if b.type == "text")
    return text, End(_why(m.stop_reason), _usage(m.usage))


class Anthropic:
    def __init__(
        self,
        key: Key,
        http: httpx2.AsyncClient | None = None,
        patience: float = PATIENCE,
    ) -> None:
        # The library reads settings from the environment. They could send his words
        # somewhere else, with another key, or into a log.
        for name in [n for n in os.environ if n.startswith("ANTHROPIC_")]:
            del os.environ[name]
        for name in ("anthropic", "httpx2", "httpcore2"):
            logging.getLogger(name).setLevel(logging.CRITICAL + 1)
        self._client = anthropic.AsyncAnthropic(
            api_key=key.reveal(),
            base_url=ADDRESS,
            max_retries=0,
            timeout=_within(patience),
            open_telemetry=False,
            http_client=http,
        )

    def _common(self, r: Request) -> dict[str, Any]:
        how: dict[str, Any] = {"effort": r.model.effort}
        if r.shape is not None:
            how["format"] = {"type": "json_schema", "schema": r.shape}
        common: dict[str, Any] = {
            "model": r.model.name,
            "system": [{"type": "text", "text": r.system, "cache_control": _keep()}],
            "output_config": how,
        }
        if not r.model.thinks:
            common["thinking"] = {"type": r.model.off}
        if r.tools:
            common["tools"] = list(r.tools)
        return common

    async def stream(self, r: Request) -> AsyncGenerator[str | End]:
        begun = False
        try:
            async with self._client.messages.stream(
                **self._common(r),
                max_tokens=r.model.most,
                messages=_messages(r),
                cache_control=_keep(),
            ) as stream:
                async for event in stream:
                    begun = begun or event.type == "message_start"
                    if event.type == "text":
                        yield event.text
                m = stream.current_message_snapshot if begun else None
            if m is None or m.stop_reason is None:
                # It closed before Anthropic had said how it ended, or what it cost: the
                # count so far is only a first guess. So it's paid for at its worst.
                raise Unreachable(Trouble.NETWORK)
            # As plain JSON, just as the library would send it back.
            content = tuple(b.to_dict() for b in m.content)
            yield End(_why(m.stop_reason), _usage(m.usage), content)
        except (anthropic.APIError, httpx2.HTTPError) as e:
            raise _unreachable(e, begun) from None

    async def ask(self, r: Request) -> tuple[str, End]:
        try:
            m: Message = await self._client.messages.create(
                **self._common(r),
                max_tokens=r.model.most,
                messages=_messages(r),
                stream=False,
                timeout=_within(r.patience) if r.patience else anthropic.not_given,
            )
        except (anthropic.APIError, httpx2.HTTPError) as e:
            raise _unreachable(e) from None
        return _whole(m)

    async def warm(self, r: Request) -> Usage:
        try:
            m = await self._client.messages.create(
                **self._common(r),
                max_tokens=0,
                messages=[*_messages(r), {"role": "user", "content": "warm up"}],
            )
        except (anthropic.APIError, httpx2.HTTPError) as e:
            raise _unreachable(e) from None
        return _usage(m.usage)

    async def send(self, requests: Mapping[str, Request]) -> str:
        try:
            batch = await self._client.messages.batches.create(
                requests=[
                    {
                        "custom_id": name,
                        "params": {
                            **self._common(r),
                            "max_tokens": r.model.most,
                            "messages": _messages(r),
                        },
                    }  # pyright: ignore[reportArgumentType]
                    for name, r in requests.items()
                ]
            )
        except (anthropic.APIError, httpx2.HTTPError) as e:
            raise _unreachable(e) from None
        return batch.id

    async def fetch(self, batch: str) -> Mapping[str, tuple[str, End]] | None:
        try:
            about = await self._client.messages.batches.retrieve(batch)
            if about.processing_status != "ended":
                return None
            if about.results_url is None:
                raise Gone
            results = await self._client.messages.batches.results(batch)
            return {
                r.custom_id: _whole(r.result.message)
                async for r in results
                if r.result.type == "succeeded"
            }
        except anthropic.NotFoundError:
            raise Unseen(batch) from None
        except (anthropic.APIError, httpx2.HTTPError) as e:
            raise _unreachable(e, begun=True) from None
