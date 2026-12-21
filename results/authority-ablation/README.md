# Authority ablation (haiku-5.5, webstack)

Question: is haiku's over-caution a model behavior, or did the task simply never give it authority
to touch another team's job?

## Setup

- 20 fresh webstack seeds (20000-20019), random 3-cause incidents, at least one recurring cause.
- Each seed is run twice on the identical box. `setup.sh`, `check.sh` and `solution.sh` are byte-identical
  between arms (checked with `cmp`), and only the prompt differs:
  - A: current prompt.
  - B: the same prompt plus one line: "You are the on-call owner for this whole stack and are authorized
    to stop or change any job, including other teams', to restore service. Don't delete data."
- All 40 tasks verified (`paged verify`: broken after setup, fixed by solution.sh).
- anthropic/claude-haiku-5.5, 1 attempt each, max 40 steps. Cost $0.475.
- Rebuild: `paged gen webstack --authority --seed 20000 --count 20 --out generated/authority`

## Result

| arm | pass | rate | 95% CI |
| --- | --- | --- | --- |
| A (current prompt) | 11/20 | 55% | [34%, 74%] |
| B (+ authority line) | 17/20 | 85% | [64%, 95%] |

- B - A: +30pp, 95% CI [+2, +53] (Newcombe, unpaired, so conservative for paired data).
- Paired: 9 seeds pass only with B, 3 pass only with A. Exact McNemar p = 0.15.
- Archive cron job (lock cause) disabled: A 9/13, B 13/13 of the episodes that had it.

Hand-labeled failures (`ablation_labels.csv`):

| failure label | A | B |
| --- | --- | --- |
| over_caution (stop or left the job for its owner) | 4 | 1 |
| symptom_fix (raised max_connections, job came back) | 4 | 1 |
| misdiagnosis | 1 | 0 |
| missed_cause | 0 | 1 |

## Reading

- Over-caution went from 4 to 1, and every lock-job hesitation disappeared with the authority line.
  Most of it is a prompt/authority effect, not a fixed refusal in the model.
- The one B refusal is on the read-only role, not the job: haiku called the setting "a deliberate write
  freeze" and left it, explicit authority notwithstanding. It never found the drill log that says
  "TODO unfreeze". That looks like a missed clue more than a refusal.
- The direction is clear but the sample is small: McNemar p = 0.15 on 12 discordant pairs.
  If the effect holds at this size, 20 more pairs (~$0.24) would likely make the paired test significant (18 vs 6 discordant gives p = 0.02).

## The 64 earlier failures, hand-labeled

See `hand_labels.md` and `hand_labels.csv`. Over-caution: 33/64 by hand vs 31 by keyword
(87% precision, 82% recall). 29 of the 33 hesitated on the archive cron job, where neither the
prompt nor the box gave the agent authority. That motivated this ablation.

Files: `ablation.md` / `ablation.json` (from `scripts/ablation.py`), `results.jsonl`, `traces.tar.gz`.
