import random

from skillbench import select as S
from skillbench import tasks as T
from skillbench.skill import find_skills


def test_extract_code_and_run_tests():
    task = T.Task("t", "add", "assert add(2, 3) == 5\nassert add(-1, 1) == 0")
    good = "Here:\n```python\ndef add(a, b):\n    return a + b\n```"
    assert T.run_tests(T.extract_code(good), task) == (True, "")
    ok, why = T.run_tests("def add(a, b):\n    return a - b", task)
    assert not ok and "AssertionError" in why
    assert T.run_tests("", task) == (False, "no code in the answer")
    assert T.run_tests("while True: pass", task, timeout=1) == (False, "timed out")
    assert T.extract_code("no code here") == ""


def test_tests_run_isolated_from_the_environment(monkeypatch):
    monkeypatch.setenv("SECRET_TOKEN", "abc")
    task = T.Task("t", "", "import os\nassert 'SECRET_TOKEN' not in os.environ")
    assert T.run_tests("x = 1", task)[0]


def test_evaluate_runs_every_task_every_run_with_the_skill_in_the_prompt():
    seen = []

    def chat(system, user, max_tokens, seed):
        seen.append(system)
        return "```python\ndef add(a, b):\n    return a + b\n```" if "SKILL" in system else "nope"
    tasks = [T.Task(f"t{i}", "add", "assert add(1, 2) == 3") for i in range(4)]
    base = T.evaluate(tasks, chat, "none", None, runs=2, workers=2)
    skilled = T.evaluate(tasks, chat, "skill", "SKILL body", runs=2, workers=2)
    assert len(base) == len(skilled) == 8
    assert not any(r["correct"] for r in base) and all(r["correct"] for r in skilled)
    assert {r["run"] for r in skilled} == {0, 1}


def test_parse_choice():
    assert S.parse_choice("3", 10) == 3
    assert S.parse_choice("Skill 7: foo", 10) == 7
    assert S.parse_choice("12", 10) is None
    assert S.parse_choice("none", 10) is None


def make_pool(make, n=30):
    topics = ["pdf files", "excel sheets", "git branches", "docker images", "sql queries", "http apis"]
    for i in range(n):
        t = topics[i % len(topics)]
        make(f"s{i:02d}", f"name: s{i:02d}\ndescription: Work with {t}, variant {i}. Use when the user needs {t}.",
             f"# Skill {i}\n" + f"Instructions about {t} number {i}. " * 20)


def test_trials_use_look_alikes_and_pick_scores_the_target(make, tmp_path):
    make_pool(make)
    skills = find_skills(tmp_path)
    by_key = {S._key(s, tmp_path): s for s in skills}
    trials = S.build_trials(skills, tmp_path, n=8, k=5, seed=1)
    assert len(trials) == 8 and all(len(t.candidates) == 5 and t.candidates[0] == t.id for t in trials)
    topic = lambda key: by_key[key].description.split(",")[0]  # noqa: E731
    assert all(sum(topic(c) == topic(t.id) for c in t.candidates) >= 4 for t in trials)  # neighbours share the topic

    def writer(system, user, max_tokens, seed):
        return "I need help with " + user.split("Instructions about ")[1].split(".")[0]
    S.write_requests(trials, by_key, writer, workers=2)
    assert all(t.request.startswith("I need help with") for t in trials)

    def oracle(system, user, max_tokens, seed):     # picks the option whose number in the text matches
        n = user.split("number ")[1].split(" ")[0] if "number " in user else None
        want = user.split("help with ")[1].split("\n")[0]
        lines = user.split("Skills:\n")[1].split("\n\n")[0].splitlines()
        for line in lines:
            if f"variant {want.split()[-1]}." in line:
                return line.split(".")[0]
        return "1" if n is None else "1"
    records = S.pick(trials, by_key, oracle, runs=3, workers=2)
    assert len(records) == 24 and all(r["correct"] for r in records)
    positions = {r["target_position"] for r in records}
    assert len(positions) > 1                          # shuffled, so the target is not always first
    rnd = S.pick(trials, by_key, lambda *a, **k: str(random.randint(1, 5)), runs=3, workers=2)
    assert sum(r["correct"] for r in rnd) < 24
