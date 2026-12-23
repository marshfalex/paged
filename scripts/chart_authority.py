"""Chart: haiku pass counts on the same 40 boxes with three endings to the prompt ($0, reads committed results).

python scripts/chart_authority.py   ->  docs/authority.png
"""
import json
import sys
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
from gap import wilson  # noqa: E402
from paged.generators.webstack import ARM_LINES  # noqa: E402

RES = ROOT / "results/authority-ablation"
BLUE, INK, INK2, GRID = "#257de0", "#191919", "#666666", "#e6e6e6"
N = 40


def counts():
    got = {}
    for f in ("results_batch1.jsonl", "results_batch2.jsonl", "neutral-line/results.jsonl"):
        for line in (RES / f).read_text().splitlines():
            r = json.loads(line)
            key = (r["seed"], r["task"][-1])
            assert key not in got, key
            got[key] = r["passed"]
    k = {a: [v for (_, arm), v in got.items() if arm == a] for a in "ACB"}
    assert all(len(v) == N for v in k.values())
    return {a: sum(v) for a, v in k.items()}


def main():
    k = counts()
    plt.rcParams.update({"font.family": ["Inter", "DejaVu Sans"], "text.color": INK})
    fig = plt.figure(figsize=(12, 7.6), facecolor="white")
    ax = fig.add_axes([0.07, 0.375, 0.90, 0.46])
    ax.set(xlim=(-0.5, 2.5), ylim=(0, 41))
    ax.set_yticks([0, 10, 20, 30, 40])
    ax.tick_params(length=0, labelsize=12, labelcolor=INK2)
    ax.set_xticks([])
    ax.grid(axis="y", color=GRID, lw=1)
    ax.set_axisbelow(True)
    for s in ax.spines.values():
        s.set_visible(False)
    w = 0.30
    for x, arm in enumerate("ACB"):
        _, lo, hi = wilson(k[arm], N)
        ax.add_patch(Rectangle((x - w / 2, 0), w, k[arm], color=BLUE, lw=0))
        ax.plot([x, x], [lo * N, hi * N], color=INK, lw=1.8, solid_capstyle="butt")
        for y in (lo * N, hi * N):
            ax.plot([x - 0.035, x + 0.035], [y, y], color=INK, lw=1.8)
        ax.text(x, 5, str(k[arm]), ha="center", va="center", fontsize=30, fontweight="bold", color="white")
        line = ARM_LINES[arm]
        text = textwrap.fill(f"“{line}”", 35) if line else "Nothing added"
        ax.text(x, -2.2, text, ha="center", va="top", fontsize=13, linespacing=1.4, color=INK if line else INK2)
    fig.text(0.03, 0.945, "Naming the jobs moved the score. General permission didn't clearly help.",
             fontsize=18.5, fontweight="bold")
    fig.text(0.03, 0.895, "Boxes fixed out of 40, by what was added to the end of the prompt. Claude Haiku 5.5, same 40 broken servers "
             "each time.", fontsize=13, color=INK2)
    fig.text(0.03, 0.035,
             "Lines are 95% confidence intervals (Wilson). Paired exact McNemar: right vs left p = 0.003, right vs middle p = 0.013, "
             "middle vs left p = 0.45.\n"
             "One model, one kind of incident, one attempt per box. The middle arm ran about a day after the other two. "
             "“Any job” may also be a hint:\na job is one of the root causes on every box.",
             fontsize=11, color=INK2, linespacing=1.5)
    fig.savefig(ROOT / "docs/authority.png", dpi=160)
    print(k)


if __name__ == "__main__":
    main()
