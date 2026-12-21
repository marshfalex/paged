"""Re-grade an episode for $0: fresh box from the task, replay the agent's commands in order, run the current check.

python scripts/regrade.py <task dir> <trace.jsonl>
Timing differs from the live run (cron fires at other moments), so treat it as a check on grader bugs, not a rerun.
"""
import json
import sys
from pathlib import Path

from paged.sandbox import Sandbox
from paged.task import load_task

task, trace = load_task(Path(sys.argv[1])), Path(sys.argv[2])
cmds = [e["command"] for e in map(json.loads, trace.read_text().splitlines()) if e.get("type") == "tool" and e.get("command")]
with Sandbox(task.image) as box:
    box.exec(task.setup, timeout=300)
    for c in cmds:
        box.exec(c, timeout=60)
    r = box.exec(task.check, timeout=180)
print(f"{task.id}: replayed {len(cmds)} commands -> {'PASS' if r.exit_code == 0 else r.output.strip()}")
