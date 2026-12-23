# Paged

## What this is
Generated on-call environments for training and evaluating AI agents. Each environment is a
broken Linux box in a fresh Docker container. The agent gets paged with a task, works in a
shell, and an automatic grader checks the final state of the system.

Pitch: "Infinite broken Linux boxes for AI agents. Spins up in seconds, grades itself,
cheap enough to train on."

## Why this direction (from research, Dec 2026)
- RL environments are one of the hottest areas in AI. Labs pay $200-$2,000 per task and
  hire environment engineers at $300K+. They want: sandboxing, state-based graders,
  reward-hacking resistance, parallel rollouts, published runnable environments.
- Competitors: Terminal-Bench (Stanford/Laude, v4.0, 66 hand-built Docker tasks, the
  standard eval, includes some ops), SREGym (90 cloud-native problems), Incident-Arena
  (20 Kubernetes tasks, safety gate, ~65% best), SRE-Marathon, DevOps-Gym. "OpsBench" name
  is taken by a NeurIPS 2026 IT-helpdesk paper.
- Paged must NOT be a smaller Terminal-Bench clone. The gap it owns:
  1. Task GENERATORS, not just tasks. One generator = thousands of randomized variants
     (different breakage, configs, distractors, misleading logs). This is the core idea.
  2. Ops depth: real on-call scenarios, cascading failures, fix-without-downtime.
  3. Safety gate: fixes must survive a restart and nothing outside scope may be damaged.
  4. Reward-hacking resistance: test graders against agents trying to fake success.
  5. Lightweight: one container per episode, no Kubernetes, seconds to start, runs on a laptop.
  6. Ecosystem-compatible: export to Terminal-Bench task format and Prime Intellect
     verifiers / Environments Hub. Don't invent a format nobody uses.

## Owner
Marshall Alexander, CprE junior at Iowa State (grad Dec 2027). Goal: strong contender for
AI engineering jobs (especially RL environment / eval roles), building in public on Twitter.
This is his main project. Hardware: desktop RTX 2080 Ti (11GB, no bf16), laptop RTX 4070.
Previous related repo: marshfalex/reviewbench (+ private reviewbench-heldout).

## Current code
- paged/task.py: loads tasks/<id>/ (task.yaml, setup.sh, check.sh)
- paged/sandbox.py: fresh container per run, no network, CPU/mem limits
- paged/agent.py: reference agent, one bash tool, any OpenAI-compatible endpoint
- paged/cli.py: `paged run --model qwen3:8b [--base-url ...]`, writes results + JSONL traces to runs/
- paged/generators/nginx.py: seeded nginx generator, 13 breakage types, 1-3 per variant
- paged/generators/webstack.py: nginx -> python app -> postgres incidents. 6 root causes in a different
  service than the symptom, misleading evidence, grader enforces data/other-site/security/restart+cron.
  `paged gen webstack [--scenario S] [--canonical]`; image paged-web (Dockerfile.web)
- scripts/audit_webstack.py: symptom matches prompt, tempting wrong fixes fail, valid alternatives pass
- scripts/audit_nginx.py: each breakage alone must break the box; prompt symptom must match reality
- tasks/: 3 hand-written starters (nginx-down, disk-full, cron-backup), each with solution.sh
- `paged gen nginx --seed 0 --count 200` writes to generated/ (gitignored, rebuild from seed)
- `paged verify [--tasks DIR] --jobs 8`: setup -> check fails -> leak scan -> solution -> check passes
- Status: 3/3 starters + 200/200 nginx seeds verified. First model run done (results/README.md):
  seeds 0-29, qwen3-14b 1/30, qwen3.8-27b 30/30, haiku-5.5 30/30, sonnet-5.5 15/15 on 0-14.
  nginx is saturated for 27B+; next generators must be harder.
