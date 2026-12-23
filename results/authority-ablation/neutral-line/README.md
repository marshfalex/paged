# Permission or hint? The neutral line on the original 40 boxes (haiku-5.5)

Line B named the thing that was broken: "authorized to stop or change any job, including other teams'". Line C grants
authority without naming anything: "You have full authority over this server to restore service. Don't delete data."

| arm | all 40 boxes | 29 boxes without the cron bug | over-caution |
| --- | --- | --- | --- |
| A: no line | 22 (55%) [40, 69] | 15 (52%) [34, 69] | 8 |
| **C: neutral line** | **26 (65%) [50, 78]** | **18 (62%) [44, 77]** | **4** |
| B: line naming jobs | 36 (90%) [77, 96] | 27 (93%) [78, 98] | 1 |

| paired | all 40 | p | 29 unaffected | p |
| --- | --- | --- | --- | --- |
| C - A | +10pp [-11, +30], 10 vs 6 | 0.45 | +10pp [-14, +33], 6 vs 3 | 0.51 |
| C - B | -25pp [-42, -7], 2 vs 12 | 0.013 | -31pp [-50, -10], 1 vs 10 | 0.012 |

CIs are Newcombe (arms treated as independent), p is exact McNemar on the discordant pairs shown. On the 11 affected boxes alone
(A 7, C 8, B 9) neither comparison shows anything.

**Reading it:**
- The neutral line did clearly worse than the line naming jobs, and can't be told apart from no line at all.
- So most of B's gain isn't explained by general permission. What mattered was naming jobs, or naming other teams.
- This can't say which: B is both a more specific permission and a pointer to the cause.
- 9 of C's 14 failures left the leaking export job in place (6 symptom fixes, 2 missed, 1 left for its owner). In B that was 2 of 4.
  That fits B working partly as a pointer.
- Over-caution was 8 in A and 4 in C, too few to conclude anything.

**Caveats:**
- **C ran about a day after A and B** (Dec 22 vs Dec 21), not interleaved. A change in the model or provider can't be ruled out.
- One episode (20019 C) returned an empty reply at the 4096-token cap and counts as a failure. Without that pair,
  C vs B is p = 0.022 and C vs A is unchanged.
- C was designed after seeing A and B. Claude labeled the traces by reading them, knowing which arm each came from. One model, one attempt per box.

**How the boxes were matched:** generator, grader, sandbox and agent settings from commit 4c1d305. All 400 original A/B files
regenerate byte for byte and the prompts match the original traces. Each C task is a copy of the A folder with the line
appended. Same Docker images, same 6 parallel jobs. 40/40 verified before the run. The only harness additions were the
hard budget cap and a `truncated` label (graded as before).

Cost $0.489 against a $0.60 hard cap.
