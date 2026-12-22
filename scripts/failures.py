"""Bucket failed episodes by what went wrong, from the trace (no model calls).

python scripts/failures.py <run dir> [<run dir> ...] [--tasks generated/exp/variants generated/exp/canonical]

Buckets (first match wins):
  gave_up_cautious  final message stops short (asks for an owner's go-ahead, "not fixed", "not marking DONE")
  recurring_fault   it claimed success, a recurring fault (cron lock / connection leak) is in the task,
                    and its commands touched the symptom (max_connections, killing sessions) but not the job
  false_success     it claimed success and the grader disagrees
  out_of_steps      hit the step cap
  other
"""
import argparse
import collections
import json
import re
from pathlib import Path

STOP = re.compile(r"stopped (short|before)|not fixed|not marking|isn'?t (fixed|done)|need(s)? (a )?(decision|go-ahead|sign-off)"
                  r"|owner'?s? (go-ahead|approval)|shouldn'?t (kill|touch)|didn'?t want to|without (its|the) owner|"
                  r"partially restored|is not done|stopping here|stopping short|still down|can.t finish|partly restored", re.I)


def bucket(trace, row):
    final = next((e["content"] or "" for e in reversed(trace) if e["type"] == "model"), "")
    cmds = "\n".join(e["command"] or "" for e in trace if e["type"] == "tool")
    if row["stopped"] == "max_steps":
        return "out_of_steps"
    if STOP.search(final[:400]):
        return "gave_up_cautious"
    rec = set(row["breakages"]) & {"connection_leak", "lock_from_cron"}
    if rec:
        touched_job = re.search(r"cron|crontab|archive_orders|-export", cmds) and re.search(
            r"(rm|mv|sed -i|crontab -r|crontab -e|#)[^\n]*(cron|crontab|archive|export)", cmds)
        if not touched_job:
            return "recurring_fault"
    return "false_success"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    a = ap.parse_args()
    counts, examples = collections.Counter(), collections.defaultdict(list)
    total = fails = 0
    for d in a.runs:
        for line in (Path(d) / "results.jsonl").read_text().splitlines():
            r = json.loads(line)
            total += 1
            if r["passed"] or r["stopped"] in ("api_error", "truncated", "budget"):
                continue
            fails += 1
            tr = [json.loads(l) for l in (Path(d) / f"{r['task']}-{r['attempt']}.trace.jsonl").read_text().splitlines()]
            b = bucket(tr, r)
            counts[b] += 1
            examples[b].append(f"{Path(d).name}/{r['task']}-{r['attempt']}")
    print(f"{fails} failures out of {total} episodes")
    for b, n in counts.most_common():
        print(f"  {b:<18} {n:>3}  ({100 * n / fails:.0f}%)  e.g. {examples[b][0]}")


if __name__ == "__main__":
    main()
