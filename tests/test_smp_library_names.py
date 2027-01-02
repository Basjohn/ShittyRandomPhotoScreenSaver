"""Names in every script (``smp/library/names.py``): which are the same, in what order they stand, by what they are found, and
that a path comes back as it was. One table of names is asked everything; the search goes through SQLite's own table."""
from __future__ import annotations

import hashlib
import os
import random
import sqlite3
import sys
import unicodedata

import pytest

from smp.library import names
from tests._names_of_every_script import NAMES, NO_TEXT

#: As in the table ``words`` of the library's store, and the same without the signs it adds.
TOKENIZER = "unicode61 remove_diacritics 0 categories 'L* M* N* Co S*'"
WITHOUT_CATEGORIES = "unicode61 remove_diacritics 0"


class Search:
    """SQLite's search table in memory, filled and asked as the library does, or as a control says."""

    def __init__(self, said, kept=names.words, asked=names.question, tokenizer=TOKENIZER):
        self.asked, self.table = asked, sqlite3.connect(":memory:")
        self.table.execute("CREATE VIRTUAL TABLE words USING fts5 (title, content='', contentless_delete=1, "
                           f"tokenize=\"{tokenizer}\", prefix='1 2')")
        self.table.executemany("INSERT INTO words (rowid, title) VALUES (?, ?)", ((n, kept(name)) for n, name in enumerate(said)))

    def __call__(self, typed: str) -> set[int]:
        return {row for row, in self.table.execute("SELECT rowid FROM words WHERE words MATCH ?", (self.asked(typed),))}


def _wrong(search: Search) -> list[str]:
    """What the table of names expects of a search and does not get."""
    wrong = []
    for number, row in enumerate(NAMES):
        first = names.signs(row.name)[0]
        while_typing = [row.name[:end] for end in range(1, len(row.name) + 1)]
        for typed in (first, row.name.split()[0], *while_typing, *row.same, *row.near):
            if number not in search(typed):
                wrong.append(f"{typed!r} does not find {row.name!r}")
        wrong += [f"{typed!r} finds {row.name!r}" for typed in row.other if number in search(typed)]
    return wrong


def test_every_name_is_found_by_its_whole_its_first_word_its_first_sign_and_at_every_key_typed():
    assert len({row.script for row in NAMES}) > 30
    assert _wrong(Search(row.name for row in NAMES)) == []


def _plain(typed: str) -> str:
    return f'"{typed.replace(chr(34), chr(34) * 2)}"*'


@pytest.mark.parametrize("search, misses", (
    (dict(kept=str, asked=_plain, tokenizer="unicode61"), ("'Strasse' does not find", "'İşin Karaca' does not find")),
    (dict(tokenizer=WITHOUT_CATEGORIES), ("'जंदगी' finds", "'C#' finds 'C++'", "'$' does not find")),
), ids=("SQLite's own folding", "the tokenizer without its categories"))
def test_control_sqlite_alone_fails_the_table(search, misses):
    wrong = _wrong(Search((row.name for row in NAMES), **search))
    assert all(any(miss in line for line in wrong) for miss in misses), wrong


def test_a_sign_of_a_script_without_spaces_is_found_inside_a_name():
    search = Search(["星の夜空へ", "เพลงรัก", "첫사랑", "소녀시대", "ចម្រៀងខ្មែរ"])
    for typed, row in (("夜空", 0), ("ヨゾラ", None), ("รัก", 1), ("사랑", 2), ("시대", 3), ("ខ្មែរ", 4)):
        assert search(typed) == ({row} if row is not None else set()), typed
    assert Search(["星の夜空へ"], str, _plain, "unicode61")("夜空") == set()                        # control


