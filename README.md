# SkillBench

[![tests](https://github.com/khush-ahuja/SkillBench/actions/workflows/tests.yml/badge.svg)](https://github.com/khush-ahuja/SkillBench/actions/workflows/tests.yml)

Agent skills (`SKILL.md` folders for Claude Code, Codex, Cursor, Gemini CLI and others) are the fastest-growing kind of open-source AI project this year, and thousands are published every month. Almost none are tested. SkillBench answers three questions about a skill or a whole collection:

1. **Will it load and work as written?** `skillbench check` finds broken file links, skills too long to load cheaply, and descriptions that never say when to use them.
2. **Will the agent pick it?** `skillbench select` measures how often a model chooses the right skill from ten look-alikes, given only names and descriptions, which is all an agent reads at that point.
3. **Does it help?** `skillbench tasks` runs coding tasks with and without a skill, several times each, and uses [EvalGate](https://github.com/khush-ahuja/EvalGate)'s paired statistics to say whether the difference is real.

## Results

### What the checker finds in public collections

Checked on 27 Dec 2026, each distinct `SKILL.md` counted once:

| Collection | Skills | No "when to use" in the description | Over ~5,000 tokens | Links to missing files |
|---|---|---|---|---|
| [sickn33/agentic-awesome-skills](https://github.com/sickn33/agentic-awesome-skills) (`skills/`) | 3,978 | **2,840 (71%)** | 151 (4%) | 91 (2%) |
| [google/skills](https://github.com/google/skills) | 244 | 8 (3%) | **52 (21%)** | 0 |
| [mattpocock/skills](https://github.com/mattpocock/skills) | 39 | **24 (62%)** | 0 | 1 |
| [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills) | 26 | 0 | 2 | 0 |
| [anthropics/skills](https://github.com/anthropics/skills) | 19 | 2 | 3 | 0 |
| [obra/superpowers](https://github.com/obra/superpowers) | 15 | 0 | 0 | 1 |

- **Most skills don't say when to use them.** An agent decides whether to load a skill from its name and description alone. The [specification](https://agentskills.io/specification) asks descriptions to cover both what the skill does and when to use it. In the largest collection, 71% describe only what.
- **Packaging inflates counts.** The largest repository ships 12,555 `SKILL.md` files, but its `skills/` folder holds 3,978 distinct ones; the rest are copies bundled as plugins. The checker counts byte-identical files once, so a copy isn't reported as a name clash.
- **How far to trust each rule:** a hand check of 25 random "no when" flags found all 25 correct. A hand check of 25 random missing-file flags in the largest collection, after the fixes in 0.1.1, found about 21 real: the skill tells the agent to read or run a file of its own that isn't there. The rest point to another tool's files or to a path in the user's own project. 0.1.1 also stops flagging files the text says belong to another skill ("load the x skill and run its `scripts/y.py`") and folders the skill says it deliberately doesn't ship ("the `reference/*` guides are not bundled"); together these removed all 4 flags in google/skills and 24 in the largest collection.

The full output is in [`results/check_corpus.json`](results/check_corpus.json).

### Selection and task results

Qwen2.5-3B-Instruct served with vLLM on one T4, 3 runs each, temperature 0.7. Full numbers: [`results/summary.json`](results/summary.json).

**Picking the right skill.** 300 skills from the largest collection, each shown beside its 9 most similar look-alikes (names and descriptions only, order shuffled), 900 choices in all.

| | Right skill chosen |
|---|---|
| All choices | **77.2%** (695 of 900) |
| Description says when to use it | 78.5% (n = 246) |
| Description doesn't | 76.8% (n = 654) |
| Nearest look-alike very similar (≥ 0.5) | 70.6% (n = 51) |
| Target listed in places 1–5 of 10 | 84.0% (388 of 462) |
| Target listed in places 6–10 of 10 | 70.1% (307 of 438) |

- **Where a skill sat in the list mattered more than how it was described.** Listed in the first five places, the right skill was chosen 84.0% of the time; in the last five, 70.1%.
- **Saying "when to use" made no measurable difference here** (78.5% vs 76.8%, well within noise). The checker's SB005 rule still follows the specification, but this run gives no evidence that the missing "when" costs a 3B model its pick.
- Near-duplicate descriptions were picked wrongly more often (70.6% right), but only 51 choices fell in that bin.

**Do popular skills help with coding tasks?** All 257 MBPP sanitized test tasks, the model's code run against every test, with and without three widely used coding skills in the system prompt:

| Skill in the prompt | Prompt size | Tasks solved | vs no skill (95% CI) | Tasks better / worse |
|---|---|---|---|---|
| none | 276 chars | 63.3% | | |
| `andrej-karpathy` | 3,791 chars | 62.4% | −0.9 pts (−4.3 to +2.5) | 38 / 39 |
| `clean-code` | 5,208 chars | 61.6% | −1.7 pts (−5.1 to +1.8) | 36 / 46 |
| `test-driven-development` | 9,737 chars | 60.7% | −2.6 pts (−6.2 to +1.0) | 38 / 53 |

- **None of the three helped.** Every skill scored slightly below no skill; none of the differences is significant (EvalGate, paired by task, sign test p = 0.14 to 1.0). The largest, test-driven-development, added 35× the prompt for 2.6 points fewer solved tasks.
- These are general-purpose coding skills on short, self-contained functions, with a 3B model. A skill that brings knowledge the model lacks (an internal API, a file format) is a different case and isn't measured here.

## Checks

| Rule | Severity | Finds |
|---|---|---|
| SB001 | error | frontmatter missing or not valid YAML |
| SB002 | error | name breaks the spec: lowercase letters, digits and single hyphens, at most 64 characters |
| SB003 | error | name differs from the skill's folder |
| SB004 | error | description missing, or over 1,024 characters |
| SB005 | warning | description never says when to use the skill |
| SB006 | warning | description under 40 characters, too short to tell skills apart |
| SB007 | error | links to a file that isn't in the skill (URLs, placeholders, code samples and files marked as not bundled are ignored) |
| SB008 | warning | `SKILL.md` over 500 lines, the spec's recommended limit |
| SB009 | warning | body over about 5,000 tokens, the spec's recommended limit for what loads at once |
| SB010 | warning | an absolute path from someone's computer, such as `/Users/alex/...` |
| SB011 | warning | description nearly the same as another skill's in the collection (TF-IDF cosine ≥ 0.8) |
| SB012 | error | two different skills in the collection share a name |

The spec's own validator, [`skills-ref`](https://github.com/agentskills/agentskills/tree/main/skills-ref), checks the frontmatter fields. SkillBench overlaps with it on those and adds the rest.

## Use it

```bash
pip install git+https://github.com/khush-ahuja/SkillBench
skillbench check path/to/skills            # exit 1 on errors; --strict fails on warnings too; --json for tools
```

In CI:

```yaml
- run: pip install git+https://github.com/khush-ahuja/SkillBench && skillbench check skills/
```

The two benchmarks need an OpenAI-compatible endpoint: vLLM, Ollama, [SlotServe](https://github.com/khush-ahuja/SlotServe) or a hosted API.

```bash
pip install "skillbench[bench] @ git+https://github.com/khush-ahuja/SkillBench"
skillbench select path/to/skills -n 300 -k 10 --runs 3 --model Qwen/Qwen2.5-3B-Instruct --out results/select
skillbench tasks bench/tasks_mbpp.jsonl path/to/skill-a path/to/skill-b --runs 3 --model Qwen/Qwen2.5-3B-Instruct --out results/tasks.jsonl
evalgate compare results/tasks.jsonl
```

[`bench/colab.ipynb`](bench/colab.ipynb) runs both on one T4 GPU.

## How the benchmarks work

**Selection.** For each target skill, the model reads the skill's body, not its description, and writes a request a user might send that needs it. Then, in a separate call, it sees the target and the nine skills whose descriptions are most similar, names and descriptions only, in shuffled order, and names the one to load. Each choice is repeated with a new order, so position effects average out. Results are split by whether the target's description says when to use it, and by how close its nearest look-alike is.

**Tasks.** [MBPP](https://huggingface.co/datasets/google-research-datasets/mbpp) (sanitized test split, 257 short Python functions). The model answers each task with no skill and with each skill added to its instructions, three times per condition. Its code runs against the task's tests in a separate interpreter with a time limit, an empty folder and no inherited environment variables. Comparisons are paired by task, with a bootstrap interval and a sign test.

## Tests

14 offline tests: every rule against hand-made skills, including the false alarms found in public collections; identical copies not counted as clashes; sandboxed test runs; and both benchmarks end to end against scripted models.

```bash
pip install -e ".[dev]" && pytest
```

## Limitations

- The "when to use" check reads wording, not meaning. A description such as "Draft and publish LinkedIn posts" implies when, but doesn't say it, and is flagged.
- Token counts are estimated at four characters per token.
- The selection test uses requests written by a model, which can be cleaner than what people type.
- Skills written for agents that can run commands are tested here in a single answer with no tools, which is a narrower setting than they were written for.

## License

MIT
