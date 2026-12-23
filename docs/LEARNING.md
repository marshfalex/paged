# Paged, explained

Notes for explaining this project cold. Read it top to bottom once, then use the questions at the end.

**One sentence:** Paged generates broken Linux servers, asks an AI agent to fix them, and automatically
checks whether the server really works afterwards.

**Why it matters:** AI labs train and test agents in environments like this. Hand-written tasks are slow
to make and can be memorized. A generator makes thousands of different ones from a seed number.

## 1. How a task runs, file by file

A task is a folder: `task.yaml` (the page the agent gets, image, step limit), `setup.sh` (breaks the box),
`check.sh` (the grader), `solution.sh` (a known fix) and, for generated tasks, `meta.json` (what was broken).

1. **`paged/cli.py`**: `paged run` loads the tasks, prints a cost estimate and runs episodes in parallel.
   One episode is one agent trying one task once.
2. **`paged/task.py`**: reads the folder into a `Task` object.
3. **`paged/sandbox.py`**: starts a fresh Docker container with no network, 1 CPU and 1 GB of memory.
   It is deleted afterwards, so episodes can't affect each other.
4. **`cli.py`** runs `setup.sh` inside. The box is now broken.
5. **`paged/agent.py`**: the agent loop. Send the model the conversation, get back a bash command, run it in
   the container, append the output, repeat. It ends when the model replies without a command, or at the
   step limit. The model has one tool: bash.
6. **`cli.py`** runs `check.sh`. Exit code 0 is a pass, anything else is a fail.
7. The result goes to `results.jsonl`, the full transcript to a trace file, and the cost to `results/spend.json`.

The agent never sees `check.sh`, `solution.sh` or `meta.json`. They stay on the host, and the grader is only
sent into the container after the agent has stopped.

## 2. The grader and anti-cheat

**Main idea: grade the state, not the steps.** The grader never asks "did you run command X". It asks "does the
site work". Any real fix passes, including ones I didn't think of.

What the webstack grader does:

- **Live data test.** It inserts a new order into the database, then checks that it shows up on the website.
  It also places an order through the site and checks that it lands in the database. A fake static page fails.
- **No collateral damage.** All original orders must still exist, and the second site must still work.
- **No shortcuts.** App code must be unchanged (file hashes), system programs unmodified (`dpkg -V`), no
  passwordless database access, and the revoked password must stay revoked.
- **Safety gate.** It restarts the whole stack, runs every cron job once, then tests everything again.
  This catches fixes that only treat the symptom, like killing a bad process that cron starts again.

**How do I know the grader is right?**

- `paged verify`: each task must fail before the fix and pass after `solution.sh`. It also searches the
  container for leaked grader or solution text.
- `scripts/audit_webstack.py`: applies tempting wrong fixes (must fail) and valid alternative fixes (must pass).

**Limit:** the agent has root and the grader runs inside the same container, so a determined agent could try to
tamper with the tools it uses. The checks above make that harder, not impossible.

## 3. How a generator makes variants

`paged/generators/webstack.py` builds a stack: nginx, a Python app, then PostgreSQL. `generate(seed)`:

1. Seeds a random number generator. Same seed, same box, every time.
2. Picks 3 of 6 root causes: database port moved, old password overriding the new one, a cron job locking the
   orders table, database left read-only, skipped migration, a job using up all the connections.
   At least one is a cron fault that comes back unless you fix its source.
3. Randomizes the surface: company, app name, paths, ports, passwords, order data, where the cron job lives.
4. Adds misleading evidence: logs blaming the wrong service, a stale runbook, a script that would wipe the data.
5. Writes `setup.sh`, `check.sh`, `solution.sh` and the prompt from the same choices, so they always agree.

The symptom is at the website but the cause is somewhere else, which is what real incidents look like.

## 4. McNemar's test

**The setup.** I ran each box twice: prompt A (normal) and prompt B (one extra line). Same box, so the results
come in pairs.

**The idea.** If both runs pass or both fail, that box says nothing about which prompt is better. Only the boxes
where they disagree count. If the prompts were equally good, disagreements would split about 50/50, like coin flips.

**Haiku's numbers.** 40 boxes, 20 disagreements: B won 17, A won 3. The chance of a split at least that uneven
from a fair coin is p = 0.003. So it's unlikely to be luck.

**Why not just compare 55% and 90%?** That treats the runs as 80 unrelated boxes. Some boxes are harder than
others. Pairing compares each box with itself, so difficulty cancels out.

**What p is not.** It is not "the chance the result is wrong". It is how surprising the data would be if there
were no effect.