def test_korean_is_found_at_every_key():
    """A syllable changes while it is typed: 사랑 is 살 for a moment, and 닭이 is 닭 before it is 달기."""
    first, final = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ", "_ㄱㄲㄳㄴㄵㄶㄷㄹㄺㄻㄼㄽㄾㄿㅀㅁㅂㅄㅅㅆㅇㅈㅊㅋㅌㅍㅎ"
    both = {"ㄳ": "ㄱㅅ", "ㄵ": "ㄴㅈ", "ㄶ": "ㄴㅎ", "ㄺ": "ㄹㄱ", "ㄻ": "ㄹㅁ", "ㄼ": "ㄹㅂ", "ㄽ": "ㄹㅅ", "ㄾ": "ㄹㅌ", "ㄿ": "ㄹㅍ", "ㅀ": "ㄹㅎ", "ㅄ": "ㅂㅅ"}
    halves = {9: 8, 10: 8, 11: 8, 14: 13, 15: 13, 16: 13, 19: 18}                    # ㅘ begins as ㅗ

    def on_screen(name: str):
        for at, syllable in enumerate(name):
            lead, rest = divmod(ord(syllable) - 0xAC00, 588)
            vowel, end = divmod(rest, 28)
            before = name[:at]
            yield before + first[lead]
            last = ord(before[-1]) - 0xAC00 if before else 1
            if last % 28 == 0 and first[lead] in final:                              # it hangs on the syllable before
                yield before[:-1] + chr(ord(before[-1]) + final.index(first[lead]))
            elif before:
                for whole, (one, two) in both.items():
                    if final[last % 28] == one and first[lead] == two:
                        yield before[:-1] + chr(ord(before[-1]) - last % 28 + final.index(whole))
            open_ = ord(syllable) - end
            if vowel in halves:
                yield before + chr(open_ + (halves[vowel] - vowel) * 28)
            yield before + chr(open_)
            if final[end] in both:
                yield before + chr(open_ + final.index(both[final[end]][0]))
            yield before + syllable

    said = ["사랑", "닭이", "달기", "와이", "값싼", "의사", "깎아"]
    search = Search(said)
    for row, name in enumerate(said):
        states = list(on_screen(name))
        assert len(states) > 3 and [typed for typed in states if row not in search(typed)] == []
    assert search("사람") == search("시랑") == set() and search("닭") == {1, 2}


def test_a_beginning_is_not_taken_for_a_whole_and_two_names_do_not_run_together():
    search = Search(["So Long", "No Way", "HOMEMADE Blues", "C", "C++"])
    assert search("sol") == search("now") == set() and search("solong") == {0} and search("noway") == {1}
    assert search("home made") == {2} and search("c") == {3, 4} and search("c++") == {4}
    table = Search([("夜", "空"), ("夜空", "よぞら")], kept=lambda several: names.words(*several))
    assert table("夜空") == table("ヨゾラ") == {1} and table("空") == {0, 1}


def test_the_last_word_is_a_beginning_and_every_other_one_is_whole():
    search = Search(["Black Sabbath", "Blackbird", "Simon & Garfunkel"])
    assert search("bla") == {0, 1} and search("bla sab") == set() and search("sab black") == set()
    assert search("sabbath bla") == {0} and search("simon - garf") == search("Simon &") == {2}


def test_nothing_typed_breaks_the_question():
    search = Search(["anything"])
    rng = random.Random(1)
    typed = ['"', '""', "'", "*", "^", "(", "NEAR(a b)", "AND", "a OR", "NOT b", "title:", "{title}:a", "-a", "a*b*", "\0", "a\0b", "\\",
             "a " * 5000, "a" * 100_000, "+" * 900, "a-" * 900, "가 " * 900, "夜" * 900, *NO_TEXT, "\ue000", "\ue001anything", "1+", "+ +"]
    typed += ["".join(_any_sign(rng) for _ in range(rng.randint(1, 12))) for _ in range(3000)]
    for text in typed:
        if names.question(text):
            search(text)
    assert all(names.question(nothing) == "" for nothing in ("", "  \t\n", "\u200b", "\u0301", "\ud800"))
    assert search("anything AND") == search('any"') - {0} and search("ANYTHING") == {0}


@pytest.mark.parametrize("long", ("a" * 100_000 + ".", "a." * 50_000, "夜" * 100_000, "$" * 100_000, "-" * 100_000, "é\u0301" * 50_000, "9" * 100_000,
                                  "the " * 25_000, "ーー" * 50_000, "👩\u200d" * 50_000, "\u1039က" * 50_000), ids=lambda long: ascii(long[:2]))
def test_a_very_long_text_takes_no_longer_than_its_length(long):
    """A pattern that looks back from every letter takes minutes here. A comment in a tag can be that long."""
    told = [bool(made(long)) for made in (names.words, names.order, names.key, names.question)]
    told += len(names.cut(long, 50)) < 100, "".join(names.signs(long)) == long, names.mended(long) == long
    assert all(told), told


def test_sqlite_takes_every_sign_there_is():
    """Each character Unicode knows, by itself and at the end of a word. Chinese and Korean in samples."""
    signs = [chr(n) for n in range(1, sys.maxunicode + 1)
             if unicodedata.category(chr(n)) not in ("Cn", "Cs", "Co") and (n % 97 == 0 or not 0x3400 <= n < 0xD7A4 and n < 0x17000 or 0x1B170 < n < 0x20000)]
    for before in ("", "a"):
        said = [before + sign for sign in signs if names.words(before + sign)]
        assert len(said) > 20_000
        table = Search(said).table
        table.execute("CREATE VIRTUAL TABLE terms USING fts5vocab (words, instance)")
        found = [0] * len(said)
        for number, in table.execute("SELECT doc FROM terms"):
            found[number] += 1
        assert [name for name, count in zip(said, found) if count != len(names.words(name).split(" "))] == []


