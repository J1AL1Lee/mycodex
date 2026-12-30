from dataclasses import dataclass

from ..models import Usage

TOKENS_PER_MILLION = 1_000_000


@dataclass(frozen=True)
class Pricing:
    """Model prices in USD per 1 million tokens."""

    cache_miss_input_per_million: float
    cache_hit_input_per_million: float
    output_per_million: float


# deepseek-flash peak-hour prices, from
# https://api-docs.deepseek.com/quick_start/pricing/ (checked 2026-12-29).
# Off-peak prices are half of these, and peak hours skip Chinese public holidays,
# which code cannot know. Using peak prices gives an upper bound on the real cost.
DEEPSEEK_FLASH_PEAK = Pricing(
    cache_miss_input_per_million=0.30,
    cache_hit_input_per_million=0.006,
    output_per_million=1.20,
)


def estimate_cost(usage: Usage, pricing: Pricing) -> float:
    """Estimate the cost in USD of one model call.

    Reasoning tokens are already counted in output_tokens, so they are not added again.
    """
    cache_miss_tokens = usage.input_tokens - usage.cached_input_tokens

    cost = (
        cache_miss_tokens * pricing.cache_miss_input_per_million
        + usage.cached_input_tokens * pricing.cache_hit_input_per_million
        + usage.output_tokens * pricing.output_per_million
    )
    return cost / TOKENS_PER_MILLION
