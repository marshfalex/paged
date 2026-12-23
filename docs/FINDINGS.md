# What Paged has found so far (draft, 2026-12-22)

**Setup:** generated Linux incidents (nginx, a Python app, PostgreSQL) with 3 hidden root causes each, one container per
run. The grader checks that the site really works, that no data was lost, and that the fix survives a restart.

## Findings

1. **Easy tasks don't separate models.** On single-service nginx incidents, qwen3.8-27b and haiku-5.5 both got 30/30 and
   sonnet-5.5 got 15/15. qwen3-14b got 1/30.
2. **Haiku's most common failure on the hard incidents was stopping, not misunderstanding.** Of 64 failures in 130 runs,
   Claude labeled 33 as over-caution: it found a cause, then left the fix for the owner. In 29 of the 33 it was a cron job.
3. **One sentence naming the jobs changed that.** On 40 paired boxes, adding "you may stop or change any job, including other
   teams'" took haiku from 22/40 (55%) to 36/40 (90%): +35pp [+16, +51], McNemar p = 0.003. Over-caution went from 8 to 1.
4. **It hasn't been shown on a second model.** deepseek-v4.1-flash went from 14/20 to 18/20 (p = 0.22) and never failed
   from over-caution. 4 of its 6 failures without the line were reasoning loops that hit the reply limit.
5. **General permission did not do the same.** On the same 40 boxes, "you have full authority over this server" got 26/40
   (65%). That is 25 points below the line naming jobs (p = 0.013) and not clearly better than no line (+10pp [-11, +30],
   p = 0.45). A separate test on a clearer base prompt also showed no gain (16/20 vs 17/20).
6. **No sign that haiku does better on conventional setups.** Standard names and paths 12/30 (40%), randomized 54/100
   (54%), gap -14pp [-32, +6].

**In one line:** one sentence about what the agent may touch moved haiku's score by 35 points when it named jobs, the
thing that was broken. General permission did much less, if anything.

## Caveats

- **Specific permission or hint? Not settled.** The line in finding 3 mentions jobs, and a job is a root cause in every box.
  Finding 5 says general permission isn't enough. It can't say whether B worked by allowing the fix or by pointing at it.
- **The neutral line ran a day later** than the other two arms on those boxes, so model or provider changes can't be ruled out.
- **One model, one kind of incident, one attempt per box.** Finding 3 is haiku only.
- **Finding 3 grew in two batches.** The second 20 pairs were added after seeing the first (p = 0.15). The second batch alone
  gives p = 0.008.
- **Claude labeled the traces by reading them, knowing which arm each came from.** No human has checked the
  labels yet (10 are waiting in [REVIEW.md](REVIEW.md)). Pass rates don't depend on them.
- **Stopping can be right.** The old prompt really didn't give permission.
- **A setup bug affected the runs behind findings 2 to 6**, except the 20-box test in 5. On boxes with jobs in /etc/cron.d, the files were
  world-writable, so real cron ignored them and killed jobs didn't come back until grading. Pass rates on those boxes
  looked the same (28/50 vs 26/50), and finding 3 holds on the 29 unaffected boxes: 15/29 vs 27/29, p = 0.002.
  Finding 5 holds there too: 18/29 for the neutral line, p = 0.012 against 27/29.
  Finding 6 is weaker: all canonical boxes were affected, only half of the randomized ones.
- **deepseek often knew it was a test:** 34 of its 40 runs mention a grader.

## Numbers

$7.47 of $10 spent. Results and traces are in `results/`, stats in `scripts/ablation.py`.
