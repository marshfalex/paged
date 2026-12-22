"""Hard spend cap for paid runs.

Two layers, so spend cannot pass the cap:
1. An episode only starts once its estimated max cost is reserved out of what is left.
2. Before every model call the call's worst case (whole prompt uncached + a full max_tokens reply) must fit in
   the episode's reservation. If not, the reservation grows from unreserved money, or the episode stops ("budget").
"""
import json
import threading
import urllib.request

CHARS_PER_TOKEN = 2.0   # deliberately pessimistic (real text is 3-4), so prompt size is over-estimated


class BudgetStop(Exception):
    """The next call could push total spend past the cap."""


class Pricing:
    """USD per token, taking the dearest rate that could apply at a given prompt size."""

    def __init__(self, p: dict):
        self.tiers = [(0, p)] + [(o.get("min_prompt_tokens", 0), {**p, **o}) for o in p.get("overrides") or []]

    def worst_call(self, prompt_tokens: float, max_tokens: int) -> float:
        tiers = [t for lo, t in self.tiers if lo <= prompt_tokens]
        # cache writes can cost more than plain input
        inp = max(float(t.get(k) or 0) for t in tiers for k in ("prompt", "input_cache_write"))
        out = max(float(t["completion"]) for t in tiers)
        per_request = max(float(t.get("request") or 0) for t in tiers)
        return prompt_tokens * inp + max_tokens * out + per_request


def fetch_pricing(base_url: str, model: str) -> Pricing:
    with urllib.request.urlopen(base_url.rstrip("/") + "/models", timeout=30) as r:
        for m in json.load(r)["data"]:
            if m["id"] == model:
                return Pricing(m["pricing"])
    raise SystemExit(f"no pricing found for {model}; refusing a paid run without a hard cap")


class Budget:
    def __init__(self, cap: float, pricing: Pricing):
        self.cap, self.pricing = cap, pricing
        self.spent = self.reserved = 0.0   # spent includes worst-case charges for calls with unknown cost
        self.cond = threading.Condition()

    def open_episode(self, amount: float):
        """Block until `amount` can be reserved. None if it can't fit even with nothing in flight."""
        with self.cond:
            while self.spent + self.reserved + amount > self.cap:
                if self.reserved <= 1e-12:
                    return None
                self.cond.wait()
            self.reserved += amount
            return Episode(self, amount)


class Episode:
    def __init__(self, budget: Budget, amount: float):
        self.b, self.left, self.pending = budget, amount, 0.0

    def before_call(self, prompt_tokens: float, max_tokens: int):
        worst = self.b.pricing.worst_call(prompt_tokens, max_tokens)
        with self.b.cond:
            need = worst - self.left
            if need > 0:
                if self.b.spent + self.b.reserved + need > self.b.cap:
                    raise BudgetStop(f"next call could cost ${worst:.4f}")
                self.b.reserved += need
                self.left += need
            self.pending = worst

    def after_call(self, cost: float | None):
        """cost=None: the call failed in a way that may still be billed, so charge its worst case."""
        cost = self.pending if cost is None else cost
        with self.b.cond:
            self.b.spent += cost
            used = min(cost, self.left)
            self.left -= used
            self.b.reserved -= used
            self.pending = 0.0

    def close(self):
        with self.b.cond:
            self.b.reserved -= self.left
            self.left = 0.0
            if self.b.reserved < 1e-9:
                self.b.reserved = 0.0
            self.b.cond.notify_all()
