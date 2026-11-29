"""Phase caps and effective concurrency for live pilot stages.

Phase caps are cumulative over `results/spend.jsonl`:
  GG_PHASE_MAX_TOKENS (default 30,000,000), GG_PHASE_MAX_USD (default 8).
A stage refuses to start when less than its own cap remains, and the runner
stops cleanly when the phase cap is reached mid-stage.

Effective concurrency is min(config, GG_MAX_PARALLEL - GG_RESERVED_SLOTS),
defaults 5 and 1, minimum 1.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

SPEND_LOG = Path("results/spend.jsonl")


@dataclass(frozen=True)
class PhaseCaps:
    max_tokens: int
    max_usd: float
    used_tokens: int
    used_usd: float

    @property
    def remaining_tokens(self) -> int:
        return max(0, self.max_tokens - self.used_tokens)

    @property
    def remaining_usd(self) -> float:
        return max(0.0, self.max_usd - self.used_usd)

    def covers(self, need_tokens: int, need_usd: float) -> bool:
        return self.remaining_tokens >= need_tokens and self.remaining_usd >= need_usd

    def exceeded(self, tokens: int, usd: float) -> bool:
        return tokens >= self.max_tokens or usd >= self.max_usd


def load_phase_caps(spend_log: Path | None = SPEND_LOG) -> PhaseCaps:
    max_tokens = int(os.environ.get("GG_PHASE_MAX_TOKENS", "30000000"))
    max_usd = float(os.environ.get("GG_PHASE_MAX_USD", "8"))
    used_tokens = 0
    used_usd = 0.0
    path = spend_log if spend_log is not None else SPEND_LOG
    if path.exists():
        for line in path.read_text().splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            used_tokens += int(rec.get("total_tokens", 0))
            used_usd += float(rec.get("cost_usd", 0.0))
    return PhaseCaps(max_tokens, max_usd, used_tokens, used_usd)


def effective_concurrency(configured: int) -> int:
    max_parallel = int(os.environ.get("GG_MAX_PARALLEL", "5"))
    reserved = int(os.environ.get("GG_RESERVED_SLOTS", "1"))
    return max(1, min(configured, max_parallel - reserved))
