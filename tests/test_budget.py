"""The cap must hold under parallel load, pricey surprises and failed calls."""
import random
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from paged.budget import Budget, BudgetStop, Pricing

P = Pricing({"prompt": "0.0000001", "completion": "0.0000005", "input_cache_write": "0.000000125",
             "overrides": [{"min_prompt_tokens": 100000, "prompt": "0.0000005", "completion": "0.0000025"}]})


@pytest.mark.parametrize("seed", range(30))
def test_never_exceeds_cap(seed):
    b, peak, lock = Budget(0.10, P), [0.0], threading.Lock()

    def episode(i):
        rng = random.Random(seed * 1000 + i)
        e = b.open_episode(0.02)
        if e is None:
            return "skipped"
        try:
            toks = 1000
            for _ in range(rng.randint(1, 40)):
                toks += rng.randint(100, 9000)
                e.before_call(toks, 16384)
                worst = e.pending
                e.after_call(rng.choice([worst, worst * rng.random(), None]))   # up to the worst case, or unknown
                with lock:
                    peak[0] = max(peak[0], b.spent)
            return "done"
        except BudgetStop:
            return "budget"
        finally:
            e.close()

    with ThreadPoolExecutor(6) as ex:
        out = list(ex.map(episode, range(40)))
    assert peak[0] <= 0.10 + 1e-9 and b.spent <= 0.10 + 1e-9
    assert abs(b.reserved) < 1e-9
    assert out.count("skipped") > 0   # the cap did bind, and nothing deadlocked


def test_price_tier_above_100k():
    assert P.worst_call(100_000, 1000) > 4 * P.worst_call(99_000, 1000)


def test_episode_too_big_for_cap():
    assert Budget(0.01, P).open_episode(0.02) is None
