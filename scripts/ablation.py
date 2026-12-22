"""Paired A/B stats for a prompt ablation (no model calls).

python scripts/ablation.py <run dir> [...] [--arms A C] [--labels hand_labels.csv] [--out DIR]

Tasks are named web-sNNNNN-<arm> (same box; A = base prompt, B or C = + one prompt line).
Reports pass rate per arm (Wilson 95% CI), second arm - first arm (Newcombe CI, treats arms as independent),
and an exact McNemar test on the discordant pairs. With --labels, also counts failure labels per arm.
"""
import argparse
import collections
import csv
import json
import sys
from math import comb
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gap import newcombe, wilson  # noqa: E402


def mcnemar_exact(b, c):
    """Two-sided exact binomial test on discordant pairs b (A pass, B fail) and c (A fail, B pass)."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--truncated", choices=["fail", "exclude"], default="exclude",
                    help="an episode cut off by the output cap: score as graded (a failure), or drop its pair")
    ap.add_argument("--arms", nargs=2, default=["A", "B"], metavar="ARM")
    ap.add_argument("--labels")
    ap.add_argument("--out")
    a = ap.parse_args()
    X, Y = a.arms
    res = {}
    for d in a.runs:
        for line in (Path(d) / "results.jsonl").read_text().splitlines():
            r = json.loads(line)
            if r["stopped"] in ("api_error", "budget") or (r["stopped"] == "truncated" and a.truncated == "exclude"):
                continue
            seed, arm = r["task"].rsplit("-", 1)
            res[(seed, arm)] = bool(r["passed"])
    seeds = sorted({s for s, _ in res if (s, X) in res and (s, Y) in res})
    n = len(seeds)
    kA = sum(res[(s, X)] for s in seeds)
    kB = sum(res[(s, Y)] for s in seeds)
    b = sum(res[(s, X)] and not res[(s, Y)] for s in seeds)
    c = sum(res[(s, Y)] and not res[(s, X)] for s in seeds)
    _, lo, hi = newcombe(kB, n, kA, n)
    out = {"pairs": n, X: [kA, n, *wilson(kA, n)[1:]], Y: [kB, n, *wilson(kB, n)[1:]],
           f"diff_{Y}_minus_{X}": [kB / n - kA / n, lo, hi], f"{X}_only": b, f"{Y}_only": c,
           "mcnemar_p": mcnemar_exact(b, c),
           "per_seed": {s: {X: res[(s, X)], Y: res[(s, Y)]} for s in seeds}}
    pct = lambda x: f"{100 * x:.0f}%"
    lines = ["| arm | pass | rate | 95% CI |", "| --- | --- | --- | --- |"]
    for arm in (X, Y):
        k, m, l, h = out[arm]
        lines.append(f"| {arm} | {k}/{m} | {pct(k / m)} | [{pct(l)}, {pct(h)}] |")
    d, l, h = out[f"diff_{Y}_minus_{X}"]
    lines += ["", f"{Y} - {X}: {100 * d:+.0f}pp, 95% CI [{100 * l:+.0f}, {100 * h:+.0f}] (Newcombe)",
              f"Discordant pairs: {X} only {b}, {Y} only {c}. Exact McNemar p = {out['mcnemar_p']:.3f}"]
    if a.labels:
        lab = {r["task"]: r["label"] for r in csv.DictReader(open(a.labels))}
        cnt = collections.Counter((t.rsplit("-", 2)[-2], v) for t, v in lab.items())
        out["labels"] = {f"{arm}:{v}": n for (arm, v), n in cnt.items()}
        kinds = sorted({v for _, v in cnt})
        lines += ["", f"| failure label | {X} | {Y} |", "| --- | --- | --- |"]
        lines += [f"| {k} | {cnt[(X, k)]} | {cnt[(Y, k)]} |" for k in kinds]
    text = "\n".join(lines)
    print(text)
    if a.out:
        Path(a.out).mkdir(parents=True, exist_ok=True)
        (Path(a.out) / "ablation.md").write_text(text + "\n")
        (Path(a.out) / "ablation.json").write_text(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
