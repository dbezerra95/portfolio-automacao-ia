from dataclasses import dataclass
from decimal import Decimal

_MILLION = Decimal(1_000_000)


@dataclass(frozen=True)
class Price:
    """US$ per million tokens. The caller supplies it; nothing is built in."""

    input: Decimal
    output: Decimal
    cache_write: Decimal = Decimal(0)
    cache_read: Decimal = Decimal(0)


def cost_from_usage(usage: dict, price: Price) -> Decimal:
    """Exact cost in US$ from an Anthropic-style usage dict (missing fields = 0)."""
    total = (
        Decimal(usage.get("input_tokens") or 0) * price.input
        + Decimal(usage.get("output_tokens") or 0) * price.output
        + Decimal(usage.get("cache_creation_input_tokens") or 0) * price.cache_write
        + Decimal(usage.get("cache_read_input_tokens") or 0) * price.cache_read
    )
    return total / _MILLION


def max_cost(price: Price, max_input_tokens: int, max_output_tokens: int) -> Decimal:
    """Worst-case cost: every input token at the dearer of input and cache_write."""
    input_rate = max(price.input, price.cache_write)
    return (
        Decimal(max_input_tokens) * input_rate + Decimal(max_output_tokens) * price.output
    ) / _MILLION
