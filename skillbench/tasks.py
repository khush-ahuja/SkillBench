"""Does a skill make the model better at the task? Coding tasks with tests, run with and without the skill.

Each task is a prompt plus test code. The model's answer is cut down to its code and run against the tests in a
separate process with a time limit. Every condition answers every task several times, so the comparison is
paired by task and the noise from sampling can be measured.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .client import Chat, parallel

BASE_SYSTEM = "You are a careful Python programmer. Reply with one Python code block containing the solution."
CODE = re.compile(r"```(?:python|py)?\s*\n(.*?)```", re.S)


@dataclass
class Task:
    id: str
    prompt: str
    tests: str            # Python that raises if the solution is wrong
    setup: str = ""       # imports the tests need


def load_tasks(path: str | Path) -> list[Task]:
    return [Task(**json.loads(line)) for line in Path(path).read_text().splitlines() if line.strip()]


def extract_code(answer: str) -> str:
    blocks = CODE.findall(answer)
    if blocks:
        return max(blocks, key=len)
    return answer if "def " in answer else ""


def run_tests(code: str, task: Task, timeout: float = 10.0) -> tuple[bool, str]:
    """True if the code passes the task's tests. Runs in a fresh interpreter in an empty folder."""
    if not code.strip():
        return False, "no code in the answer"
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "run.py"
        f.write_text(f"{task.setup}\n{code}\n\n{task.tests}\n")
        try:
            r = subprocess.run([sys.executable, "-I", str(f)], cwd=d, capture_output=True, text=True,
                               timeout=timeout, env={"PATH": os.environ.get("PATH", "")})
        except subprocess.TimeoutExpired:
            return False, "timed out"
    return r.returncode == 0, r.stderr.strip().splitlines()[-1][:200] if r.returncode else ""


def system_prompt(skill_body: str | None) -> str:
    if not skill_body:
        return BASE_SYSTEM
    return f"{BASE_SYSTEM}\n\nFollow this skill while you work:\n\n{skill_body}"


def evaluate(tasks: list[Task], chat: Chat, name: str, skill_body: str | None, runs: int = 3,
             max_tokens: int = 768, workers: int = 16) -> list[dict]:
    system = system_prompt(skill_body)
    jobs = [(t, run) for run in range(runs) for t in tasks]

    def one(job) -> dict:
        t, run = job
        answer = chat(system, t.prompt, max_tokens=max_tokens, seed=run)
        ok, why = run_tests(extract_code(answer), t)
        return {"system": name, "run": run, "question_id": t.id, "correct": ok, "error": why,
                "answer_chars": len(answer), "prompt_chars": len(system) + len(t.prompt)}
    return parallel(one, jobs, workers)
