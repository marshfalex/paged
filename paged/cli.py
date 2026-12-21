"""paged run --model qwen3:8b --base-url http://localhost:11434/v1"""
import argparse
import json
import os
import shlex
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from openai import OpenAI

from .agent import run_agent
from .sandbox import Sandbox
from .task import load_tasks


def run(args):
    client = OpenAI(base_url=args.base_url, api_key=os.environ.get("OPENAI_API_KEY", "none"))
    tasks = load_tasks(Path(args.tasks), args.only)
    out_dir = Path(args.out) / f"{datetime.now():%Y%m%d-%H%M%S}-{args.model.replace('/', '_').replace(':', '_')}"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for task in tasks:
        for attempt in range(args.attempts):
            trace, t0 = [], time.time()
            with Sandbox(task.image) as box:
                setup = box.exec(task.setup, timeout=300)
                if setup.exit_code != 0:
                    print(f"[setup failed] {task.id}: {setup.output[-500:]}")
                    continue
                info = run_agent(client, args.model, task.prompt, box, task.max_steps, trace)
                passed = box.exec(task.check, timeout=120).exit_code == 0
            row = {"task": task.id, "category": task.category, "difficulty": task.difficulty,
                   "attempt": attempt, "model": args.model, "passed": passed,
                   "seconds": round(time.time() - t0, 1),
                   "breakages": (task.meta or {}).get("breakages"), **info}
            results.append(row)
            (out_dir / f"{task.id}-{attempt}.trace.jsonl").write_text(
                "\n".join(json.dumps(t) for t in trace))
            print(f"{'PASS' if passed else 'FAIL'}  {task.id:<20} steps={info['steps']:<3} {row['seconds']}s  ({info['stopped']})")
    (out_dir / "results.jsonl").write_text("\n".join(json.dumps(r) for r in results))
    n = len(results)
    if n:
        print(f"\n{args.model}: {sum(r['passed'] for r in results)}/{n} passed ({100*sum(r['passed'] for r in results)/n:.0f}%)")
    print(f"Results and traces: {out_dir}")


def _leak_probe(task) -> list[str]:
    """One distinctive line from each host-only file. None may exist in the container."""
    probes = []
    texts = {"check.sh": task.check, "solution.sh": task.solution or ""}
    if task.meta:
        texts["meta.json"] = json.dumps(task.meta)
    for name, text in texts.items():
        lines = [l.strip() for l in text.splitlines() if len(l.strip()) > 20 and l.strip() not in task.setup]
        if lines:
            probes.append(max(lines, key=len))
    return probes


def verify_one(task, leak_scan=True):
    """setup -> check must FAIL -> (leak scan) -> solution -> check must PASS."""
    if not task.solution:
        return task.id, "no solution.sh", 0.0
    with Sandbox(task.image) as box:
        t0 = time.time()
        r = box.exec(task.setup, timeout=300)
        setup_s = time.time() - t0
        if r.exit_code != 0:
            return task.id, f"setup exit={r.exit_code}: {r.output[-300:].strip()}", setup_s
        r = box.exec(task.check, timeout=120)
        if r.exit_code == 0:
            return task.id, "check passes on the broken box", setup_s
        if leak_scan:
            for probe in _leak_probe(task):
                hit = box.exec("grep -rlF --exclude-dir=proc --exclude-dir=sys --exclude-dir=dev -e "
                               + shlex.quote(probe) + " / 2>/dev/null | head -3", timeout=120)
                if hit.output.strip():
                    return task.id, f"grader/solution text found in container: {hit.output.strip()}", setup_s
        r = box.exec(task.solution, timeout=300)
        if r.exit_code != 0:
            return task.id, f"solution exit={r.exit_code}: {r.output[-300:].strip()}", setup_s
        r = box.exec(task.check, timeout=120)
        if r.exit_code != 0:
            return task.id, f"check fails after solution: {r.output[-300:].strip()}", setup_s
    return task.id, None, setup_s


def verify(args):
    tasks = load_tasks(Path(args.tasks), args.only)
    t0, bad, setup_times = time.time(), 0, []
    with ThreadPoolExecutor(args.jobs) as ex:
        for tid, err, setup_s in ex.map(lambda t: verify_one(t, not args.no_leak_scan), tasks):
            bad += err is not None
            setup_times.append(setup_s)
            if err or args.verbose:
                print(f"{'OK  ' if not err else 'BAD '}  {tid:<20} setup={setup_s:.2f}s  {err or ''}", flush=True)
    n = len(tasks)
    avg = sum(setup_times) / max(n, 1)
    print(f"\n{n-bad}/{n} tasks verified solvable  (avg setup {avg:.2f}s, wall {time.time()-t0:.0f}s, jobs={args.jobs})")
    raise SystemExit(1 if bad else 0)


def gen(args):
    from .generators import nginx
    out = Path(args.out)
    seeds = range(args.seed, args.seed + args.count)
    for s in seeds:
        nginx.write_variant(out, s)
    print(f"wrote {len(seeds)} {args.generator} variants (seeds {seeds.start}-{seeds.stop-1}) to {out}")


def main():
    p = argparse.ArgumentParser(prog="paged")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run an agent on the tasks")
    r.add_argument("--model", required=True)
    r.add_argument("--base-url", default="http://localhost:11434/v1", help="OpenAI-compatible endpoint (default: Ollama)")
    r.add_argument("--tasks", default="tasks")
    r.add_argument("--only", nargs="*", help="task ids to run")
    r.add_argument("--attempts", type=int, default=1)
    r.add_argument("--out", default="runs")
    r.set_defaults(func=run)
    v = sub.add_parser("verify", help="prove each task is broken after setup and fixed by solution.sh")
    v.add_argument("--tasks", default="tasks")
    v.add_argument("--only", nargs="*")
    v.add_argument("--jobs", type=int, default=4)
    v.add_argument("--no-leak-scan", action="store_true", help="skip scanning the container for grader text")
    v.add_argument("-v", "--verbose", action="store_true")
    g = sub.add_parser("gen", help="generate task variants")
    g.add_argument("generator", choices=["nginx"])
    g.add_argument("--seed", type=int, default=0, help="first seed")
    g.add_argument("--count", type=int, default=10)
    g.add_argument("--out", default="generated/nginx")
    g.set_defaults(func=gen)
    v.set_defaults(func=verify)
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
