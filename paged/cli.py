"""paged run --model qwen3:8b --base-url http://localhost:11434/v1"""
import argparse
import json
import os
import time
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
                   "seconds": round(time.time() - t0, 1), **info}
            results.append(row)
            (out_dir / f"{task.id}-{attempt}.trace.jsonl").write_text(
                "\n".join(json.dumps(t) for t in trace))
            print(f"{'PASS' if passed else 'FAIL'}  {task.id:<20} steps={info['steps']:<3} {row['seconds']}s  ({info['stopped']})")
    (out_dir / "results.jsonl").write_text("\n".join(json.dumps(r) for r in results))
    n = len(results)
    if n:
        print(f"\n{args.model}: {sum(r['passed'] for r in results)}/{n} passed ({100*sum(r['passed'] for r in results)/n:.0f}%)")
    print(f"Results and traces: {out_dir}")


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
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
