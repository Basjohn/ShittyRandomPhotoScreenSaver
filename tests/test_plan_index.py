"""tools/plan_index.py: every plan starts with a rough summary and an index of its own headings (operator, 16 Dec)."""
from tools.plan_index import ROOT, check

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


def test_the_live_plan_starts_with_both():
    text = (ROOT / "Current_Plan.md").read_text(encoding="utf-8")
    assert check(text)[1] == []