- webstack (2026-12-21): 3 root causes per incident, calibrated to Haiku ~40-60%. Canonical vs randomized on Haiku:
  40% vs 54%, gap -14pp [-32, +6], no canonical advantage (results/canonical-vs-randomized/README.md).
  Top failure: over-caution (stops when the fix touches another team's job): 33/64 (keyword script 31).
  Claude labeled the traces by reading them, knowing which arm each came from. docs/REVIEW.md has 10 for Marshall to label.
- Authority ablation (results/authority-ablation/README.md): 40 paired boxes, prompt +1 line granting authority over
  other teams' jobs. Haiku 55% -> 90% (+35pp [+16, +51], McNemar p=0.003), over-caution 8 -> 1 of 40. But a neutral line ("full authority
  over this server") on the same boxes got 26/40: p=0.013 below the jobs line, p=0.45 vs none, run a day later. So not general
  permission; specific permission vs hint is open (results/authority-ablation/neutral-line). Second model
  deepseek-v4.1-flash, 20 pairs, inconclusive: 14/20 -> 18/20 (+20pp [-5, +43], p=0.22; +6pp without truncated pairs),
  0 over-caution in either arm, 4 deliberation loops in A. ~$0.055/episode. `paged gen webstack --arms A B C` writes one
  task per arm; `scripts/ablation.py --arms X Y` does the paired stats.
- Generator fixes (2026-12-22): prompt says only app.py is off-limits (ops scripts and cron are config), bad jobs are
  started by cron, umask 022 (real cron ignored the world-writable cron.d files). 200/200 re-verified, audit 90/90.
  Results before this used the old prompt and boxes, so don't pool them with new ones.
- Neutral authority (results/neutral-authority): haiku, 20 pairs, 16/20 vs 17/20, p=1.00. Base prompt already grants cron.
- --max-cost is a hard cap (paged/budget.py). All findings: docs/FINDINGS.md. Tests: `pytest tests`
- scripts/report.py builds results/<name>/ (tables + chart.png); scripts/replay.py replays a trace for video

Run: `docker build -t paged-base:latest . && pip install -e . && paged run --model qwen3:8b`

## Budget rules
- Total OpenRouter budget is $10 ($5 added 2026-12-21, $5 more 2026-12-22), meant to last weeks. Be cheap but effective.
- Cumulative spend is tracked in results/spend.json (`paged run` appends to it). Report spend and
  balance left at the end of every run.
- Always pass --max-cost (`paged run` refuses OpenRouter runs without it). Never start a run without
  a cost estimate first (`paged run` prints one from past per-episode cost in spend.json).
- Dev and debugging: only qwen/qwen3-14b or anthropic/claude-haiku-5.5, max 5 seeds.
- Sonnet/Opus only for final results meant to be posted, and only after cheap models confirm the
  setup works.
- Anything that doesn't need a model (generators, verify, docker, reports) costs $0, so prefer that work.

## Posting bar
Only post results people haven't seen. A result clears the bar if it shows at least one of:
- frontier models clearly separated (non-overlapping CIs, or a large gap on the same seeds)
- a failure pattern shown across 100+ traces
- a canonical-vs-randomized gap (same root cause, randomized surface) with confidence intervals
- a new model scored within 48h of its release
At the end of every session, say plainly whether anything cleared the bar. Saturated results
(everyone at 100%) and single anecdotes do not clear it.

## Roadmap
| Week | Build | Post |
| --- | --- | --- |
| 0 | Run 3 starter tasks end to end; study Terminal-Bench task format | "Building Paged" + demo clip |
| 1-2 | First generator (nginx: many breakage types), safety gate, pass^k | Clip of an agent fixing a generated variant |
| 3-4 | 3-5 generators, Terminal-Bench export, run 5 models | Results chart thread |
| 5-6 | Reward-hacking tests, trace viewer, failure categories | "What 500 agent failures taught me" |
| 7-8 | Public leaderboard on generated variants, docs, Environments Hub release | Launch thread + blog on marshfalex.com |
| Side | Contribute 1-2 tasks to Terminal-Bench | "Contributor to Terminal-Bench" |

## Rules for environments
- Realistic on-call work, never trivia.
- Graders check outcome/state (service answers on :80), never specific commands.
- Every generator variant must be solvable; verify with a scripted reference solution.
- Hidden test variants kept out of the public repo (private repo, like reviewbench-heldout).
- Seeded randomness so any variant is reproducible.

## Target resume bullet
Built Paged, an open generator of sandboxed on-call environments for AI agents; evaluated
8 models across 1,000+ trajectories with reward-hacking-resistant graders, published a public
leaderboard, and contributed tasks to Terminal-Bench.

## Working style
- Marshall prefers direct, concise communication. No em dashes. No AI-sounding language.
- Ship rough, improve weekly in public. Numbers lead everything.
