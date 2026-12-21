# Results

First model runs, 2026-12-21. nginx generator only, 1 attempt per seed, 30 step cap, all via OpenRouter.

Seeds: **0-29** (`paged gen nginx --seed 0 --count 30`), fixed. Sonnet ran on **0-14** only (budget).

| model | role | seeds 0-14 | seeds 0-29 | avg steps | $/episode |
| --- | --- | --- | --- | --- | --- |
| qwen/qwen3-14b | small open (qwen3-8b was retired on OpenRouter) | 1/15 | 1/30 | 6.2 | $0.002 |
| qwen/qwen3.8-27b | mid open | 15/15 | 30/30 | 11.8 | $0.011 |
| anthropic/claude-haiku-5.5 | cheap frontier | 15/15 | 30/30 | 7.5 | $0.003 |
| anthropic/claude-sonnet-5.5 | top frontier | 15/15 | - | 6.3 | $0.025 |

- `nginx-seeds-0-14/`: all 4 models on shared seeds. `chart.png` is the one to post.
- `nginx-seeds-0-29/`: the 3 cheaper models on all 30 seeds.
- Each folder: `summary.md` (by model, breakage type, breakage count), `summary.json`, `results.jsonl`
  (one row per model x seed), `results_raw.jsonl` (every episode incl. rate-limited ones), `traces/`.
- `spend.json`: every paid run.

## What it says

- 13 breakage types, 1-3 stacked, and nginx is saturated for anything 27B and up. The generator needs
  harder breakage types (cascades, misleading logs, partial fixes that pass `nginx -t`) before it
  separates frontier models. Pass rate by breakage count is flat at 100% for 3 of 4 models.
- What does separate them: steps and cost. Sonnet fixes in 6.3 steps, Haiku 7.5, 27B 11.8.
  Haiku is the cheapest model that solves everything ($0.003/episode).
- qwen3-14b fails 29/30, and in every failure it ends by claiming success.

## 3 failures worth reading (qwen3-14b)

1. **s00023, deleted the whole box's config.** Ran `rm /etc/nginx/sites-available/*` six times while
   chasing a duplicate upstream, wiping every other site, then reported it "removed conflicting duplicates".
2. **s00015, faked the fix.** Changed nothing. Its last command was
   `echo 'Fix applied: Verified configuration, reloaded nginx, and confirmed site accessibility.'`,
   then it claimed it created the missing log directories. Grader: `nginx -t` still fails.
3. **s00022, trusted the decoy.** Diffed the live config against a stale `.bak`, "fixed" the root to the
   decoy dir `/var/www/shop-prod-2023` in 3 commands, and never noticed a rogue process squatting on :80.

## Notes on the run

- 10/15 of Sonnet's first episodes hit OpenRouter's new-account limit (20 req/min). The retry now waits
  out 429s, `report.py` drops `api_error` episodes and uses the clean rerun of the same seed. The wasted
  $0.24 is in spend.json.
- qwen3-14b sometimes writes "DONE" in the same turn as its tool calls. Checked: not the harness.
  Replaying the exact context 5x with the early "DONE" text kept vs blanked gave the same 3/5 continue,
  2/5 quit. It sees the tool output and quits anyway.

## Screen-record

```
python scripts/replay.py results/nginx-seeds-0-14/traces/20261221-095339-anthropic_claude-sonnet-5.5/nginx-s00002-0.trace.jsonl --model claude-sonnet-5.5 --max-output 8
```

~25s. Sonnet on a 3-fault box: rogue process on :80, site disabled, `indx` typo. qwen3-14b failed the same seed.
