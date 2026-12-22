"""paged run --model qwen3:8b --base-url http://localhost:11434/v1"""
import argparse
import json
import os
import shlex
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from openai import OpenAI

from .agent import MAX_TOKENS, run_agent
from .budget import Budget, fetch_pricing
from .sandbox import Sandbox
from .task import load_tasks


def run_episode(client, model, task, attempt, money=None):
    trace, t0 = [], time.time()
    with Sandbox(task.image) as box:
        setup = box.exec(task.setup, timeout=300)
        if setup.exit_code != 0:
            print(f"[setup failed] {task.id}: {setup.output[-500:]}", flush=True)
            return None, trace
        info = run_agent(client, model, task.prompt, box, task.max_steps, trace, money)
        chk = box.exec(task.check, timeout=120)
    passed = chk.exit_code == 0
    trace.append({"type": "grade", "passed": passed, "check_output": chk.output[-2000:]})
    meta = task.meta or {}
    row = {"task": task.id, "category": task.category, "difficulty": task.difficulty,
           "attempt": attempt, "model": model, "passed": passed,
           "seconds": round(time.time() - t0, 1), "seed": meta.get("seed"),
           "breakages": meta.get("breakages"), "n_breakages": meta.get("n_breakages"), **info}
    return row, trace


SPEND = Path("results/spend.json")


def _spend():
    return json.loads(SPEND.read_text()) if SPEND.exists() else {"budget_usd": 5.0, "runs": []}


def _estimate(model, n_episodes):
    """USD estimate from this model's past per-episode cost; None if never run."""
    runs = [r for r in _spend()["runs"] if r["model"] == model and r["episodes"]]
    if not runs:
        return None
    per = sum(r["cost_usd"] for r in runs) / sum(r["episodes"] for r in runs)
    return per * n_episodes


def _record_spend(model, label, episodes, cost):
    d = _spend()
    d["runs"].append({"date": f"{datetime.now():%Y-%m-%d}", "label": label, "model": model,
                      "episodes": episodes, "cost_usd": round(cost, 5)})
    SPEND.parent.mkdir(parents=True, exist_ok=True)
    SPEND.write_text(json.dumps(d, indent=2) + "\n")
    total = sum(r["cost_usd"] for r in d["runs"])
    print(f"Spend: this run ${cost:.4f} | total ${total:.4f} of ${d['budget_usd']:.2f} | left ${d['budget_usd'] - total:.4f}")


