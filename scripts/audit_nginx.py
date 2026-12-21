"""Audit the nginx generator. Needs Docker and paged-base.

1. Each breakage type ALONE must break the box (no silent no-ops hidden by stacking).
2. The symptom in the prompt must match what a client actually sees after setup:
   down = connection fails, wrong = 200 without our content, error = HTTP 4xx/5xx.
Usage: python scripts/audit_nginx.py [--seeds 0-199] [--per-type 5]
"""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor

from paged.generators.nginx import BREAKAGES, generate, symptom
from paged.sandbox import Sandbox

PROBE = 'b=$(curl -s -m 5 -w "\\n%{{http_code}}" -H "Host: {host}" http://127.0.0.1/ 2>/dev/null); code=$(echo "$b" | tail -1); echo "$b" | grep -qF "{token}" && echo "$code ours" || echo "$code"'


def observed(code_line):
    code = code_line.split()[0] if code_line.split() else "000"
    if code == "000":
        return "down"
    if code.startswith(("4", "5")):
        return "error"
    return "ok" if "ours" in code_line else "wrong"


def audit(seed, force):
    g = generate(seed, force)
    m = g["meta"]
    token = next(l for l in g["check"].splitlines() if "serves" in l and m["host"] in l).split()[2].strip("'")
    with Sandbox("paged-base:latest") as box:
        if box.exec(g["setup"], timeout=120).exit_code:
            return seed, force, "setup failed"
        if box.exec(g["check"], timeout=120).exit_code == 0:
            return seed, force, "check PASSES on broken box"
        seen = observed(box.exec(PROBE.format(host=m["host"], token=token)).output.strip())
    if seen != m["symptom"]:
        return seed, force, f"prompt says {m['symptom']}, client sees {seen}"
    return seed, force, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0-199")
    ap.add_argument("--per-type", type=int, default=5)
    ap.add_argument("--jobs", type=int, default=8)
    a = ap.parse_args()
    lo, hi = map(int, a.seeds.split("-"))
    jobs = [(s, [b]) for b in BREAKAGES for s in range(a.per_type)]   # each type alone
    jobs += [(s, None) for s in range(lo, hi + 1)]                     # normal stacked variants
    bad = 0
    with ThreadPoolExecutor(a.jobs) as ex:
        for seed, force, err in ex.map(lambda j: audit(*j), jobs):
            if err:
                bad += 1
                print(f"BAD seed={seed} force={force}: {err}", flush=True)
    print(f"{len(jobs)-bad}/{len(jobs)} audits ok ({len(BREAKAGES)} types x {a.per_type} alone + {hi-lo+1} stacked)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
