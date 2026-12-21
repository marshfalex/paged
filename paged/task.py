"""Load task folders: task.yaml + setup.sh + check.sh."""
from dataclasses import dataclass
from pathlib import Path
import json
import yaml


@dataclass
class Task:
    id: str
    prompt: str
    category: str
    difficulty: str
    image: str
    max_steps: int
    setup: str
    check: str
    path: Path
    solution: str | None = None
    meta: dict | None = None


def load_task(path: Path) -> Task:
    meta = yaml.safe_load((path / "task.yaml").read_text())
    return Task(
        id=meta.get("id", path.name),
        prompt=meta["prompt"].strip(),
        category=meta.get("category", "misc"),
        difficulty=meta.get("difficulty", "easy"),
        image=meta.get("image", "paged-base:latest"),
        max_steps=int(meta.get("max_steps", 30)),
        setup=(path / "setup.sh").read_text(),
        check=(path / "check.sh").read_text(),
        path=path,
        meta=json.loads((path / "meta.json").read_text()) if (path / "meta.json").exists() else None,
        solution=(path / "solution.sh").read_text() if (path / "solution.sh").exists() else None,
    )


def load_tasks(root: Path, only: list[str] | None = None) -> list[Task]:
    tasks = [load_task(p) for p in sorted(root.iterdir()) if (p / "task.yaml").exists()]
    if only:
        tasks = [t for t in tasks if t.id in only]
    return tasks
