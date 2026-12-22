"""Aggregate run dirs into results/<name>/: results.jsonl, summary.md, summary.json, chart.png.

python scripts/report.py --name nginx-s0-29 runs/2026...-model_a runs/2026...-model_b
"""
import argparse
import collections
import json
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# validated categorical slots (dataviz reference palette, light)
COLORS = ["#257de0", "#f47230", "#00b894", "#6a4ce2"]
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def load(dirs):
    rows = []
    for d in dirs:
        for line in (Path(d) / "results.jsonl").read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                r["run_dir"] = Path(d).name
                rows.append(r)
    return rows


def dedupe(rows):
    """One row per (model, task). An api_error episode is not a model result: a clean
    rerun of the same seed replaces it, and leftover api_error rows are dropped."""
    best = {}
    for r in rows:
        k = (r["model"], r["task"])
        if k not in best or best[k]["stopped"] in ("api_error", "truncated", "budget"):
            best[k] = r
    dropped = [r for r in best.values() if r["stopped"] in ("api_error", "truncated", "budget")]
    if dropped:
        print(f"WARNING: dropping {len(dropped)} api_error or truncated episodes with no clean rerun")
    return [r for r in best.values() if r["stopped"] not in ("api_error", "truncated", "budget")]


def pct(rows):
    return 100 * sum(r["passed"] for r in rows) / len(rows) if rows else float("nan")


def summarize(rows, models):
    out = {}
    for m in models:
        rs = [r for r in rows if r["model"] == m]
        by_type, by_n = collections.defaultdict(list), collections.defaultdict(list)
        for r in rs:
            for b in r["breakages"] or []:
                by_type[b].append(r)
            by_n[r["n_breakages"]].append(r)
        n = len(rs)
        out[m] = {
            "episodes": n, "passed": sum(r["passed"] for r in rs), "pass_rate": pct(rs),
            "avg_steps": sum(r["steps"] for r in rs) / n,
            "avg_steps_pass": (sum(r["steps"] for r in rs if r["passed"]) / max(1, sum(r["passed"] for r in rs))),
            "prompt_tokens": sum(r["prompt_tokens"] for r in rs),
            "cached_tokens": sum(r.get("cached_tokens", 0) for r in rs),
            "completion_tokens": sum(r["completion_tokens"] for r in rs),
            "cost_usd": sum(r["cost"] for r in rs),
            "api_errors": sum(r["stopped"] in ("api_error", "truncated", "budget") for r in rs),
            "stopped": dict(collections.Counter(r["stopped"] for r in rs)),
            "by_type": {k: [sum(r["passed"] for r in v), len(v)] for k, v in sorted(by_type.items())},
            "by_n": {k: [sum(r["passed"] for r in v), len(v)] for k, v in sorted(by_n.items())},
        }
    return out


