"""Print the benchmark results with EvalGate's paired statistics and write results/summary.json."""
import json
from collections import defaultdict
from pathlib import Path

from evalgate import compare, group, load_jsonl

R = Path("results")
out: dict = {}

tasks = load_jsonl(R / "tasks.jsonl")
systems = group(tasks)
base = systems["no skill"]
out["tasks"] = {}
raw = [json.loads(line) for line in (R / "tasks.jsonl").read_text().splitlines()]
for name, s in systems.items():
    prompt = [r["prompt_chars"] for r in raw if r["system"] == name]
    cells = [ok for per_q in s.outcome.values() for ok in per_q.values()]
    entry = {"pass_rate": sum(cells) / len(cells), "runs": len(s.runs),
             "tasks": len(s.questions), "prompt_chars": sum(prompt) / len(prompt)}
    if name != "no skill":
        g = compare(base, s)
        entry |= {"diff": g.diff, "diff_ci": list(g.diff_ci), "sign_p": g.sign.p_value,
                  "tasks_better": g.sign.b_better, "tasks_worse": g.sign.a_better, "verdict": g.verdict,
                  "regressions": len(g.regressions)}
    out["tasks"][name] = entry
    print(f"{name:28} {entry['pass_rate']:.1%}" + (f"  diff {entry['diff']:+.1%} CI [{entry['diff_ci'][0]:+.1%}, "
          f"{entry['diff_ci'][1]:+.1%}] p={entry['sign_p']:.3f} better/worse {entry['tasks_better']}/"
          f"{entry['tasks_worse']}" if "diff" in entry else ""))

picks = [json.loads(line) for line in (R / "select" / "picks.jsonl").read_text().splitlines()]
trials = {json.loads(line)["id"]: json.loads(line) for line in (R / "select" / "trials.jsonl").read_text().splitlines()}
by = defaultdict(list)
for p in picks:
    by[p["category"]].append(p["correct"])
sim_bins = defaultdict(list)
for p in picks:
    s = p["nearest_similarity"]
    sim_bins["<0.3" if s < 0.3 else "0.3-0.5" if s < 0.5 else ">=0.5"].append(p["correct"])
pos = defaultdict(list)
for p in picks:
    pos[p["target_position"]].append(p["correct"])
out["select"] = {"trials": len(trials), "picks": len(picks), "accuracy": sum(p["correct"] for p in picks) / len(picks),
                 "unparsed": sum(p["chosen"] is None for p in picks),
                 "by_when": {k: {"n": len(v), "accuracy": sum(v) / len(v)} for k, v in by.items()},
                 "by_nearest_similarity": {k: {"n": len(v), "accuracy": sum(v) / len(v)} for k, v in sim_bins.items()},
                 "by_position": {k: sum(v) / len(v) for k, v in sorted(pos.items())}}
print(json.dumps(out["select"], indent=1))
(R / "summary.json").write_text(json.dumps(out, indent=1))
