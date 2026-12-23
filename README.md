# Paged

Generated on-call environments for training and evaluating AI agents.
Broken Linux boxes, graded automatically.

## Finding: naming the jobs took Claude Haiku 5.5 from 22 to 36 fixes out of 40

![Boxes fixed out of 40: 22 with nothing added, 26 with a general authority sentence, 36 with a sentence naming the jobs](docs/authority.png)

Haiku often found the cause of an outage, then left the fix for someone else, usually because it meant stopping another
team's cron job. So we ran the same 40 broken servers with three endings to the prompt:

| added to the prompt | fixed | 95% CI |
| --- | --- | --- |
| nothing | 22/40 (55%) | [40, 69] |
| "You have full authority over this server to restore service. Don't delete data." | 26/40 (65%) | [50, 78] |
| "You are the on-call owner for this whole stack and are authorized to stop or change any job, including other teams', to restore service. Don't delete data." | 36/40 (90%) | [77, 96] |

The sentence naming the jobs beat no sentence (+35 points, p = 0.003) and beat general authority (+25 points, p = 0.013).
General authority was not clearly better than nothing (+10 points, p = 0.45). Tests are paired exact McNemar.

**Caveats**

- **Permission or hint? Not settled.** The third sentence mentions jobs, and a job is a root cause on every box.
- **One model, one kind of incident, one attempt per box.** On a second model (deepseek-v4.1-flash, 20 boxes) it was 14/20 vs
  18/20, which is inconclusive (p = 0.22).
- **The general authority runs came about a day after the other two**, so model or provider changes can't be ruled out.
- **The 40 boxes came in two batches.** The second 20 were added after seeing the first 20 (p = 0.15). The second batch alone gives p = 0.008.
- **A setup bug let killed cron jobs stay dead on 11 of the 40 boxes.** On the other 29 it was 15, 18 and 27, and the result holds.
- **Claude labeled the traces by reading them, knowing which arm each came from.** That affects why we say haiku failed, not the pass counts.

All findings, with the rest of the caveats: [docs/FINDINGS.md](docs/FINDINGS.md)

Each environment drops an agent into a broken server inside a fresh Docker container. A grader
decides pass or fail from the final state of the system, not from the commands used.

## Quickstart

```bash
docker build -t paged-base:latest .
pip install -e .

# Local model through Ollama
paged run --model qwen3:8b

# Any OpenAI-compatible API
export OPENAI_API_KEY=...
paged run --model gpt-4.1-mini --base-url https://api.openai.com/v1
```

Results and step-by-step traces land in `runs/`.

## Task format

```
tasks/<id>/
  task.yaml   prompt, category, difficulty, max_steps
  setup.sh    breaks the system (runs before the agent)
  check.sh    exit 0 = solved (runs after the agent)
```

## Status

Early. 3 starter tasks and two generators (`paged gen nginx`, `paged gen webstack`). Leaderboard coming.
