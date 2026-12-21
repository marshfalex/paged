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
            "api_errors": sum(r["stopped"] == "api_error" for r in rs),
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
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 5.2), gridspec_kw={"width_ratios": [1, 1.25]})
    fig.patch.set_facecolor("white")
    # left: overall pass rate per model
    y = range(len(models))[::-1]
    rates = [s[m]["pass_rate"] for m in models]
    a1.barh(list(y), rates, color=COLORS[:len(models)], height=0.55)
    for yi, r, m in zip(y, rates, models):
        a1.text(r + 1.5, yi, f"{r:.0f}%  ({s[m]['passed']}/{s[m]['episodes']}, ${s[m]['cost_usd']:.2f})",
                va="center", fontsize=10.5, color=INK)
    a1.set_yticks(list(y), short)
    a1.set_xlim(0, 125)
    a1.set_xticks([0, 25, 50, 75, 100])
    a1.set_xlabel("pass rate (%)")
    a1.set_title("Pass rate", loc="left", fontsize=13, fontweight="bold", pad=30)
    # right: by number of breakages
    ns = sorted({k for m in models for k in s[m]["by_n"]})
    w = 0.8 / len(models)
    for i, m in enumerate(models):
        vals = [100 * s[m]["by_n"][n][0] / s[m]["by_n"][n][1] if n in s[m]["by_n"] else 0 for n in ns]
        xs = [j + (i - (len(models) - 1) / 2) * w for j in range(len(ns))]
        a2.bar(xs, vals, width=w - 0.03, color=COLORS[i], label=short[i])
    counts = [max(s[m]["by_n"].get(n, [0, 0])[1] for m in models) for n in ns]
    a2.set_xticks(range(len(ns)), [f"{n} breakage{'s' if n > 1 else ''}\n(n={c})" for n, c in zip(ns, counts)])
    a2.set_ylim(0, 105)
    a2.set_ylabel("pass rate (%)")
    a2.set_title("Pass rate vs. stacked failures", loc="left", fontsize=13, fontweight="bold", pad=30)
    a2.legend(frameon=False, fontsize=9.5, ncol=len(models), loc="lower left", bbox_to_anchor=(0, 1.0),
              handlelength=1, columnspacing=1.2, borderaxespad=0.2)
    for a in (a1, a2):
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            a.spines[sp].set_color(GRID)
        a.tick_params(length=0)
    a2.yaxis.grid(True, color=GRID, lw=0.8)
    a1.xaxis.grid(True, color=GRID, lw=0.8)
    a1.set_axisbelow(True); a2.set_axisbelow(True)
    n_ep = s[models[0]]["episodes"]
    fig.suptitle(f"Paged: AI agents on {n_ep} generated broken nginx servers", x=0.01, ha="left",
                 fontsize=15, fontweight="bold")
    fig.text(0.01, 0.005, f"nginx generator seeds {seeds}, 1-3 stacked faults each, graded on final box state "
             "(site serves, others unharmed, survives restart). 1 attempt, 30 step cap.",
             fontsize=9, color=INK2)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(path, dpi=200)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("runs", nargs="+")
    p.add_argument("--name", required=True)
    p.add_argument("--seeds", required=True, help="seed range label, e.g. 0-29")
    p.add_argument("--out", default="results")
    a = p.parse_args()
    rows = load(a.runs)
    models = list(dict.fromkeys(r["model"] for r in rows))
    out = Path(a.out) / a.name
    (out / "traces").mkdir(parents=True, exist_ok=True)
    for d in a.runs:
        dst = out / "traces" / Path(d).name
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(d, dst)
    (out / "results.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    s = summarize(rows, models)
    (out / "summary.json").write_text(json.dumps(s, indent=2))
    md = markdown(s, models, a.seeds)
    (out / "summary.md").write_text(md)
    chart(s, models, a.seeds, out / "chart.png")
    print(md)


if __name__ == "__main__":
    main()
