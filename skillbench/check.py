"""Checks for problems that make a skill fail to load, load at the wrong time, or never get picked.

The spec's own validator (skills-ref) covers the frontmatter fields. These checks add what it doesn't:
links to files that aren't there, skills too long to load cheaply, descriptions that never say when to use
them, and descriptions so alike that an agent choosing between them is guessing.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from .skill import Skill

NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# An agent reads only name + description when deciding what to load, so the description has to say when.
WHEN = re.compile(r"\b(use (this|it|the skill)? ?(when|whenever|if|before|after|for|on|during|while)\b|"
                  r"(when|whenever|if) (the )?(user|you|someone|asked|working|handling|dealing|writing|building|"
                  r"creating|reviewing|debugging|setting|adding|editing|a |an |there)|trigger|invoke(d)? (when|for|on)|"
                  r"should be used|applies (when|to)|for (tasks|requests|questions) (that|about|involving))", re.I)
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
# bare paths such as scripts/extract.py or references/api.md in prose or code
BARE = re.compile(r"(?<![\w/.-])((?:scripts|references|assets|templates|resources|examples|reference)/[\w./-]+\.\w+)")
FENCE = re.compile(r"(```|~~~).*?\1", re.S)
ABSOLUTE = re.compile(r"(?:/Users/[\w.-]+|/home/[\w.-]+|[A-Z]:\\\\Users)")

MAX_LINES = 500          # the spec's recommendation for SKILL.md
MAX_TOKENS = 5000        # the spec's recommendation for the body when loaded


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str         # "error": breaks loading or the spec; "warning": likely to work badly
    path: str
    message: str


RULES = {
    "SB001": ("error", "frontmatter missing or unreadable"),
    "SB002": ("error", "name breaks the spec (lowercase letters, digits, single hyphens, at most 64 characters)"),
    "SB003": ("error", "name doesn't match the skill's folder"),
    "SB004": ("error", "description missing, or longer than 1024 characters"),
    "SB005": ("warning", "description doesn't say when to use the skill"),
    "SB006": ("warning", "description too short to tell skills apart (under 40 characters)"),
    "SB007": ("error", "links to a file that isn't in the skill"),
    "SB008": ("warning", "SKILL.md longer than 500 lines"),
    "SB009": ("warning", "body longer than about 5000 tokens"),
    "SB010": ("warning", "contains an absolute path from someone's computer"),
    "SB011": ("warning", "description nearly the same as another skill's in this collection"),
    "SB012": ("error", "two skills in this collection have the same name"),
}


def tokens(text: str) -> int:
    """Rough token count, about four characters per token for English and code."""
    return len(text) // 4


def _f(rule: str, skill: Skill, message: str) -> Finding:
    return Finding(rule, RULES[rule][0], str(skill.path), message)


def _local_refs(body: str) -> set[str]:
    refs = set()
    text = FENCE.sub("", body)  # paths and links in code samples are about the user's project
    prose = LINK.sub("", text)
    for target in LINK.findall(text) + BARE.findall(prose):
        target = target.split("#")[0].strip("<>")
        if not target or re.match(r"^[a-z][a-z0-9+.-]*:", target, re.I) or target.startswith(("/", "~")):
            continue  # URLs, mail links, anchors and absolute paths are not files inside the skill
        if not re.search(r"\.[A-Za-z0-9]{1,6}$", target) or re.search(r"[{}<>*$|`]|\.\.\.", target):
            continue  # placeholders such as (URL), (path/to/{name}.md) or (...) rather than real files
        refs.add(target)
    # files the skill itself says live elsewhere or are not shipped
    external = {r for r in refs if re.search(r"<[\w-]+>/" + re.escape(r), body) or re.search(
        r"(?im)^.*" + re.escape(r) + r".*\b(not (bundled|included|shipped)|external prerequisite)", body) or re.search(
        r"(?im)^.*\b(not (bundled|included|shipped)|external prerequisite).*" + re.escape(r), body)
        or _other_skill(r, body) or r.startswith(_unbundled_folders(body))}
    return refs - external


def _unbundled_folders(body: str) -> tuple[str, ...]:
    """Folders the skill says it deliberately doesn't ship, e.g. "all `reference/` paths below are upstream
    prerequisites, not bundled". Returns a tuple for str.startswith; empty tuple matches nothing."""
    note = r"not (bundled|included|shipped)|contains only this file|upstream prerequisites?"
    folders = []
    for sentence in re.split(r"(?<=[.!?])\s", body):
        if re.search(note, sentence, re.I):
            folders += re.findall(r"`([\w.-]+/)", sentence)  # `reference/`, `reference/*`, `reference/<x>.md`
            kinds = r"\b(references?|scripts|assets|templates|examples)\s+(?:files|guides|folder)"
            for word in re.findall(kinds, sentence, re.I):
                folders.append(word.lower() + "/")
    return tuple(folders) or ("\0",)


