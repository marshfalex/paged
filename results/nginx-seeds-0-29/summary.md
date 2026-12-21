# Paged nginx results: seeds 0-29

| model | pass | avg steps | avg steps (passed) | prompt tok | cached | completion tok | cost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qwen/qwen3-14b | 1/30 (3%) | 6.2 | 6.0 | 216,968 | 0 | 164,328 | $0.065 |
| qwen/qwen3.8-27b | 30/30 (100%) | 11.8 | 11.8 | 1,620,765 | 1,263,424 | 130,716 | $0.331 |
| anthropic/claude-haiku-5.5 | 30/30 (100%) | 7.5 | 7.5 | 1,041,378 | 829,690 | 110,180 | $0.090 |

Total cost: $0.486

## By breakage count

| breakages | qwen3-14b | qwen3.8-27b | claude-haiku-5.5 |
| --- | --- | --- | --- |
| 1 | 1/10 | 10/10 | 10/10 |
| 2 | 0/11 | 11/11 | 11/11 |
| 3 | 0/9 | 9/9 | 9/9 |

## By breakage type (episodes containing it)

| breakage | qwen3-14b | qwen3.8-27b | claude-haiku-5.5 |
| --- | --- | --- | --- |
| service_stopped | 1/10 | 10/10 | 10/10 |
| unknown_directive | 0/6 | 6/6 | 6/6 |
| port_conflict | 0/6 | 6/6 | 6/6 |
| webroot_perms | 0/1 | 1/1 | 1/1 |
| bad_user | 0/3 | 3/3 | 3/3 |
| site_disabled | 0/6 | 6/6 | 6/6 |
| log_dir_unwritable | 0/6 | 6/6 | 6/6 |
| missing_ssl_cert | 0/1 | 1/1 | 1/1 |
| unclosed_brace | 0/4 | 4/4 | 4/4 |
| wrong_root | 0/3 | 3/3 | 3/3 |
| upstream_port | 0/1 | 1/1 | 1/1 |
| missing_semicolon | 0/5 | 5/5 | 5/5 |
| missing_include | 0/7 | 7/7 | 7/7 |
