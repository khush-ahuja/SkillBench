"""skillbench check | select | tasks"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import check as C
from .skill import find_skills


def cmd_check(a) -> int:
    root = Path(a.path).resolve()
    skills = find_skills(root)
    if not skills:
        print(f"no SKILL.md under {root}", file=sys.stderr)
        return 2
    findings = C.relative(C.check_collection(skills, a.similarity), root)
    summary = C.summarize(C.distinct(skills), findings)
    if a.json:
        print(json.dumps({"summary": summary, "findings": [f.__dict__ for f in findings]}, indent=1))
    else:
        for f in sorted(findings, key=lambda f: (f.path, f.rule)):
            print(f"{f.path}: {f.rule} {f.severity}: {C.RULES[f.rule][1]} ({f.message})")
        print(f"\n{summary['skills']} skills, {summary['with_errors']} with errors, "
              f"{summary['with_any_finding']} with any finding")
    errors = summary["with_errors"] > 0
    return 1 if errors or (a.strict and summary["with_any_finding"]) else 0


def _chat(a):
    from .client import OpenAIChat
    return OpenAIChat(a.base_url, a.model, temperature=a.temperature)


def cmd_select(a) -> int:
    from . import select as S
    root = Path(a.path).resolve()
    skills = C.distinct(find_skills(root))
    by_key = {S._key(s, root): s for s in skills}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    trials_file = out / "trials.jsonl"
    chat = _chat(a)
    if trials_file.exists():
        trials = S.load_trials(trials_file)
    else:
        trials = S.build_trials(skills, root, a.n, a.k, a.seed)
        S.write_requests(trials, by_key, chat, a.workers)
        S.save_trials(trials, trials_file)
    records = S.pick(trials, by_key, chat, a.runs, a.workers)
    (out / "picks.jsonl").write_text("".join(json.dumps(r) + "\n" for r in records))
    acc = sum(r["correct"] for r in records) / len(records)
    print(f"{len(trials)} trials x {a.runs} runs: right skill chosen {acc:.1%}")
    return 0


def cmd_tasks(a) -> int:
    from . import tasks as T
    from .skill import load_skill
    tasks = T.load_tasks(a.tasks)[: a.limit or None]
    chat = _chat(a)
    records = T.evaluate(tasks, chat, "no skill", None, a.runs, workers=a.workers)
    for path in a.skills:
        s = load_skill(path)
        records += T.evaluate(tasks, chat, s.name or Path(path).name, s.body, a.runs, workers=a.workers)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("".join(json.dumps(r) + "\n" for r in records))
    for name in dict.fromkeys(r["system"] for r in records):
        rs = [r for r in records if r["system"] == name]
        print(f"{name:40} {sum(r['correct'] for r in rs) / len(rs):.1%}")
    print(f"compare with: evalgate compare {a.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="skillbench", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="find problems in a skill or a folder of skills")
    c.add_argument("path")
    c.add_argument("--similarity", type=float, default=0.8, help="flag descriptions at least this similar")
    c.add_argument("--json", action="store_true")
    c.add_argument("--strict", action="store_true", help="exit 1 on warnings too")
    c.set_defaults(fn=cmd_check)
    for name, fn, helptext in [("select", cmd_select, "does the model pick the right skill from look-alikes?"),
                               ("tasks", cmd_tasks, "do skills make the model pass more coding tasks?")]:
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
        s.add_argument("--model", required=True)
        s.add_argument("--temperature", type=float, default=0.7)
        s.add_argument("--runs", type=int, default=3)
        s.add_argument("--workers", type=int, default=16)
        s.add_argument("--out", required=True)
        s.set_defaults(fn=fn)
        if name == "select":
            s.add_argument("path", help="folder of skills to draw targets and look-alikes from")
            s.add_argument("-n", type=int, default=300, help="target skills")
            s.add_argument("-k", type=int, default=10, help="skills shown per choice")
            s.add_argument("--seed", type=int, default=0)
        else:
            s.add_argument("tasks", help="JSONL of {id, prompt, tests, setup}")
            s.add_argument("skills", nargs="*", help="SKILL.md files or skill folders to compare against none")
            s.add_argument("--limit", type=int, default=0)
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