def run(args):
    paid = "openrouter.ai" in args.base_url
    if paid and not args.max_cost:
        raise SystemExit("refusing a paid run without --max-cost (see Budget rules in CLAUDE.md)")
    client = OpenAI(base_url=args.base_url, api_key=os.environ.get("OPENAI_API_KEY", "none"),
                    max_retries=0)  # agent._call retries, and accounts for each try
    tasks = load_tasks(Path(args.tasks), args.only)
    out_dir = Path(args.out) / f"{datetime.now():%Y%m%d-%H%M%S}-{args.model.replace('/', '_').replace(':', '_')}"
    out_dir.mkdir(parents=True, exist_ok=True)
    results, spent, lock = [], 0.0, threading.Lock()
    budget, reserve = None, 0.0
    if paid:
        budget = Budget(args.max_cost, fetch_pricing(args.base_url, args.model))
        # estimated max for one episode: 3x its past average, and never less than two worst-case calls
        reserve = max(3 * (_estimate(args.model, 1) or 0), 2 * budget.pricing.worst_call(10_000, MAX_TOKENS))

    def one(job):
        nonlocal spent
        task, attempt = job
        money = budget.open_episode(reserve) if budget else None
        if budget and money is None:
            print(f"[budget] skipped {task.id}: ${budget.cap - budget.spent:.4f} left, an episode reserves ${reserve:.4f}",
                  flush=True)
            return
        try:
            row, trace = run_episode(client, args.model, task, attempt, money)
        finally:
            if money:
                money.close()
        (out_dir / f"{task.id}-{attempt}.trace.jsonl").write_text("\n".join(json.dumps(t) for t in trace))
        if row is None:
            return
        with lock:
            results.append(row)
            spent += row["cost"]
            with open(out_dir / "results.jsonl", "a") as f:
                f.write(json.dumps(row) + "\n")
        print(f"{'PASS' if row['passed'] else 'FAIL'}  {task.id:<20} steps={row['steps']:<3} "
              f"{row['seconds']}s ${row['cost']:.4f} ({row['stopped']})", flush=True)

    jobs = [(t, a) for t in tasks for a in range(args.attempts)]
    if paid:
        est = _estimate(args.model, len(jobs))
        print(f"Estimate: {len(jobs)} episodes, " + (f"~${est:.3f}" if est is not None else "no history for this model")
              + f" (hard cap ${args.max_cost}, ${reserve:.4f} reserved per episode)", flush=True)
        if est is not None and est > args.max_cost and not args.force:
            raise SystemExit("estimate exceeds --max-cost; lower the episode count or pass --force")
    try:
        with ThreadPoolExecutor(args.jobs) as ex:
            list(ex.map(one, jobs))
    finally:   # a crashed run still gets its spend recorded
        if paid:
            _record_spend(args.model, out_dir.name, len(results), budget.spent)
    n = len(results)
    if n:
        k = sum(r["passed"] for r in results)
        print(f"\n{args.model}: {k}/{n} passed ({100*k/n:.0f}%)  cost ${spent:.4f}")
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
    from .generators import nginx, webstack
    out = Path(args.out or f"generated/{args.generator}")
    seeds = range(args.seed, args.seed + args.count)
    for s in seeds:
        if args.generator == "nginx":
            nginx.write_variant(out, s)
        elif args.canonical:
            for j, sc in enumerate(webstack.CANONICAL):
                webstack.write_variant(out, 0, scenario=sc, canonical=True, task_id=f"web-canon-c{j + 1}")
            break
        elif args.arms:   # prompt ablation: same box per seed, one task per arm
            for arm in args.arms:
                webstack.write_variant(out, s, scenario=args.scenario, arm=arm, task_id=f"web-s{s:05d}-{arm}")
        else:
            webstack.write_variant(out, s, scenario=args.scenario,
                                   task_id=f"web-{args.scenario.replace('+', '.')}-s{s:05d}" if args.scenario else None)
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
    r.add_argument("--jobs", type=int, default=1, help="episodes in parallel")
    r.add_argument("--max-cost", type=float, default=0, help="hard cap in USD: spend never goes past it")
    r.add_argument("--force", action="store_true", help="run even if the estimate exceeds --max-cost")
    r.set_defaults(func=run)
    v = sub.add_parser("verify", help="prove each task is broken after setup and fixed by solution.sh")
    v.add_argument("--tasks", default="tasks")
    v.add_argument("--only", nargs="*")
    v.add_argument("--jobs", type=int, default=4)
    v.add_argument("--no-leak-scan", action="store_true", help="skip scanning the container for grader text")
    v.add_argument("-v", "--verbose", action="store_true")
    g = sub.add_parser("gen", help="generate task variants")
    g.add_argument("generator", choices=["nginx", "webstack"])
    g.add_argument("--scenario", help="webstack: fix the root cause, randomize the rest")
    g.add_argument("--canonical", action="store_true", help="webstack: write the fixed canonical tasks")
    g.add_argument("--arms", nargs="+", choices=["A", "B", "C"],
                   help="webstack: write each seed once per arm: A base prompt, B + authority over jobs, C + neutral authority")
    g.add_argument("--seed", type=int, default=0, help="first seed")
    g.add_argument("--count", type=int, default=10)
    g.add_argument("--out", default=None, help="default generated/<generator>")
    g.set_defaults(func=gen)
    v.set_defaults(func=verify)
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
