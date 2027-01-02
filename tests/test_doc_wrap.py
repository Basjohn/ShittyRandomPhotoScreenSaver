"""tools/doc_wrap.py: over-long prose is refilled inside 120 columns and nothing else moves."""
from tools.doc_wrap import LIMIT, process

LONG = " ".join(["word"] * 40)


def test_an_over_long_list_item_is_refilled_at_its_continuation_indent_with_every_word_kept():
    text = f"- [ ] {LONG}\n  {LONG}\n- next item\n"
    fixed, over = process(text, fix=True)
    assert over == []
    assert fixed.split() == text.split()
    lines = fixed.split("\n")
    assert lines[0].startswith("- [ ] ") and all(line.startswith("  word") for line in lines[1:-2])
    assert all(len(line) <= LIMIT for line in lines)


def test_a_dash_or_a_number_never_begins_a_line_where_it_would_be_an_item():
    """`(1 - t)` and "down by 5." had become items of a list on two pages (2 January 2027)."""
    for mark in ("-", "5.", "*"):
        for wide in range(1, 16):           # one of them breaks exactly before the mark
            text = f"- {' '.join(['word'] * 20)} {'x' * wide} last {mark} then {LONG}\n"
            fixed, over = process(text, fix=True)
            assert over == [] and fixed.split() == text.split()
            assert not any(line.lstrip().startswith(mark + " ") for line in fixed.split("\n")[1:]), (mark, wide)


def test_a_block_within_the_limit_is_left_byte_for_byte():
    text = "- short item\n   oddly indented continuation\n"
    assert process(text, fix=True)[0] == text


def test_code_fences_tables_and_headings_are_never_touched():
    text = f"```\n{LONG}\n```\n| {LONG} |\n# {LONG}\n"
    assert process(text, fix=True)[0] == text


def test_a_backtick_span_is_never_broken():
    span = "`" + " ".join(["a/b"] * 30) + "`"
    text = f"- {LONG} {span} tail\n"
    fixed, _ = process(text, fix=True)
    assert any(span in line for line in fixed.split("\n"))


def test_one_unbreakable_token_is_allowed_and_prose_over_the_limit_is_reported():
    token = "`" + "x" * 150 + "`"
    assert process(f"- {token}:\n", fix=False)[1] == []
    assert process(f"- {LONG}\n", fix=False)[1] == [1]


def test_a_file_that_is_not_markdown_is_refused_untouched(tmp_path):
    import pytest

    from tools.doc_wrap import main

    code = tmp_path / "module.py"
    source = 'def f():\n    """' + "word " * 30 + '"""\n    return 1\n'
    code.write_text(source, encoding="utf-8")
    with pytest.raises(SystemExit):
        main([str(code), "--fix"])
    assert code.read_text(encoding="utf-8") == source
