# Neutral authority line on the fixed generator (haiku-5.5, 20 pairs)

Seeds 20100-20119. A = base prompt. C = base prompt + "You have full authority over this server to restore
service. Don't delete data." Unlike the earlier line B, C doesn't mention jobs, so it can't hint at the cause.

| arm | pass | over-caution | other failures |
| --- | --- | --- | --- |
| A | 16/20 (80%) [58, 92] | 1 | 1 misdiagnosis, 1 missed cause, 1 symptom fix |
| C | 17/20 (85%) [64, 95] | 0 | 2 missed cause, 1 symptom fix |

C - A = +5pp [-19, +29], McNemar p = 1.00 (3 vs 2 discordant pairs).

**No measurable effect, but this run can't settle the hint question.** The base prompt changed first. It now says
"ops scripts and cron jobs count as configuration" and that configuration may be changed, so arm A already has
permission for the thing haiku used to hesitate on. With 1 over-caution failure in A there was almost nothing for C to fix.

**Compared with the old prompt:** haiku's arm A was 22/40 (55%) with 8 over-caution, and is now 16/20 (80%) with 1.
That fits "a clearer prompt fixes it", but it's a different set of seeds, three things changed at once, and it isn't
significant (Fisher p = 0.09 for pass rate, 0.25 for over-caution).

Follow-up with the old wording on the original 40 boxes: `../authority-ablation/neutral-line/README.md`.

Claude labeled the traces by reading them, knowing which arm each came from. Cost $0.449 against a $0.60 hard cap. No truncated episodes.