def _other_skill(ref: str, body: str) -> bool:
    """True when the text says the file belongs to another skill, e.g. "load the x skill and run its scripts/y.py"
    or "the x skill's references/z.md". Those files live in that skill's folder, not this one."""
    named = r"(?<!\bthis )(?<!\bthe )(?<!\ba )(?<!\byour )(?<!\beach )(?<!\bsame )(?<!\bcurrent )"
    owner = named + r"\bskill(?:'s|\u2019s)\s|" + named + r"\bskill\b[^.]{0,120}?\bits\s|\bthat skill\b"
    for para in re.split(r"\n\s*\n", body):
        for sentence in re.split(r"(?<=[.!?])\s", para):
            pos = sentence.find(ref)
            if pos > 0 and re.search(owner, sentence[:pos], re.I):
                return True
    return False


def check_skill(skill: Skill) -> list[Finding]:
    out: list[Finding] = []
    if skill.error:
        return [_f("SB001", skill, skill.error)]
    name, desc = skill.name, skill.description
    if not name or len(name) > 64 or not NAME.match(name):
        out.append(_f("SB002", skill, f"name {name!r}"))
    elif name != skill.dir.name:
        out.append(_f("SB003", skill, f"name {name!r}, folder {skill.dir.name!r}"))
    if not desc or len(desc) > 1024:
        out.append(_f("SB004", skill, f"description is {len(desc)} characters"))
    else:
        if not WHEN.search(desc):
            out.append(_f("SB005", skill, f"{desc[:90]!r}"))
        if len(desc) < 40:
            out.append(_f("SB006", skill, f"{desc!r}"))
    root = skill.dir.resolve()
    for ref in sorted(_local_refs(skill.body)):
        target = (skill.dir / ref).resolve()
        if root not in target.parents and target != root:
            continue  # points outside the skill, e.g. ../shared; not ours to judge
        if not target.exists():
            out.append(_f("SB007", skill, ref))
    lines = skill.body.count("\n") + 1
    if lines > MAX_LINES:
        out.append(_f("SB008", skill, f"{lines} lines"))
    if tokens(skill.body) > MAX_TOKENS:
        out.append(_f("SB009", skill, f"about {tokens(skill.body):,} tokens"))
    if m := ABSOLUTE.search(skill.body):
        out.append(_f("SB010", skill, m.group(0)))
    return out


def similar_pairs(skills: list[Skill], threshold: float = 0.8) -> list[tuple[int, int, float]]:
    """Pairs of skills whose descriptions have TF-IDF cosine similarity of at least `threshold`."""
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.neighbors import NearestNeighbors

    idx = [i for i, s in enumerate(skills) if s.description]
    if len(idx) < 2:
        return []
    vec = TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=1, sublinear_tf=True)
    X = vec.fit_transform([skills[i].description for i in idx])
    k = min(6, len(idx))
    nn = NearestNeighbors(n_neighbors=k, metric="cosine").fit(X)
    dist, nbr = nn.kneighbors(X)
    pairs = set()
    for row, (ds, ns) in enumerate(zip(dist, nbr, strict=True)):
        for d, n in zip(ds, ns, strict=True):
            if n != row and 1 - d >= threshold:
                a, b = sorted((idx[row], idx[n]))
                pairs.add((a, b, round(float(1 - d), 3)))
    return sorted(pairs)


def distinct(skills: list[Skill]) -> list[Skill]:
    """One skill per distinct SKILL.md text: bundles and plugin folders often ship byte-identical copies."""
    seen: set[str] = set()
    out = []
    for s in skills:
        key = hashlib.sha256(s.path.read_bytes()).hexdigest()
        if key not in seen:
            seen.add(key)
            out.append(s)
    return out


def check_collection(skills: list[Skill], similarity: float = 0.8) -> list[Finding]:
    """Per-skill checks, plus the ones that need the whole collection: shared names, look-alike descriptions.

    Identical copies of a SKILL.md count once, so packaging the same skill twice isn't reported as a clash.
    """
    skills = distinct(skills)
    out = [f for s in skills for f in check_skill(s)]
    seen: dict[str, Skill] = {}
    for s in skills:
        if s.name and not s.error:
            if s.name in seen:
                out.append(_f("SB012", s, f"{s.name!r} is also {seen[s.name].path}"))
            else:
                seen[s.name] = s
    for a, b, sim in similar_pairs(skills, similarity):
        out.append(_f("SB011", skills[b], f"{sim:.2f} similar to {skills[a].path}"))
    return out


def summarize(skills: list[Skill], findings: list[Finding]) -> dict:
    by_rule: dict[str, set[str]] = {r: set() for r in RULES}
    for f in findings:
        by_rule[f.rule].add(f.path)
    n = len(skills)
    flagged = {f.path for f in findings}
    errors = {f.path for f in findings if f.severity == "error"}
    return {
        "skills": n,
        "with_errors": len(errors),
        "with_any_finding": len(flagged),
        "by_rule": {r: {"skills": len(p), "share": round(len(p) / n, 4) if n else 0.0, "what": RULES[r][1]}
                    for r, p in by_rule.items()},
        "body_tokens_median": sorted(tokens(s.body) for s in skills)[n // 2] if n else 0,
    }


def relative(findings: list[Finding], root: Path) -> list[Finding]:
    return [Finding(f.rule, f.severity, str(Path(f.path).relative_to(root)) if Path(f.path).is_relative_to(root)
                    else f.path, f.message) for f in findings]
