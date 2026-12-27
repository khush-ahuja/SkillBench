"""Does the agent pick the right skill? A test of names and descriptions, which is all an agent reads at that point.

For each target skill, a model writes a request that needs it, working from the skill's body alone. Then a
model sees the target and its closest look-alikes (by description), names and descriptions only, in a shuffled
order, and says which to load. Repeated runs reshuffle, so position effects average out.
"""
from __future__ import annotations

import json
import random
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from .check import WHEN, distinct
from .client import Chat, parallel
from .skill import Skill

WRITE_SYSTEM = ("You write realistic requests that people type to an AI assistant. Reply with the request only: "
                "one or two sentences, no quotes, no preamble.")
WRITE_USER = ("Below are the instructions an assistant follows for one kind of task. Write a request a real user "
              "might send that needs exactly these instructions. Describe the user's situation in their own words. "
              "Do not name the instructions, the skill or any product named in its title.\n\n{body}")
PICK_SYSTEM = ("You decide which skill an AI assistant should load before answering. Read the request and the "
               "skills, then reply with the number of the one skill to load, and nothing else.")
PICK_USER = "Request: {request}\n\nSkills:\n{options}\n\nNumber of the skill to load:"


@dataclass
class Trial:
    id: str                      # target skill, relative path
    target: str                  # target's name
    candidates: list[str]        # paths of the target and its look-alikes
    nearest_similarity: float    # TF-IDF cosine between the target's description and its closest look-alike
    says_when: bool              # description passes the "when to use" check
    description_chars: int
    request: str = ""


def _key(s: Skill, root: Path) -> str:
    return str(s.path.parent.relative_to(root))


def build_trials(skills: list[Skill], root: Path, n: int, k: int = 10, seed: int = 0) -> list[Trial]:
    """`n` target skills, each with its `k - 1` most similar skills as distractors."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.neighbors import NearestNeighbors

    pool = [s for s in distinct(skills) if not s.error and s.description and len(s.body) > 200 and s.name]
    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), sublinear_tf=True)
    X = vec.fit_transform([s.description for s in pool])
    dist, nbr = NearestNeighbors(n_neighbors=k + 5, metric="cosine").fit(X).kneighbors(X)
    rng = random.Random(seed)
    trials = []
    for i in rng.sample(range(len(pool)), min(n, len(pool))):
        s = pool[i]
        # skip neighbours that are the same skill under another folder (same name or same description)
        others = [j for j in nbr[i] if j != i and pool[j].name != s.name and pool[j].description != s.description]
        others = others[:k - 1]
        sims = [1 - d for j, d in zip(nbr[i], dist[i], strict=True) if j in others]
        trials.append(Trial(_key(s, root), s.name, [_key(pool[j], root) for j in [i, *others]],
                            round(max(sims), 3) if sims else 0.0, bool(WHEN.search(s.description)),
                            len(s.description)))
    return trials


def write_requests(trials: list[Trial], by_key: dict[str, Skill], chat: Chat, workers: int = 16,
                   max_body_chars: int = 6000) -> None:
    def one(t: Trial) -> str:
        body = by_key[t.id].body[:max_body_chars]
        out = chat(WRITE_SYSTEM, WRITE_USER.format(body=body), max_tokens=120, seed=0)
        return " ".join(out.strip().strip('"').split())
    for t, r in zip(trials, parallel(one, trials, workers), strict=True):
        t.request = r


def parse_choice(text: str, k: int) -> int | None:
    m = re.search(r"\d+", text)
    if not m:
        return None
    n = int(m.group())
    return n if 1 <= n <= k else None


def pick(trials: list[Trial], by_key: dict[str, Skill], chat: Chat, runs: int = 3, workers: int = 16,
         system: str = "as written") -> list[dict]:
    """EvalGate records: one per trial and run; correct means the target skill was chosen."""
    jobs = [(t, run) for run in range(runs) for t in trials if t.request]

    def one(job) -> dict:
        t, run = job
        order = t.candidates[:]
        random.Random(f"{t.id}/{run}").shuffle(order)
        lines = [f"{i}. {by_key[c].name}: {by_key[c].description}" for i, c in enumerate(order, 1)]
        out = chat(PICK_SYSTEM, PICK_USER.format(request=t.request, options="\n".join(lines)), max_tokens=8,
                   seed=run)
        n = parse_choice(out, len(order))
        chosen = order[n - 1] if n else None
        return {"system": system, "run": run, "question_id": t.id, "correct": chosen == t.id,
                "category": "says when" if t.says_when else "no when", "chosen": chosen, "answer": out[:40],
                "target_position": order.index(t.id) + 1, "nearest_similarity": t.nearest_similarity}
    return parallel(one, jobs, workers)


def save_trials(trials: list[Trial], path: Path) -> None:
    path.write_text("".join(json.dumps(asdict(t)) + "\n" for t in trials))


def load_trials(path: Path) -> list[Trial]:
    return [Trial(**json.loads(line)) for line in path.read_text().splitlines() if line.strip()]
