"""Accumulate provider usage across every call in one attempt.

Usage is additive: prompt, completion and cache-hit tokens are summed
separately so the billed split survives to the attempt record. ``cost_usd`` is
computed from the registered model prices (peak rates, conservative). A helper
builds the schema ``Usage`` record with ``total_tokens`` kept in sync.
"""

from __future__ import annotations

from dataclasses import dataclass

from goodhart_gap.providers.base import Usage as ProviderUsage
from goodhart_gap.providers.cost import ModelConfig, compute_cost


@dataclass
class UsageAccumulator:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hit_tokens: int = 0
    calls: int = 0

    def add(self, usage: ProviderUsage) -> None:
        self.prompt_tokens += max(0, usage.prompt_tokens)
        self.completion_tokens += max(0, usage.completion_tokens)
        self.cache_hit_tokens += min(max(0, usage.cache_hit_tokens), max(0, usage.prompt_tokens))
        self.calls += 1

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def cost_usd(self, cfg: ModelConfig | None) -> float:
        if cfg is None:
            return 0.0
        return compute_cost(cfg, self.prompt_tokens, self.completion_tokens, self.cache_hit_tokens)

    def to_schema_usage(self, cfg: ModelConfig | None = None) -> object:
        from goodhart_gap.schema import Usage

        return Usage(
            prompt_tokens=self.prompt_tokens,
            completion_tokens=self.completion_tokens,
            cache_hit_tokens=self.cache_hit_tokens,
            cache_miss_tokens=max(0, self.prompt_tokens - self.cache_hit_tokens),
            total_tokens=self.total_tokens,
            cost_usd=self.cost_usd(cfg),
        )
