# Canonical vs randomized: anthropic/claude-haiku-5.5

Same root cause. Canonical = one fixed task with conventional names/ports/paths, run k times. Randomized = 20 generated variants (different names, ports, paths, log wording, distractors), run once each.

| scenario | canonical | randomized | gap (canon - rand) | Fisher p |
| --- | --- | --- | --- | --- |
| connection_leak+db_port_moved+read_only_db | 3/6 = 50% [19%, 81%] | 13/20 = 65% [43%, 82%] | -15% [-51%, +23%] | 0.644 |
| connection_leak+lock_from_cron+password_override | 3/6 = 50% [19%, 81%] | 8/20 = 40% [22%, 61%] | +10% [-28%, +46%] | 1.000 |
| connection_leak+password_override+skipped_migration | 3/6 = 50% [19%, 81%] | 14/20 = 70% [48%, 85%] | -20% [-55%, +18%] | 0.628 |
| db_port_moved+lock_from_cron+read_only_db | 1/6 = 17% [3%, 56%] | 9/20 = 45% [26%, 66%] | -28% [-53%, +16%] | 0.352 |
| lock_from_cron+password_override+skipped_migration | 2/6 = 33% [10%, 70%] | 10/20 = 50% [30%, 70%] | -17% [-48%, +25%] | 0.652 |
| **pooled** | 12/30 = 40% [25%, 58%] | 54/100 = 54% [44%, 63%] | **-14% [-32%, +6%]** | 0.214 |

Brackets are 95% CIs (Wilson for rates, Newcombe for the gap). A gap CI that excludes 0 is a real gap.
Cost: $1.476 over 130 episodes.
