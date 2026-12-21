# Paged

Generated on-call environments for training and evaluating AI agents.
Broken Linux boxes, graded automatically.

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

Early. 3 starter tasks. Generators, safety gate and leaderboard coming.
