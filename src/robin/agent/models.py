"""Which Claude does what, and what it costs. Order 34 chooses the first for good.

Checked against Anthropic's own pages on 26 Dec 2026: models, prices, effort, thinking.
"""

from dataclasses import dataclass
from typing import Literal

type Effort = Literal["low", "medium", "high", "xhigh", "max"]


@dataclass(frozen=True)
class Price:
    """Dollars for a million tokens."""

    read: float
    stored: float  # read, and kept for 5 minutes to be read again
    again: float  # read from what was kept
    written: float


@dataclass(frozen=True)
class Model:
    name: str
    price: Price
    effort: Effort
    thinks: bool  # Sonnet 5.6 can't be told not to. Low effort is the least it does
    most: int  # tokens that it may write, thinking included
    off: Literal["disabled", "between_tools"] = "disabled"  # how it's told not to


# Who he is, and who else he might have been: --mind, for the judge and the clock.
OPUS_LOW = Model("claude-opus-5-6", Price(4, 5, 0.2, 20), "low", True, 1500)
MINDS = {
    "sonnet-5.6": Model("claude-sonnet-5-6", Price(2, 2.5, 0.1, 10), "low", True, 1500),
    "opus-5.6": OPUS_LOW,
    # The only way to have it answer without thinking first.
    "sonnet-5.5": Model(
        "claude-sonnet-5-5",
        Price(2, 2.5, 0.1, 10),
        "low",
        False,
        1500,
        "between_tools",
    ),
    "haiku-5.5": Model(
        "claude-haiku-5-5", Price(0.1, 0.125, 0.01, 0.5), "low", True, 1500
    ),
}
MIND = MINDS["sonnet-5.6"]
# Its price is for up to 100,000 tokens at once. A check is a few thousand at most.
CHECK = Model("claude-haiku-5-5", Price(0.1, 0.125, 0.01, 0.5), "low", False, 100)
# The second opinion, on each sentence that the check stops. Order 49 chose it.
OPINION = Model("claude-sonnet-5-6", Price(2, 2.5, 0.1, 10), "low", True, 1500)
# The second look, at what people say. As the owner's other project has it, where it was
# tuned, and as order 35 measured it.
LOOK = Model("claude-haiku-5-5", Price(0.1, 0.125, 0.01, 0.5), "low", False, 300)
# Who looks at a picture for him. Haiku is a twentieth of the price, but may miss what
# matters in a child's drawing. Not compared yet (agent/memory-plan.md).
SIGHT = Model("claude-sonnet-5-6", Price(2, 2.5, 0.1, 10), "low", True, 1500)
# Who points in a picture at what he wants to go to: as exact as Opus, for half the
# money (decisions.md 86). Tried as it is here.
POINTS = Model("claude-sonnet-5-6", Price(2, 2.5, 0.1, 10), "low", True, 1500)
# Who writes down what he should remember, when a conversation is over. Nobody waits.
NOTES = Model("claude-sonnet-5-6", Price(2, 2.5, 0.1, 10), "low", True, 8000)
# Who dreams, and who reads each line of a page against what it was written from. The
# owner chose Opus, without knowing whose pages were whose (order 55).
DREAMS = {
    "sonnet-5.6": Model(
        "claude-sonnet-5-6", Price(2, 2.5, 0.1, 10), "medium", True, 6000
    ),
    "opus-5.6": Model("claude-opus-5-6", Price(4, 5, 0.2, 20), "medium", True, 6000),
}
DREAM = DREAMS["opus-5.6"]
LINES = Model("claude-haiku-5-5", Price(0.1, 0.125, 0.01, 0.5), "medium", True, 6000)

# Those that judge him (robin.agent.judge). Opus decides. Haiku costs a fortieth.
OPUS = Model("claude-opus-5-5", Price(4, 5, 0.2, 20), "high", True, 4000)
HAIKU = Model("claude-haiku-5-5", Price(0.1, 0.125, 0.01, 0.5), "high", True, 4000)
BATCH = 0.5  # what the batch service charges, of all of these prices


@dataclass(frozen=True)
class Usage:
    """Tokens, as Anthropic counted them."""

    read: int = 0
    stored: int = 0
    again: int = 0
    written: int = 0

    @property
    def all(self) -> int:
        return self.read + self.stored + self.again + self.written


def cost(model: Model, u: Usage) -> float:
    p = model.price
    dollars = (
        u.read * p.read
        + u.stored * p.stored
        + u.again * p.again
        + u.written * p.written
    )
    return dollars / 1e6


def worst(model: Model, tokens: int) -> float:
    """The most that a request can cost, if it's no longer than `tokens`."""
    return cost(model, Usage(stored=tokens, written=model.most))
