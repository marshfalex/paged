"""Replay a trace in the terminal like a live session, for screen recording.

python scripts/replay.py results/<run>/traces/<dir>/<task>-0.trace.jsonl [--speed 1.0] [--max-output 12]
"""
import argparse
import json
import sys
import textwrap
import time

DIM, BOLD, RED, GREEN, CYAN, YEL, RESET = "\033[2m", "\033[1m", "\033[31m", "\033[32m", "\033[36m", "\033[33m", "\033[0m"


def typed(text, delay):
    for ch in text:
        sys.stdout.write(ch)
        sys.stdout.flush()
        time.sleep(delay)
    print()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("trace")
    p.add_argument("--model", default="")
    p.add_argument("--speed", type=float, default=1.0, help=">1 is faster")
    p.add_argument("--max-output", type=int, default=12, help="lines of tool output to show")
    a = p.parse_args()
    sp = lambda s: time.sleep(s / a.speed)
    events = [json.loads(l) for l in open(a.trace) if l.strip()]
    print("\033[2J\033[H", end="")
    for e in events:
        if e["type"] == "prompt":
            print(f"{RED}{BOLD}PAGE{RESET} {BOLD}{a.model}{RESET}")
            for line in e["prompt"].splitlines():
                print(f"{YEL}  {line}{RESET}")
            print(); sp(2.0)
        elif e["type"] == "model":
            if e.get("content") and not e.get("tool_calls"):
                print(f"{CYAN}agent:{RESET} " + textwrap.fill(e["content"].strip(), 100, subsequent_indent="       "))
                sp(1.5)
        elif e["type"] == "tool":
            if e["command"] is None:
                continue
            sys.stdout.write(f"{GREEN}root@prod-web-01:~#{RESET} ")
            typed(e["command"], 0.012 / a.speed)
            lines = e["output"].rstrip().splitlines()
            shown = lines[: a.max_output]
            for line in shown:
                print(f"{DIM}{line[:140]}{RESET}")
            if len(lines) > len(shown):
                print(f"{DIM}... ({len(lines) - len(shown)} more lines){RESET}")
            sp(0.9)
        elif e["type"] == "grade":
            print()
            if e["passed"]:
                print(f"{GREEN}{BOLD}GRADER: PASS{RESET}  site serves, other sites intact, survives restart")
            else:
                print(f"{RED}{BOLD}GRADER: FAIL{RESET}  {e['check_output'].strip()}")
        elif e["type"] == "error":
            print(f"{RED}api error: {e['error'][:200]}{RESET}")


if __name__ == "__main__":
    main()
