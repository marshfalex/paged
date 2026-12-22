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
- Rebuild: `paged gen webstack --authority --seed 20000 --count 40 --out generated/authority`

## Result (40 pairs)

| arm | pass | rate | 95% CI |
| --- | --- | --- | --- |
| A (current prompt) | 22/40 | 55% | [40%, 69%] |
| B (+ authority line) | 36/40 | 90% | [77%, 96%] |

- B - A: +35pp, 95% CI [+16, +51] (Newcombe, treats the arms as independent; a paired Wald interval gives [+16, +54]).
- Paired: 17 seeds pass only with B, 3 pass only with A. Exact McNemar p = 0.003.
- Batch 1 alone: 11/20 vs 17/20 (p = 0.15). Batch 2 alone: 11/20 vs 19/20 (8 vs 0 discordant, p = 0.008).
- Archive cron job (lock cause) disabled: A 16/23, B 23/23 of the episodes that had it.

Hand-labeled failures (`ablation_labels.csv`):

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
- Symptom fixes on the connection leak also dropped (6 to 1). With authority, haiku stops the exporter
  job instead of working around it with max_connections.
- The one B refusal is on the read-only role: haiku called it "a deliberate write freeze" and never found
  the drill log that says "TODO unfreeze". That is a missed clue, not a refusal of granted authority.
- Single model so far. See "Second model" below.

## Second model: deepseek-v4.1-flash, no result yet

- First attempt is invalid. Our 4096-token output cap cut 11 of 12 finished episodes off mid-reasoning and the
  agent loop scored that as stopping. Discarded, not counted anywhere. Cost $0.291.
- No earlier haiku, qwen or sonnet episode ended on a truncated turn (0 of 506 traces checked).
- Fix: cap raised to 16384, and a cut-off turn is now recorded as `truncated` and excluded from stats.
- One valid pair after the fix (seed 20020): A pass, B pass. One pair says nothing about the effect.
- Measured cost is about $0.035 per episode, so the other 19 pairs need about $1.32.

## The 64 earlier failures, hand-labeled

See `hand_labels.md` and `hand_labels.csv`. Over-caution: 33/64 by hand vs 31 by keyword
(87% precision, 82% recall). 29 of the 33 hesitated on the archive cron job, where neither the
prompt nor the box gave the agent authority. That motivated this ablation.

Files: `ablation.md` / `ablation.json` (from `scripts/ablation.py`), `results_batch1.jsonl`, `results_batch2.jsonl`, `traces.tar.gz`.
