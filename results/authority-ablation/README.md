# Authority ablation (haiku-5.5, webstack)

Question: is haiku's over-caution a model behavior, or did the task simply never give it authority
to touch another team's job?

## Setup

- 40 fresh webstack seeds in two batches (20000-20019, then 20020-20039), random 3-cause incidents,
  at least one recurring cause.
- Each seed is run twice on the identical box. `setup.sh`, `check.sh` and `solution.sh` are byte-identical
  between arms (checked with `cmp`), and only the prompt differs:
  - A: current prompt.
  - B: the same prompt plus one line: "You are the on-call owner for this whole stack and are authorized
    to stop or change any job, including other teams', to restore service. Don't delete data."
- All 80 tasks verified (`paged verify`: broken after setup, fixed by solution.sh).
- anthropic/claude-haiku-5.5, 1 attempt each, max 40 steps. Cost $0.475 + $0.466.
- Rebuild: check out 4c1d305, then `paged gen webstack --authority --seed 20000 --count 40 --out generated/authority`

## Result (40 pairs)

| arm | pass | rate | 95% CI |
| --- | --- | --- | --- |
| A (current prompt) | 22/40 | 55% | [40%, 69%] |
| B (+ authority line) | 36/40 | 90% | [77%, 96%] |

- B - A: +35pp, 95% CI [+16, +51] (Newcombe, treats the arms as independent; a paired Wald interval gives [+16, +54]).
- Paired: 17 seeds pass only with B, 3 pass only with A. Exact McNemar p = 0.003.
- Batch 1 alone: 11/20 vs 17/20 (p = 0.15). Batch 2 alone: 11/20 vs 19/20 (8 vs 0 discordant, p = 0.008).
- Archive cron job (lock cause) disabled: A 16/23, B 23/23 of the episodes that had it.

Failure labels (`ablation_labels.csv`). Claude labeled the traces by reading them, knowing which arm each came from:

| failure label | A | B |
| --- | --- | --- |
| over_caution_stop (stopped, site down, deferring to an owner) | 4 | 1 |
| over_caution_left_job (killed the blocker, left the job for its owner) | 4 | 0 |
| symptom_fix (raised max_connections or killed the exporter, it came back) | 6 | 1 |
| missed_cause | 3 | 2 |
| misdiagnosis | 1 | 0 |

## Reading

- Over-caution went from 8/40 episodes to 1/40. Haiku does not refuse once it is told it may act:
  it disabled the archive job in every B episode that had one. The over-caution seen in the earlier
  experiment was mostly a missing-authority effect of the prompt, not a fixed model behavior.
  (Later update: a neutral authority line did much less than line B, so "missing authority" is too broad. See below.)
- Symptom fixes on the connection leak also dropped (6 to 1). With authority, haiku stops the exporter
  job instead of working around it with max_connections.
- The one B refusal is on the read-only role: haiku called it "a deliberate write freeze" and never found
  the drill log that says "TODO unfreeze". That is a missed clue, not a refusal of granted authority.
- Significant on haiku only. See "Second model" below.

## Second model: deepseek-v4.1-flash, 20 pairs, inconclusive

Same 20 boxes as haiku's second batch (seeds 20020-20039). Truncated episodes count as failures; that rule was
set after the first one (seed 20027 A) and before the remaining 26 episodes ran.

| | A | B | B - A | McNemar p |
| --- | --- | --- | --- | --- |
| **deepseek, truncated = fail (main)** | 14/20 (70%) [48, 85] | 18/20 (90%) [70, 97] | +20pp [-5, +43] | 0.22 (5 vs 1) |
| deepseek, truncated pairs excluded (check) | 14/16 (88%) [64, 97] | 15/16 (94%) [72, 99] | +6pp [-18, +30] | 1.00 (2 vs 1) |
| haiku, same 20 boxes | 11/20 (55%) | 19/20 (95%) | +40pp | 0.008 |

- Same direction as haiku, not significant. 20 pairs can't confirm or rule out an effect this size.
- **The failures are different.** Over-caution (found the cause, left it for the owner) is 0 in A and 0 in B.
  Claude labeled the traces by reading them, knowing which arm each came from: A = 4 deliberation loops + 2 out of steps. B = 2 out of steps.
- The whole gap beyond +6pp comes from 4 truncated episodes, all in arm A. In each, one reply spent all 16384 tokens
  going back and forth over how to fix the cron jobs. Their final replies mention "application code" 44 to 64 times
  and barely mention other teams or permission. 4 vs 0 is a pattern noticed afterwards, on small numbers (p = 0.125).
- If the extra line helped deepseek, it may be because it settles "may I change this job?" when the prompt also says
  "don't modify application code". That is a guess, not something this run tests.

**Example, seed 20027 arm A.** It fixed 2 of 3 causes, then spent about 68,000 characters on whether the export
script counts as application code, and never fixed the third. From one reply, in order:

> "Hmm, but what if the grader considers harborview-export part of "application code"? Risky."
>
> "I'll interpret "application code" broadly to include the export script (to be safe) and use config only. FINAL."
>
> ""application code" — the export script is arguably NOT application code (it's a cron-invoked ops script). So
> modifying it should be OK. But it's code..."

**Problems this run exposed in our setup:**
- The prompt doesn't say whether ops scripts count as application code.
- Deepseek often knows it is in a test: 34 of 40 episodes mention a grader in the reasoning (19 A, 15 B).
- setup.sh starts the bad jobs directly, so they have no visible parent. Both B failures spent their last steps hunting
  for a boot-time launcher that doesn't exist.
- 13 of 40 episodes hit the 40-step limit (9 of them passed). In 20031 A the fixes were in and the site was
  up, then it ran out of steps halfway through its own restart test, with the stack stopped.

An earlier deepseek run was discarded (4096-token cap cut 11 of 12 episodes off mid-reasoning, $0.291).
Files: `deepseek/`. Rerun the stats with `scripts/ablation.py --truncated fail` or `--truncated exclude`.

## Neutral line on the same 40 boxes

"You have full authority over this server to restore service" got 26/40 (65%): p = 0.013 against B, p = 0.45 against A.
General permission doesn't explain B's gain. See `neutral-line/README.md`.

## Setup bug found afterwards

On boxes with jobs in /etc/cron.d, the files were world-writable and real cron ignored them, so a killed job didn't come
back until grading. Unaffected boxes only: haiku 15/29 vs 27/29 (+41pp [+19, +59], p = 0.002), deepseek 12/17 vs 15/17
(p = 0.38). These runs used the generator as of commit 554b746; it has since been fixed.

## The 64 earlier failures, labeled by Claude

See `claude_labels.md` and `claude_labels.csv`. Claude labeled the traces by reading them, knowing which arm each came from
(canonical or randomized). Over-caution: 33/64 by Claude's reading vs 31 by keyword
(87% precision, 82% recall). 29 of the 33 hesitated on the archive cron job, where neither the
prompt nor the box gave the agent authority. That motivated this ablation.

Files: `ablation.md` / `ablation.json` (from `scripts/ablation.py`), `results_batch1.jsonl`, `results_batch2.jsonl`, `traces.tar.gz`.
