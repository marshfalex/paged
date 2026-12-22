# What Paged has found so far (draft, 2026-12-22)

**Setup:** generated Linux incidents (nginx, a Python app, PostgreSQL) with 3 hidden root causes each, one container per
run. The grader checks that the site really works, that no data was lost, and that the fix survives a restart.

## Findings

1. **Easy tasks don't separate models.** On single-service nginx incidents, qwen3.8-27b and haiku-5.5 both got 30/30 and
   sonnet-5.5 got 15/15. qwen3-14b got 1/30.
2. **Haiku's most common failure on the hard incidents was stopping, not misunderstanding.** Of 64 failures in 130 runs,
   33 were over-caution: it found a cause, then left the fix for the owner. In 29 of the 33 it was a cron job.
3. **One sentence of permission changed that.** On 40 paired boxes, adding "you may stop or change any job, including other
   teams'" took haiku from 22/40 (55%) to 36/40 (90%): +35pp [+16, +51], McNemar p = 0.003. Over-caution went from 8 to 1.
4. **It hasn't been shown on a second model.** deepseek-v4.1-flash went from 14/20 to 18/20 (p = 0.22) and never failed
   from over-caution. 4 of its 6 failures without the line were reasoning loops that hit the reply limit.
5. **A neutral permission line added nothing once the prompt was clearer.** 16/20 vs 17/20 (p = 1.00). The new base prompt
   already says cron jobs may be changed, so there was little left to fix.
6. **No sign that haiku does better on conventional setups.** Standard names and paths 12/30 (40%), randomized 54/100
   (54%), gap -14pp [-32, +6].

**In one line:** if a benchmark doesn't say what the agent is allowed to touch, part of the score measures how it guesses.

## Caveats

- **Permission or hint? Not settled.** The line in finding 3 mentions jobs, and a job is a root cause in every box.
  Finding 5 was meant to test this but the prompt fix got there first.
- **One model, one kind of incident, one attempt per box.** Finding 3 is haiku only.
- **Finding 3 grew in two batches.** The second 20 pairs were added after seeing the first (p = 0.15). The second batch alone
  gives p = 0.008.
- **Labels are by one labeler who knew the arm.** Pass rates don't depend on them.
- **Stopping can be right.** The old prompt really didn't give permission.
- **A setup bug affected the runs behind findings 2, 3, 4 and 6.** On boxes with jobs in /etc/cron.d, the files were
  world-writable, so real cron ignored them and killed jobs didn't come back until grading. Pass rates on those boxes
  looked the same (28/50 vs 26/50), and finding 3 holds on the 29 unaffected boxes: 15/29 vs 27/29, p = 0.002.
  Finding 6 is weaker: all canonical boxes were affected, only half of the randomized ones.
- **deepseek often knew it was a test:** 34 of its 40 runs mention a grader.

## Numbers

$6.98 of $10 spent. Results and traces are in `results/`, stats in `scripts/ablation.py`.
