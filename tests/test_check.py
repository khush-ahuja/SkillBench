import json

from skillbench.check import check_collection, check_skill, summarize
from skillbench.cli import main
from skillbench.skill import find_skills, load_skill

GOOD = "name: pdf-tools\ndescription: Extract text and tables from PDF files. Use when the user mentions PDFs or forms."


def rules(skill):
    return sorted(f.rule for f in check_skill(skill))


def test_a_good_skill_passes(make):
    d = make("pdf-tools", GOOD, "See [the guide](references/guide.md) and run scripts/extract.py.\n",
             files=["references/guide.md", "scripts/extract.py"])
    assert rules(load_skill(d)) == []


def test_frontmatter_problems(make):
    assert rules(load_skill(make("a", "name: a\ndescription: [unclosed"))) == ["SB001"]
    d = make("b", "x: 1")
    (d / "SKILL.md").write_text("# no frontmatter\n")
    assert rules(load_skill(d)) == ["SB001"]


def test_name_rules(make):
    for bad in ["PDF-Tools", "-pdf", "pdf--tools", "x" * 65, ""]:
        d = make(f"n{abs(hash(bad))}", f"name: '{bad}'\ndescription: Does things. Use when needed for testing.")
        assert "SB002" in rules(load_skill(d)), bad
    assert rules(load_skill(make("other-folder", GOOD))) == ["SB003"]


def test_description_rules(make):
    assert "SB004" in rules(load_skill(make("pdf-tools", "name: pdf-tools")))
    assert "SB004" in rules(load_skill(make("pdf-tools", f"name: pdf-tools\ndescription: {'a ' * 600}")))
    assert rules(load_skill(make("pdf-tools", "name: pdf-tools\ndescription: Helps with PDFs."))) == ["SB005", "SB006"]
    folded = "name: pdf-tools\ndescription: >\n  Extracts text from PDFs.\n  Use this when someone sends a PDF."
    assert rules(load_skill(make("pdf-tools", folded))) == []


def test_when_check_does_not_count_use_this_to(make):
    desc = "name: pdf-tools\ndescription: Use the PDF client to extract text and tables from many kinds of files."
    assert rules(load_skill(make("pdf-tools", desc))) == ["SB005"]


def test_links_to_missing_files_but_not_urls_placeholders_or_code(make):
    body = ("Read [the guide](references/guide.md), [docs](https://x.io/a.md), [Title](URL), [x](path/{name}.md).\n"
            "Run scripts/missing.py.\n```\ncp templates/in_user_project.html .\n```\n"
            "`<support-root>/references/elsewhere.md` lives outside. references/external.md is not bundled.\n")
    found = [f.message for f in check_skill(load_skill(make("pdf-tools", GOOD, body)))]
    assert sorted(found) == ["references/guide.md", "scripts/missing.py"]


def test_length_and_absolute_paths(make):
    long = "line\n" * 600
    assert rules(load_skill(make("pdf-tools", GOOD, long))) == ["SB008"]
    big = "word " * 5000
    assert rules(load_skill(make("pdf-tools", GOOD, big))) == ["SB009"]
    assert rules(load_skill(make("pdf-tools", GOOD, "Open /Users/alex/notes.txt\n"))) == ["SB010"]


def test_collection_checks_and_identical_copies(make, tmp_path):
    make("a/pdf-tools", GOOD)
    make("b/pdf-tools", GOOD)                       # same file twice: packaging, not a clash
    make("c/pdf-tools", GOOD + " Also handles scans.")   # same name, different skill
    make("pdf-reader", "name: pdf-reader\ndescription: Extract text and tables from PDF files. "
         "Use when the user mentions PDFs or forms, or scanned forms.")
    skills = find_skills(tmp_path)
    found = check_collection(skills)
    assert sorted(f.rule for f in found if f.rule in ("SB011", "SB012")) == ["SB011", "SB012"]
    s = summarize(skills[:1], [])
    assert s["skills"] == 1 and s["with_errors"] == 0


def test_cli_exit_codes_and_json(make, tmp_path, capsys):
    make("pdf-tools", GOOD)
    assert main(["check", str(tmp_path)]) == 0
    make("vague", "name: vague\ndescription: Does a few useful things with documents and files.")
    assert main(["check", str(tmp_path)]) == 0                 # warnings only
    assert main(["check", str(tmp_path), "--strict"]) == 1
    make("bad", "name: Bad")
    capsys.readouterr()
    assert main(["check", str(tmp_path), "--json"]) == 1
    report = json.loads(capsys.readouterr().out)
    assert report["summary"]["skills"] == 3 and report["summary"]["with_errors"] == 1
    assert main(["check", str(tmp_path / "nothing")]) == 2


def test_files_of_another_skill_are_not_missing(make):
    body = ("If the spec has quotas, load the `rate-limits` skill, and run its `scripts/check.py`.\n\n"
            "Read the Kane CLI skill's `references/testrun.md` first.\n\n"
            "Delegate to the `slo` skill. That skill owns the templates (`references/t.md`).\n\n"
            "Read this skill's `references/own.md`.\n")
    d = make("caller", "name: caller\ndescription: Calls other skills. Use when testing cross-skill links.", body)
    found = [f.message for f in check_skill(load_skill(d / "SKILL.md")) if f.rule == "SB007"]
    assert found == ["references/own.md"]


def test_folders_the_skill_says_it_does_not_ship(make):
    body = ("This catalog tree contains only this file: all `reference/` paths below are upstream "
            "prerequisites, not bundled playbooks.\n\nRead reference/python-patterns.md and see [x](scripts/run.py).\n")
    d = make("lean", "name: lean\ndescription: Ships one file. Use when testing unbundled references.", body)
    found = [f.message for f in check_skill(load_skill(d / "SKILL.md")) if f.rule == "SB007"]
    assert found == ["scripts/run.py"]


def test_other_ways_of_saying_not_bundled(make):
    for note in ("The `reference/*` guides named above are not bundled.",
                 "Inspect the upstream `reference/<language>-patterns.md`; "
                 "the reference files listed below are not bundled."):
        d = make(f"n{abs(hash(note))}", "name: x\ndescription: Ships one file. Use when testing unbundled references.",
                 note + "\n\nSee reference/playbook.md.\n")
        assert [f.rule for f in check_skill(load_skill(d / "SKILL.md")) if f.rule == "SB007"] == []


def test_links_inside_code_samples_are_examples(make):
    body = ("Offer to add this to the README:\n\n   ```markdown\n   ![card](./card.svg)\n   ```\n\n"
            "~~~\n| [0001](0001-use-nextjs.md) |\n~~~\n\nSee [guide](references/guide.md).\n")
    d = make("examples", "name: examples\ndescription: Shows examples. Use when testing code samples.", body)
    assert [f.message for f in check_skill(load_skill(d / "SKILL.md")) if f.rule == "SB007"] == ["references/guide.md"]