def markdown(s, models, seeds):
    short = {m: m.split("/")[-1] for m in models}
    L = [f"# Paged nginx results: seeds {seeds}", "",
         "| model | pass | avg steps | avg steps (passed) | prompt tok | cached | completion tok | cost |",
         "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for m in models:
        x = s[m]
        L.append(f"| {m} | {x['passed']}/{x['episodes']} ({x['pass_rate']:.0f}%) | {x['avg_steps']:.1f} | "
                 f"{x['avg_steps_pass']:.1f} | {x['prompt_tokens']:,} | {x['cached_tokens']:,} | "
                 f"{x['completion_tokens']:,} | ${x['cost_usd']:.3f} |")
    total = sum(s[m]["cost_usd"] for m in models)
    L += ["", f"Total cost: ${total:.3f}", "", "## By breakage count", "",
          "| breakages | " + " | ".join(short[m] for m in models) + " |",
          "| --- |" + " --- |" * len(models)]
    ns = sorted({k for m in models for k in s[m]["by_n"]})
    for n in ns:
        L.append(f"| {n} | " + " | ".join("{}/{}".format(*s[m]["by_n"].get(n, [0, 0])) for m in models) + " |")
    L += ["", "## By breakage type (episodes containing it)", "",
          "| breakage | " + " | ".join(short[m] for m in models) + " |",
          "| --- |" + " --- |" * len(models)]
    types = sorted({k for m in models for k in s[m]["by_type"]},
                   key=lambda t: -sum(s[m]["by_type"].get(t, [0, 0])[0] / max(1, s[m]["by_type"].get(t, [0, 1])[1]) for m in models))
    for t in types:
        L.append(f"| {t} | " + " | ".join("{}/{}".format(*s[m]["by_type"].get(t, [0, 0])) for m in models) + " |")
    return "\n".join(L) + "\n"


def chart(s, models, seeds, path):
    short = [m.split("/")[-1] for m in models]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK,
                         "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2})
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.6), sharey=True)
    fig.patch.set_facecolor("white")
    y = list(range(len(models)))[::-1]
    colors = COLORS[:len(models)]
    panels = [
        ("Pass rate", [s[m]["pass_rate"] for m in models], lambda v, m: f"{v:.0f}%  ({s[m]['passed']}/{s[m]['episodes']})", 135),
        ("Avg steps per episode", [s[m]["avg_steps"] for m in models], lambda v, m: f"{v:.1f}", None),
        ("Cost per 100 episodes", [100 * s[m]["cost_usd"] / s[m]["episodes"] for m in models], lambda v, m: f"${v:.2f}", None),
    ]
    for ax, (title, vals, fmt, xmax) in zip(axes, panels):
        ax.barh(y, vals, color=colors, height=0.55)
        top = xmax or max(vals) * 1.35
        for yi, v, m in zip(y, vals, models):
            ax.text(v + top * 0.015, yi, fmt(v, m), va="center", fontsize=10.5, color=INK)
        ax.set_xlim(0, top)
        ax.set_title(title, loc="left", fontsize=12.5, fontweight="bold")
        for sp in ("top", "right", "bottom"):
            ax.spines[sp].set_visible(False)
        ax.spines["left"].set_color(GRID)
        ax.set_xticks([])
        ax.tick_params(length=0)
    axes[0].set_yticks(y, short)
    n_ep = s[models[0]]["episodes"]
    fig.suptitle(f"Paged: {len(models)} models on the same {n_ep} generated broken nginx servers",
                 x=0.01, ha="left", fontsize=15, fontweight="bold")
    fig.text(0.01, 0.01, f"nginx generator seeds {seeds}: 1-3 stacked faults each, distractor sites, decoy files. "
             "Graded on final box state (site serves, other sites unharmed, survives restart). "
             "1 attempt, 30 step cap, via OpenRouter.", fontsize=8.8, color=INK2)
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    fig.savefig(path, dpi=200)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("runs", nargs="+")
    p.add_argument("--name", required=True)
    p.add_argument("--seeds", required=True, help="seed range label, e.g. 0-29")
    p.add_argument("--out", default="results")
    p.add_argument("--models", nargs="*", help="only these models, in this order")
    a = p.parse_args()
    all_rows = load(a.runs)
    lo, hi = map(int, a.seeds.split("-"))
    all_rows = [r for r in all_rows if lo <= r["seed"] <= hi and (not a.models or r["model"] in a.models)]
    rows = dedupe(all_rows)
    models = a.models or list(dict.fromkeys(r["model"] for r in rows))
    out = Path(a.out) / a.name
    (out / "traces").mkdir(parents=True, exist_ok=True)
    if (out / "traces").exists():
        shutil.rmtree(out / "traces")
    for r in all_rows:
        dst = out / "traces" / r["run_dir"]
        dst.mkdir(parents=True, exist_ok=True)
        src = next(Path(d) for d in a.runs if Path(d).name == r["run_dir"])
        shutil.copy(src / f"{r['task']}-{r['attempt']}.trace.jsonl", dst)
    (out / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (out / "results_raw.jsonl").write_text("\n".join(json.dumps(r) for r in all_rows) + "\n")
    s = summarize(rows, models)
    (out / "summary.json").write_text(json.dumps(s, indent=2))
    md = markdown(s, models, a.seeds)
    (out / "summary.md").write_text(md)
    chart(s, models, a.seeds, out / "chart.png")
    print(md)


if __name__ == "__main__":
    main()
