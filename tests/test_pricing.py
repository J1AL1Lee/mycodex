import unittest

from mycodex.llm.pricing import DEEPSEEK_FLASH_PEAK, Pricing, estimate_cost
from mycodex.models import Usage

# Fixed prices for the tests, so they keep passing when the real prices change.
TEST_PRICING = Pricing(
    cache_miss_input_per_million=0.30,
    cache_hit_input_per_million=0.006,
    output_per_million=1.20,
)


def usage(
    input_tokens: int = 0,
    cached_input_tokens: int = 0,
    output_tokens: int = 0,
    reasoning_tokens: int = 0,
) -> Usage:
    return Usage(
        input_tokens=input_tokens,
        cached_input_tokens=cached_input_tokens,
        output_tokens=output_tokens,
        reasoning_tokens=reasoning_tokens,
    )


class EstimateCostTests(unittest.TestCase):
    def test_cost_adds_cache_miss_cache_hit_and_output(self) -> None:
        # The hit and miss counts differ on purpose: with equal counts, swapping
        # the two prices by mistake would give the same total.
        # cache miss: 800,000 x 0.30  / 1,000,000 = 0.24
        # cache hit:  200,000 x 0.006 / 1,000,000 = 0.0012
        # output:     100,000 x 1.20  / 1,000,000 = 0.12
        cost = estimate_cost(
            usage(
                input_tokens=1_000_000,
                cached_input_tokens=200_000,
                output_tokens=100_000,
            ),
            TEST_PRICING,
        )

        # Floats are not exact (0.1 + 0.2 != 0.3), so compare to 7 decimal places.
        self.assertAlmostEqual(cost, 0.3612)

    def test_reasoning_tokens_are_not_counted_twice(self) -> None:
        # reasoning_tokens is part of output_tokens, so it must not change the cost.
        without_reasoning = estimate_cost(usage(output_tokens=1000), TEST_PRICING)
        with_reasoning = estimate_cost(
            usage(output_tokens=1000, reasoning_tokens=400), TEST_PRICING
        )

        self.assertAlmostEqual(with_reasoning, without_reasoning)

    def test_cache_hits_are_cheaper_than_misses(self) -> None:
        all_miss = estimate_cost(usage(input_tokens=1_000_000), DEEPSEEK_FLASH_PEAK)
        all_hit = estimate_cost(
            usage(input_tokens=1_000_000, cached_input_tokens=1_000_000),
            DEEPSEEK_FLASH_PEAK,
        )

        self.assertLess(all_hit, all_miss)

    def test_no_tokens_cost_nothing(self) -> None:
        self.assertEqual(estimate_cost(usage(), TEST_PRICING), 0)


if __name__ == "__main__":
    unittest.main()
