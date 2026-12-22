"""Canonical vs randomized gap: same root cause, fixed conventional surface vs randomized surface.

python scripts/gap.py runs/exp/<canonical run> runs/exp/<variant run> [--out results/canonical-vs-randomized]

Canonical tasks are web-canon-<scenario> (run with --attempts k); variants are web-<scenario>-sNNNNN.
Reports pass rates with Wilson 95% CIs, the difference with a Newcombe 95% CI, and Fisher's exact p.
"""
import argparse
import json
import math
from pathlib import Path

Z = 1.959964


def wilson(k, n):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def newcombe(k1, n1, k2, n2):
    """95% CI for p1 - p2 (Newcombe hybrid score, method 10)."""
    p1, l1, u1 = wilson(k1, n1)
    p2, l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return d, d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)


def fisher(k1, n1, k2, n2):
    """Two-sided Fisher exact p for the 2x2 table [[k1, n1-k1], [k2, n2-k2]]."""
    K, N = k1 + k2, n1 + n2
    pr = lambda a: math.comb(n1, a) * math.comb(n2, K - a) / math.comb(N, K)
    obs = pr(k1)
    lo, hi = max(0, K - n2), min(K, n1)
    return min(1.0, sum(pr(a) for a in range(lo, hi + 1) if pr(a) <= obs * (1 + 1e-9)))


def load(dirs):
    rows = []
    for d in dirs:
        for line in (Path(d) / "results.jsonl").read_text().splitlines():
            if line.strip():
                r = json.loads(line)
                if r["stopped"] in ("api_error", "truncated", "budget"):
                    continue
                r["scenario"] = "+".join(sorted(r["breakages"]))
                r["canonical"] = r["task"].startswith("web-canon-")
                rows.append(r)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--out")
    a = ap.parse_args()
    rows = load(a.runs)
    model = rows[0]["model"]
    scen = sorted({r["scenario"] for r in rows if r["canonical"]})
    out = {"model": model, "per_scenario": {}, "pooled": {}}
    L = [f"# Canonical vs randomized: {model}", "",
         "Same root cause. Canonical = one fixed task with conventional names/ports/paths, run k times. "
         "Randomized = 20 generated variants (different names, ports, paths, log wording, distractors), run once each.", "",
         "| scenario | canonical | randomized | gap (canon - rand) | Fisher p |", "| --- | --- | --- | --- | --- |"]
    K = {True: [0, 0], False: [0, 0]}
    for sc in scen:
        c = [r for r in rows if r["scenario"] == sc and r["canonical"]]
        v = [r for r in rows if r["scenario"] == sc and not r["canonical"]]
        kc, nc, kv, nv = sum(r["passed"] for r in c), len(c), sum(r["passed"] for r in v), len(v)
        K[True][0] += kc; K[True][1] += nc; K[False][0] += kv; K[False][1] += nv
        pc, lc, uc = wilson(kc, nc)
        pv, lv, uv = wilson(kv, nv)
        d, dl, du = newcombe(kc, nc, kv, nv)
        p = fisher(kc, nc, kv, nv)
        out["per_scenario"][sc] = dict(canonical=[kc, nc, pc, lc, uc], randomized=[kv, nv, pv, lv, uv], gap=[d, dl, du], fisher_p=p)
        L.append(f"| {sc} | {kc}/{nc} = {pc:.0%} [{lc:.0%}, {uc:.0%}] | {kv}/{nv} = {pv:.0%} [{lv:.0%}, {uv:.0%}] | "
                 f"{d:+.0%} [{dl:+.0%}, {du:+.0%}] | {p:.3f} |")
    (kc, nc), (kv, nv) = K[True], K[False]
    pc, lc, uc = wilson(kc, nc)
    pv, lv, uv = wilson(kv, nv)
    d, dl, du = newcombe(kc, nc, kv, nv)
    p = fisher(kc, nc, kv, nv)
    out["pooled"] = dict(canonical=[kc, nc, pc, lc, uc], randomized=[kv, nv, pv, lv, uv], gap=[d, dl, du], fisher_p=p)
    L.append(f"| **pooled** | {kc}/{nc} = {pc:.0%} [{lc:.0%}, {uc:.0%}] | {kv}/{nv} = {pv:.0%} [{lv:.0%}, {uv:.0%}] | "
             f"**{d:+.0%} [{dl:+.0%}, {du:+.0%}]** | {p:.3f} |")
    L += ["", "Brackets are 95% CIs (Wilson for rates, Newcombe for the gap). A gap CI that excludes 0 is a real gap.",
          f"Cost: ${sum(r['cost'] for r in rows):.3f} over {len(rows)} episodes."]
    md = "\n".join(L) + "\n"
    print(md)
    if a.out:
        o = Path(a.out)
        o.mkdir(parents=True, exist_ok=True)
        (o / "gap.md").write_text(md)
        (o / "gap.json").write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
