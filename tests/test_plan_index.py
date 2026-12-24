"""tools/plan_index.py: every plan starts with a rough summary and an index of its own headings (operator, 16 Dec)."""
from tools.plan_index import ROOT, check, plan_files

PLAN = """# A plan

[Return to the live plan](../../Current_Plan.md)

## Summary

What it is for.

## First `thing` (operator)

### Part

```
# a comment, not a section
```

## Again

## Again
"""


def _index(text):
    return text.split("## Index\n")[1].split("\n## ")[0].strip().split("\n")


def test_the_index_names_each_section_with_the_anchor_github_gives_it():
    fixed, problems = check(PLAN, fix=True)
    assert problems == []
    assert _index(fixed) == ["- [First `thing` (operator)](#first-thing-operator)", "  - [Part](#part)",
                             "- [Again](#again)", "- [Again](#again-1)"]
    assert fixed.index("## Summary") < fixed.index("## Index") < fixed.index("## First")
    assert check(fixed, fix=True) == (fixed, []) and check(fixed) == (fixed, [])


def test_a_heading_changed_without_its_index_is_found_and_put_right():
    fixed, _ = check(PLAN, fix=True)
    renamed = fixed.replace("### Part", "### New part")
    assert "does not match" in check(renamed)[1][0]
    assert "[New part](#new-part)" in check(renamed, fix=True)[0]


def test_a_plan_without_a_summary_or_index_is_named_and_a_summary_is_never_invented():
    bare = "# A plan\n\n## First\n\ntext\n"
    assert "Summary" in check(bare, fix=True)[1][0] and check(bare, fix=True)[0] == bare
    assert "Index" in check(PLAN)[1][0]
    empty = PLAN.replace("What it is for.\n", "")
    assert check(empty, fix=True)[1] == ["its summary is empty"]


def test_text_between_the_index_and_the_first_section_is_named_and_never_removed():
    fixed, _ = check(PLAN, fix=True)
    for intro in ("Read this first.", "- [ ] an open box", "- [elsewhere](Other.md)"):
        with_intro = fixed.replace("\n## First", f"\n{intro}\n\n## First")
        text, problems = check(with_intro, fix=True)
        assert text == with_intro and "heading" in problems[0]


def test_every_plan_starts_with_both():
    """The operator's rule for every plan and subplan; ``python tools/plan_index.py --fix FILE`` writes an index."""
    lacking = {path.relative_to(ROOT).as_posix(): problems for path in plan_files()
               if (problems := check(path.read_text(encoding="utf-8"))[1])}
    assert lacking == {}


def test_the_live_plans_do_not_explain_how_archives_are_handed_over():
    for name in ("Current_Plan.md", "Future_Work.md", "Linux_Plan.md"):
        text = (ROOT / name).read_text(encoding="utf-8").lower()
        assert not any(word in text for word in ("godzip", "god zip", "god-zip")), name