@pytest.mark.parametrize("row", NAMES, ids=lambda row: ascii(f"{row.script}-{row.name}"))
def test_the_same_name_has_the_same_key_and_another_one_has_not(row):
    here = names.key(row.name)
    assert here and [spelling for spelling in row.same if names.key(spelling) != here] == []
    assert [spelling for spelling in (*row.other, *row.near) if names.key(spelling) == here] == []


def test_control_sqlites_lower_case_and_python_s_know_too_little():
    sqlite = sqlite3.connect(":memory:")
    for fold in (lambda name: sqlite.execute("SELECT lower(?)", (name,)).fetchone()[0], str.casefold):
        assert sum(fold(row.name) != fold(same) for row in NAMES for same in row.same) > 40


def test_two_artists_may_share_a_key_and_a_name_of_nothing_has_none():
    assert names.key("bôa") == names.key("BoA")
    assert names.key("") == names.key(" \u200b\ufeff") == ""


def test_a_list_stands_as_a_listener_expects():
    expected = [
        "!!!", "?", "❤ love", "2 Unlimited", "007", "9", "10 Years", "50 Cent", "99 Luftballons", "1999",
        "ABBA", "abba", "AC/DC", "Ævi", "An Albatross", "An Nhiên", "The Beatles", "“Heroes”", "A Perfect Circle", "Queen", "Vol. 2", "Vol. 10", "Zoë",
        "Άννα", "Βίκυ", "Ёлка", "Жанна", "И", "Їжак", "Йога", "Кино", "Ђорђе" and "Яна", "שיר", "أغنية", "پری", "ترانه",
        "हिन्दी", "เกม", "เพลง", "มา", "სიმღერა", "ዘፈን", "ចម្រៀង",
        "ガス", "かんな", "キャンディ", "ラーメン", "らじお", "夜空", "𠮷野家", "가수", "사랑",
    ]
    mixed = list(expected)
    random.Random(3).shuffle(mixed)
    assert sorted(mixed, key=names.order) == expected
    assert sorted(mixed) != expected != sorted(mixed, key=str.casefold)                              # controls


def test_a_reading_decides_where_a_name_stands():
    row = {row.name: row.reading for row in NAMES if row.reading}
    assert sorted(["Nina", "Mika", "中島美嘉"], key=lambda name: names.order(name, row.get(name, ""))) == ["Mika", "中島美嘉", "Nina"]
    assert sorted(["ラーメン", "ミク", "夜空"], key=lambda name: names.order(name, row.get(name, ""))) == ["ミク", "夜空", "ラーメン"]
    assert names.order("夜空", "  ") == names.order("夜空") and names.order("夜空", "よぞら") != names.order("ヨゾラ")


_ALPHABETS = ("aAbBzZ 019.'-&!$", "éÉßøıİŁ", "αΩςά", "яЙиїё", "שָׁ", "أاىیة", "हिन्दी", "ก็เพ", "ガガがカーっゃ", "夜空𠮷", "가각힣ㅎᆨ", "\u0301\u200d\u200c\ufe0f", "👩🚀🇯🇵♥",
              "\0\t\n\ufffd\ud800\udfff", "\ue000\ue001\U0010fffd", "１²½Ⅳ")


def _any_sign(rng: random.Random) -> str:
    if rng.random() < .9:
        return rng.choice(rng.choice(_ALPHABETS))
    return chr(rng.randrange(sys.maxunicode))


def _random_names() -> list[str]:
    rng = random.Random(20270102)
    return sorted({"".join(_any_sign(rng) for _ in range(rng.randint(0, 6))) for _ in range(20_000)})


def test_no_two_names_stand_in_the_same_place_and_sqlite_sorts_as_python_does():
    said = _random_names()
    places = {names.order(name): number for number, name in enumerate(said)}
    assert len(places) == len(said) > 10_000
    table = sqlite3.connect(":memory:")
    table.execute("CREATE TABLE shown (song INTEGER PRIMARY KEY, by_title TEXT NOT NULL) STRICT")
    table.executemany("INSERT INTO shown VALUES (?, ?)", ((number, place) for place, number in places.items()))
    assert [song for song, in table.execute("SELECT song FROM shown ORDER BY by_title")] == [places[place] for place in sorted(places)]
    assert len({names.order(name).partition("\t")[0] for name in said}) < len(said)                  # control: without the name


