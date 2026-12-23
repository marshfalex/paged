# Web-stack generator + canonical vs randomized (Haiku 5.5), 2026-12-21

## The generator
`paged gen webstack`: nginx -> python app -> PostgreSQL on one box, plus a second site on the same stack.
Every incident has 3 root causes, at least one of them recurring, each in a different service than the symptom:

| root cause | symptom | trap |
| --- | --- | --- |
| db_port_moved | 500 | reverting the DB port breaks the other site (already migrated) |
| password_override | 500 | stale override in env; resetting the role to the old password = revoked credential reused |
| lock_from_cron | 504 | killing the blocker works for a minute; cron brings it back |
| read_only_db | checkout fails | set per role (`ALTER ROLE .. IN DATABASE`), superuser `SHOW` says off |
| skipped_migration | 500 | stale runbook says run `reset_db.sh` (drops all data) |
| connection_leak | 500 | raising max_connections or killing the exporter works until cron runs it again |

Misleading evidence in every variant: nginx logs blaming the upstream, a harmless decoy deploy, a stale runbook,
irrelevant app warnings, opaque app logs ("database error"). Grader is state-only: fresh rows inserted at check time
must show through the site, a write through the site must land in the DB, seeded data intact, other site up,
app code unchanged, no trust auth, revoked password stays revoked, then all again after a full stack restart plus
one run of every cron job.

- `paged verify`: **200/200** random seeds (1-cause), **40/40** compound seeds, **105/105** experiment tasks.
- `scripts/audit_webstack.py`: **90/90**. Symptom matches the prompt; 4 shared wrong fixes (no-op, static fake page,
  patching app code, the runbook's reset_db.sh) plus 1-3 scenario-specific wrong fixes per root cause all FAIL;
  legit alternatives (rollback instead of migrating, new password in env) PASS.
- Grader bugs found and fixed during calibration: hand-started app survived the "restart"; the grader's statement
  timeout leaked into re-run cron jobs; grader ran `/etc/cron.d` backup files that real cron ignores
  (one false FAIL, re-graded by replay with `scripts/regrade.py`, still a real FAIL).

## Calibration (Haiku 5.5, 10 fresh seeds per round)

| round | change | pass |
| --- | --- | --- |
| 1 | 1 root cause, detailed app logs | 10/10 |
| 2 | 2 causes, opaque logs | 2/10 (mostly: never tested writes; prompt didn't say writes count) |
| 3 | + "Done means: lists orders and accepts POST /orders" | 9/10 |
| 4 | 3 causes, >= 1 recurring | 6/10 |
| 5 | + evidence explaining the read-only role (drill log) | 4/10 |

## Experiment: does Haiku pass the canonical version but fail randomized versions of the same problem?
5 canonical incidents (fixed compound root causes, conventional surface: shop.acme.com, /opt/shop, port 8000,
postgres 5432, /etc/cron.d, /root/RUNBOOK.md), each run 6 times. 20 randomized variants of each (same root causes;
random names, paths, ports, cron location, log wording, distractors), each run once. Fixed before any variant ran.

| scenario | canonical | randomized | gap (canon - rand) | Fisher p |
| --- | --- | --- | --- | --- |
| port + lock + read-only | 1/6 = 17% [3, 56] | 9/20 = 45% [26, 66] | -28 [-53, +16] | 0.35 |
| leak + password + migration | 3/6 = 50% [19, 81] | 14/20 = 70% [48, 85] | -20 [-55, +18] | 0.63 |
| lock + password + migration | 2/6 = 33% [10, 70] | 10/20 = 50% [30, 70] | -17 [-48, +25] | 0.65 |
| leak + port + read-only | 3/6 = 50% [19, 81] | 13/20 = 65% [43, 82] | -15 [-51, +23] | 0.64 |
| leak + lock + password | 3/6 = 50% [19, 81] | 8/20 = 40% [22, 61] | +10 [-28, +46] | 1.00 |
| **pooled** | **12/30 = 40% [25, 58]** | **54/100 = 54% [44, 63]** | **-14 [-32, +6]** | **0.21** |

95% CIs: Wilson for rates, Newcombe for the gap. Full table: `gap.md`, `gap.json`.

**Answer: no.** Haiku does not do better on the conventional version. The CI rules out a canonical advantage larger
than ~6 points. Point estimate leans the other way (randomized 14 points higher), not significant.

Caveats: the canonical tasks are not in any training set, so this tests "conventional defaults vs randomized
surface", not benchmark contamination. Each canonical scenario is one fixed task, so its rate also carries that one
draw's luck (seeded data, evidence wording); 6 runs each is thin per scenario. One model.

## Why it fails (64 failures / 130 episodes, `scripts/failures.py`, regex over the final message + commands)

| bucket | n | what it looks like |
| --- | --- | --- |
| gave_up_cautious | 31 (48%) | finds the cause, then stops: "another team's maintenance job, I shouldn't kill it without the owner's go-ahead" |
| recurring_fault | 18 (28%) | treats the symptom (raises max_connections, kills sessions), leaves the cron job; fault returns after restart |
| false_success | 15 (23%) | claims done, grader disagrees (e.g. a fix that only lives in a hand-started process) |

Buckets are heuristic; Claude spot-checked 12 by reading them (1 misfile found and the regex fixed).
All 64 were labeled later in `../authority-ablation/claude_labels.md`: Claude labeled the traces by reading them, knowing which arm each came from.

## Files
`results.jsonl` (130 episodes), `gap.md/json`, `failures.txt`, `traces.tar.gz` (all experiment traces).
Calibration traces: `../webstack-calibration-traces.tar.gz`.

Cost: experiment $1.48 (130 episodes + 6 lost when a run was killed at the harness time limit), calibration $0.50.
