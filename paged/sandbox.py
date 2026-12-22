"""One fresh Docker container per task run."""
import subprocess
import uuid
from dataclasses import dataclass


@dataclass
class ExecResult:
    exit_code: int
    output: str
    timed_out: bool = False


class Sandbox:
    def __init__(self, image: str, cpus: str = "1", memory: str = "1g", network: str = "none"):
        self.name = f"paged-{uuid.uuid4().hex[:10]}"
        self.image = image
        self.cpus, self.memory, self.network = cpus, memory, network

    def __enter__(self):
        subprocess.run(
            ["docker", "run", "-d", "--init", "--name", self.name, "--hostname", "prod-web-01",
             f"--cpus={self.cpus}", f"--memory={self.memory}", f"--network={self.network}",
             self.image, "sleep", "infinity"],
            check=True, capture_output=True,
        )
        return self

    def exec(self, script: str, timeout: int = 60, max_chars: int = 8000) -> ExecResult:
        # `docker exec` can inherit umask 0 from the daemon. Then every file is world-writable, and cron ignores those.
        try:
            p = subprocess.run(
                ["docker", "exec", "-i", self.name, "bash", "-c", "umask 022; exec bash -s"],
                input=script, capture_output=True, text=True, timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            return ExecResult(124, f"[command timed out after {timeout}s]", True)
        out = (p.stdout + p.stderr)
        if len(out) > max_chars:
            out = out[: max_chars // 2] + "\n...[truncated]...\n" + out[-max_chars // 2:]
        return ExecResult(p.returncode, out)

    def __exit__(self, *exc):
        subprocess.run(["docker", "rm", "-f", self.name], capture_output=True)
