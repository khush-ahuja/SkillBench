"""Build tasks.jsonl from MBPP (sanitized test split): short Python functions with assert-based tests.

python bench/make_tasks.py --out bench/tasks_mbpp.jsonl
"""
import argparse
import json

from datasets import load_dataset


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", default="bench/tasks_mbpp.jsonl")
    a = p.parse_args()
    rows = load_dataset("google-research-datasets/mbpp", "sanitized", split="test")
    with open(a.out, "w") as f:
        for r in rows:
            # The first test shows the expected function name and signature, as in the MBPP paper's prompt.
            prompt = f"{r['prompt']}\nYour code should pass this test:\n{r['test_list'][0]}"
            f.write(json.dumps({"id": f"mbpp/{r['task_id']}", "prompt": prompt,
                                "tests": "\n".join(r["test_list"]), "setup": "\n".join(r["test_imports"])}) + "\n")
    print(f"{len(rows)} tasks -> {a.out}")


if __name__ == "__main__":
    main()
