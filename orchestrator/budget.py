"""Weighted token accounting. Cached reads are ~10% cost, cache writes ~125%, output ~5x input."""
from dataclasses import dataclass, field


def weigh(usage) -> float:
    g = lambda k: getattr(usage, k, 0) or 0
    return (g("input_tokens") + 1.25 * g("cache_creation_input_tokens")
            + 0.1 * g("cache_read_input_tokens") + 5 * g("output_tokens"))


@dataclass
class Budget:
    task_cap: float
    run_cap: float
    run_spent: float = 0.0
    task_spent: float = 0.0
    raw: dict = field(default_factory=lambda: {"in": 0, "out": 0, "cache_r": 0, "cache_w": 0})

    def add(self, usage) -> float:
        w = weigh(usage)
        self.task_spent += w
        self.run_spent += w
        self.raw["in"] += getattr(usage, "input_tokens", 0) or 0
        self.raw["out"] += getattr(usage, "output_tokens", 0) or 0
        self.raw["cache_r"] += getattr(usage, "cache_read_input_tokens", 0) or 0
        self.raw["cache_w"] += getattr(usage, "cache_creation_input_tokens", 0) or 0
        return w

    def reset_task(self, cap: float):
        self.task_cap, self.task_spent = cap, 0.0

    @property
    def task_exceeded(self) -> bool:
        return self.task_spent >= self.task_cap

    @property
    def run_exceeded(self) -> bool:
        return self.run_spent >= self.run_cap