#: EXACT-VALUE INVARIANT: these texts stand in a listener's database, so they are the same on both systems and change only with
#: ``RULE``. Red with the same number: raise our part of it, and take the sum again. Red because the number is new here: Python
#: brought another Unicode; take the sum for it.
STORED = {116: "39f0bcdf0e328599"}


def test_the_same_names_give_the_same_texts_everywhere_until_the_rule_has_another_number():
    told = hashlib.sha256()
    for name in _random_names():
        told.update("\n".join((names.key(name), names.order(name), names.words(name))).encode("utf-8"))
    assert STORED.get(names.RULE) == told.hexdigest()[:16], names.RULE


@pytest.mark.parametrize("said, meant", (
    ("BeyoncÃ©", "Beyoncé"), ("BeyoncÃƒÂ©", "Beyoncé"), ("Ã–sterreich", "Österreich"), ("Ä°stanbul", "İstanbul"), ("Donâ€™t", "Don’t"),
    ("voilÃ\u00a0", "voilà"), ("å¤œç©º", "夜空"), ("Ð™Ð¾Ð³Ð°", "Йога"), ("Bj\udcf6rk", "Bj\ufffdrk"), ("", ""),
))
def test_letters_read_wrongly_are_right_again(said, meant):
    assert names.mended(said) == meant == names.mended(meant)


def test_what_only_looks_like_damage_stays():
    for right in [row.name for row in NAMES] + ["CAFÉ’S", "“CAFÉ”", "CAFÉ…", "MANHÃ…", "IRMÃ’S", "POKÉ®", "SMÅ – STORE", "É…", "Ã"]:
        assert names.mended(right) == right


def test_a_path_comes_back_as_it_was_and_two_keys_are_the_same_where_the_file_is(tmp_path):
    """Asked of the system itself: a file is made under one name and looked for under the other."""
    for name in [*NO_TEXT, *(row.name for row in NAMES)]:
        kept = names.path_bytes(name)
        assert isinstance(kept, bytes) and names.path_text(kept) == name
        names.mended(name).encode("utf-8")                                                          # and can be shown
    for made in (*NO_TEXT, "Beyoncé", "STRASSE", "ÆVI", "İzel", "ЙОГА", "𐐀𐐁", "ꭰ", "夜空", "\u212aelvin"):
        file = tmp_path / made
        file.write_bytes(b"")
        assert [name for name in os.listdir(tmp_path) if names.path_bytes(name) == names.path_bytes(made)] == [made]
        for other in {made, made.lower(), made.upper(), made.swapcase(), "straße", "Beyonce\u0301", "izel", "kelvin", "и\u0306ога"}:
            same = names.path_key(str(tmp_path / other)) == names.path_key(str(file))
            assert same == (tmp_path / other).exists(), (made, other)
        file.unlink()


def test_a_sign_is_what_a_reader_sees_as_one():
    for text, expected in (
        ("Beyonce\u0301!", ["B", "e", "y", "o", "n", "c", "e\u0301", "!"]),
        ("👩🏽‍🚀🇯🇵🇰🇷1️⃣", ["👩🏽‍🚀", "🇯🇵", "🇰🇷", "1️⃣"]),
        ("🏴󠁧󠁢󠁥󠁮󠁧󠁿👨‍👩‍👧‍👦", ["🏴󠁧󠁢󠁥󠁮󠁧󠁿", "👨‍👩‍👧‍👦"]),
        ("हिन्दी", ["हि", "न्दी"]), ("น้ำเพลง", ["น้ำ", "เพ", "ล", "ง"]), ("ខ្មែរ", ["ខ្មែ", "រ"]), ("မြန်မာ", ["မြ", "န်", "မာ"]),
        (unicodedata.normalize("NFD", "각나"), [unicodedata.normalize("NFD", "각"), unicodedata.normalize("NFD", "나")]),
        ("ㅋㅋ", ["ㅋ", "ㅋ"]), ("ｶﾞ夜", ["ｶﾞ", "夜"]), ("a\r\nb", ["a", "\r\n", "b"]), ("", []),
    ):
        assert names.signs(text) == expected


def test_a_cut_never_goes_through_a_sign():
    for text in [row.name for row in NAMES] + _random_names()[::20]:
        whole = names.signs(text)
        assert "".join(whole) == text
        ends = [len("".join(whole[:count])) for count in range(len(whole) + 1)]
        for most in range(1, len(text) + 2):
            assert len(names.cut(text, most)) == max([end for end in ends if end <= most and end] or ends[1:2] or [0])
    assert names.cut("👩🏽‍🚀 flies", 1) == "👩🏽‍🚀" and names.cut("Beyonce\u0301", 7) == "Beyonc"
    assert len(names.cut("a" + "\u0301" * 10_000, 50)) <= 50                                       # no sign is that long
