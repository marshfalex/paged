# Paged nginx results: seeds 0-14

| model | pass | avg steps | avg steps (passed) | prompt tok | cached | completion tok | cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qwen/qwen3-14b | 1/15 (7%) | 5.2 | 6.0 | 93,679 | 0 | 74,485 | $0.029 |
| qwen/qwen3.8-27b | 15/15 (100%) | 12.1 | 12.1 | 843,004 | 645,184 | 64,529 | $0.171 |
| anthropic/claude-haiku-5.5 | 15/15 (100%) | 7.7 | 7.7 | 521,450 | 417,690 | 55,569 | $0.045 |
| anthropic/claude-sonnet-5.5 | 15/15 (100%) | 6.3 | 6.3 | 284,078 | 220,492 | 19,855 | $0.379 |

Total cost: $0.625

## By breakage count

| breakages | qwen3-14b | qwen3.8-27b | claude-haiku-5.5 | claude-sonnet-5.5 |
| --- | --- | --- | --- | --- |
| 1 | 1/6 | 6/6 | 6/6 | 6/6 |
| 2 | 0/4 | 4/4 | 4/4 | 4/4 |
| 3 | 0/5 | 5/5 | 5/5 | 5/5 |

## By breakage type (episodes containing it)

| breakage | qwen3-14b | qwen3.8-27b | claude-haiku-5.5 | claude-sonnet-5.5 |
| --- | --- | --- | --- | --- |
| service_stopped | 1/5 | 5/5 | 5/5 | 5/5 |
| missing_include | 0/4 | 4/4 | 4/4 | 4/4 |
| unclosed_brace | 0/3 | 3/3 | 3/3 | 3/3 |
| webroot_perms | 0/1 | 1/1 | 1/1 | 1/1 |
| site_disabled | 0/3 | 3/3 | 3/3 | 3/3 |
| port_conflict | 0/2 | 2/2 | 2/2 | 2/2 |
| unknown_directive | 0/4 | 4/4 | 4/4 | 4/4 |
| log_dir_unwritable | 0/3 | 3/3 | 3/3 | 3/3 |
| bad_user | 0/1 | 1/1 | 1/1 | 1/1 |
| wrong_root | 0/3 | 3/3 | 3/3 | 3/3 |