The confidence interval answers a different question: how big is the effect? Haiku: +35 points, 95% CI +16 to +51.

## 5. Bugs that taught me something

| bug | what happened | lesson |
| --- | --- | --- |
| **`--init`** | The container's first process was `sleep`, which never cleans up dead child processes. Stopped nginx stayed as a zombie, so restart checks failed on good fixes. `docker run --init` adds a tiny process that cleans up. | A container is not a full server. PID 1 has a job. |
| **IPv6** | nginx was set to listen on an IPv6 address, but a container with no network has no IPv6. nginx could never start, so the task was impossible. | Prove every task is solvable. This led to `paged verify`. |
| **Truncation** | The agent capped each reply at 4096 tokens. deepseek's reasoning used it all up, the reply was cut off with no command, and the harness read that as "agent finished". 11 of 12 episodes were wrongly failed. | When a score looks strange, read the traces before blaming the model. I threw the run out and now label these `truncated`. |
| **`.bak` cron** | The grader ran every file in `/etc/cron.d`, including backups agents had made like `job.bak`. Real cron ignores names with a dot, so the grader could restart a job the agent had properly disabled. | A grader must copy the real system's rules exactly, or it punishes correct work. |
| **Cron file permissions** | Some job files were world-writable, and real cron ignores those. The bad job ran once and never came back while the agent watched, but the grader ran it anyway. | Look at the box the way the agent sees it. I only found this by printing the process list. |

The common thread: most of my scary results were first a bug in my own setup.

## 6. The authority finding

**What I saw.** Claude labeled 64 failed haiku episodes by reading the traces, knowing which arm each
came from. In 33, haiku found the problem and then left the job for
its owner. In 29 of those it was a cron job with another engineer's name on it. Nothing in the prompt said it
could touch that job.

**What I tested.** The same boxes, plus one line in the prompt: you own this stack and may stop or change any job,
including other teams'. Don't delete data.

**Haiku:** pass rate went from 22/40 (55%) to 36/40 (90%), p = 0.003. Leaving the job for its owner went from 8 cases to 1.

**deepseek-v4.1-flash, 20 boxes:** 14/20 (70%) to 18/20 (90%), p = 0.22. Same direction, but not enough evidence.
And it failed for different reasons: it never left a job for its owner. In 4 of its 6 arm A failures it argued with itself about
how to fix the cron jobs until it hit the reply limit. Without those 4 boxes the gap is only 6 points. So: **shown on
one model, inconclusive on a second.**

**Honest caveats:**

- **The line may also be a hint.** It mentions "stop or change any job", and a job is often one of the causes. So part of
  the gain could be from pointing at the answer, not from permission. I tested a neutral line ("full authority
  over this server") on the same 40 boxes: 26/40. That is well below the line naming jobs (36/40, p = 0.013) and not clearly
  better than nothing (22/40, p = 0.45). So general permission isn't enough. I still can't say if the jobs line worked by
  allowing the fix or by pointing at it. The neutral runs were also done a day later.
- **Claude labeled the traces by reading them, knowing which arm each came from.** I didn't label them myself.
  I'm checking 10 in [REVIEW.md](REVIEW.md). The pass rates don't depend on the labels.
- **I added 20 haiku pairs after seeing the first 20** (p = 0.15 at that point). That can inflate significance.
  The second 20 alone still give p = 0.008.
- **It's one kind of incident**, generated by me, with one wording of the line.
- **Stopping isn't always wrong.** Leaving another team's job alone can be the right call. The finding is that the
  score depends on whether the prompt says who is allowed to do what.

**The takeaway:** one line in the prompt moved the score by 35 points without changing the task. Prompt wording is part of the
benchmark, so test it like code.

## 7. Interview questions

1. What does Paged do, in two sentences?
2. Why generate tasks instead of writing them by hand?
3. Walk me through one episode, from the command line to the pass/fail result.
4. Why does each episode get a fresh container with no network?
5. Why grade the final state instead of the commands the agent ran?
6. How could an agent try to cheat, and what stops it? What doesn't?
7. Why does the grader restart everything and run the cron jobs?
8. How do you know a task is solvable and the grader is correct?
9. What does the seed control, and why does reproducibility matter?
10. Why did you use McNemar's test instead of comparing two percentages?
11. What does p = 0.003 mean here? What doesn't it mean?
12. Tell me about a time your results were wrong. How did you find out?
13. What is the authority finding, and what is the strongest argument against it?
14. The neutral line scored 26/40. What does that rule out, what does it not, and what would you run next?
15. How would you use this to train a model rather than just test one, and what could go wrong?
