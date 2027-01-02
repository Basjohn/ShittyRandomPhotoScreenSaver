"""Names in every script: when two are the same, where one stands in a list, and by which words it is found.

Every key, every sort text and every search word of the library is made here and nowhere else, because SQLite's own folding
knows too little (``Docs/Future_Work/ShittyMusicPlayer/Library_Store.md``, section 4). A name is kept and shown as it was
written; what these functions give is for comparing only and is never shown.

* ``mended``: what a file says, as text that can be kept and shown.
* ``key``: two names with the same key are the same name.
* ``order``: compared sign by sign, as Python and SQLite's BINARY do, it puts names in the order a listener expects.
* ``words`` and ``question``: what goes into the search table ``words``, and what is asked of it.
* ``path_bytes``, ``path_text``, ``path_key``: a path as the system gave it, and when two are the same file.
* ``signs`` and ``cut``: what a reader sees as one sign, and a text that ends between two of them.

It works on two tables that fill themselves: ``_FOLD`` gives for each character what is left of it when capitals and
accents do not count, ``_KIND`` one letter for what it is. A text and its kinds have the same length, so ordinary
patterns over the kinds can say "a letter with its marks" in all scripts at once. Python's Unicode tables know nearly all
of it; the few things they do not say stand below, each with where it is from.
"""
from __future__ import annotations

import os
import re
import unicodedata
from collections.abc import Callable
from functools import lru_cache
from unicodedata import category, normalize

#: The number of the rule. Another one in the database: keys, sort texts and search words are made again in idle time. Our own
#: number comes first and goes up with every change here that gives another text; behind it stands Unicode's, because a newer
#: Python may know signs that the one before did not.
RULE = 1 * 100 + int(unicodedata.unidata_version.partition(".")[0])


class _Table(dict):
    """For ``str.translate``: works each character out once, when it is first met."""

    def __init__(self, work_out: Callable[[str], str]) -> None:
        super().__init__()
        self._work_out = work_out

    def __missing__(self, code: int) -> str:
        found = self[code] = self._work_out(chr(code))
        return found


# -- What is left of a character ---------------------------------------------------------------------------------------

#: Changed before the text is brought into one form (NFKC), which would make two letters or a space with a mark of them.
_FIRST = str.maketrans({"™": "®", "℠": "®", "♭": "b", "♯": "#", "×": " x ", "¨": '"', "¯": "-", "´": "'", "¸": ",",
                        "゛": "\u3099", "゜": "\u309a"})
#: Latin letters that Unicode calls letters of their own, as people write them who lack the key. Those with a stroke, a hook or
#: a tail (ø, ł, đ) need no row: their name says whose they are.
_LATIN = {"æ": "ae", "œ": "oe", "ð": "d", "þ": "th", "ı": "i", "ȷ": "j", "ŋ": "n", "ə": "e", "ɛ": "e", "ɔ": "o"}
#: Cyrillic letters with an accent that may be left out. Й, Ї, Ў, Ѓ and Ќ are letters of their own and stay.
_CYRILLIC = {"ё": "е", "ѐ": "е", "ѝ": "и"}
#: One letter that keyboards and countries write in several ways (Lucene's ArabicNormalizer and PersianNormalizer).
_ARABIC = {**dict.fromkeys("أإآٱ", "ا"), **dict.fromkeys("ىیے", "ي"), "ک": "ك", **dict.fromkeys("ةہۀ", "ه"), "ـ": ""}
#: Dots and vowel signs that are left out as often as they are written: Hebrew, Arabic, Syriac, and the dot below in Hindi.
_LEFT_OUT = re.compile("[\u0591-\u05c7\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0711\u0730-\u074a\u08ca-\u08ff\u093c]")
#: Accents that stand on any letter: Unicode's blocks "Combining Diacritical Marks", with their supplements.
_ACCENT = re.compile("[\u0300-\u036f\u1ab0-\u1aff\u1dc0-\u1dff\u20d0-\u20ff\ufe20-\ufe2f]")
#: Says how the sign before it is drawn: a variant of its shape, or the colour of a skin.
_DRAWN = re.compile("[\u180b-\u180f\ufe00-\ufe0f\U000e0100-\U000e01ef\U0001f3fb-\U0001f3ff]")
_JOINER, _NON_JOINER = "\u200d", "\u200c"


def _flag_letter(char: str) -> bool:
    """One of the invisible letters by which the flags of England, Scotland and Wales differ."""
    return "\U000e0020" <= char < "\U000e007f"


def _bare(char: str) -> str:
    """A small Latin or Greek letter without what was added to it."""
    if char in _LATIN:
        return _LATIN[char]
    head, added, _ = unicodedata.name(char, "").partition(" WITH ")
    try:
        return unicodedata.lookup(head) if added else char
    except KeyError:
        return char


def _fold(char: str) -> str:
    kind = category(char)
    if kind == "Nd":
        return str(unicodedata.decimal(char))
    if kind == "No":
        digit = unicodedata.digit(char, None)
        return char if digit is None else str(digit)
    if kind[0] == "Z" or kind == "Cc":
        return " "
    if kind == "Cf":
        return char if char in (_JOINER, _NON_JOINER) or _flag_letter(char) else ""
    if kind == "Cs" or _ACCENT.match(char) or _LEFT_OUT.match(char) or _DRAWN.match(char):
        return ""
    if kind == "Pd" or char == "~":
        return "-"
    if char in "‘’‚‛`′" or "\u02b9" <= char <= "\u02c8":            # the Hawaiian and the Ukrainian apostrophe among them
        return "'"
    if kind in ("Pi", "Pf") or char in "„″":
        return '"'
    if char in _ARABIC:
        return _ARABIC[char]
    if char == "\u0901":                                            # Hindi writes the nasal with and without its moon
        return "\u0902"
    if "ぁ" <= char <= "ゖ" or char in "ゝゞ":                       # as capitals and small letters are to us
        return chr(ord(char) + 0x60)
    small = char.casefold()
    if small in _CYRILLIC:
        return _CYRILLIC[small]
    if kind[0] == "L" and unicodedata.name(char, "").startswith(("LATIN", "GREEK")):
        return "".join(map(_bare, normalize("NFD", char)[0].casefold()))
    return small


_FOLD = _Table(_fold)

# -- What a character is -----------------------------------------------------------------------------------------------

#: Scripts that put no space between words, by how Unicode names their letters (its line breaking class SA). Each sign of
#: theirs is a word.
_NO_SPACES = ("THAI ", "LAO ", "KHMER ", "MYANMAR ", "TAI ", "NEW TAI ")
_PICTURED = ("CJK ", "IDEOGRAPHIC ", "KATAKANA", "HIRAGANA", "BOPOMOFO ", "HENTAIGANA ", "TANGUT ", "NUSHU ")
#: Thai and Lao vowels that are letters to Unicode: written before the consonant they are spoken after, or behind it.
_VOWEL_BEFORE = re.compile("[\u0e40-\u0e44\u0ec0-\u0ec4]")
_VOWEL_BEHIND = re.compile("[\u0e30\u0e32\u0e33\u0e45\u0eb0\u0eb2\u0eb3]")
#: Of the signs that kill a vowel (Unicode's combining class 9) those that only stand there. All others bind the next
#: consonant to the one before.
_ONLY_SILENT = "\u0bcd\u0e3a\u0eba\u103a"
#: Symbols people use as brackets and dashes. All other symbols (♥, €, ÷) are part of a name.
_LIKE_DOTS = "~|<>=^`®"


def _kind(char: str) -> str:
    """One letter: ``w`` letter or digit, ``c`` one that is a word by itself, ``p`` and ``f`` its vowels before and behind,
    ``h`` Chinese and kana, ``k`` Korean syllable and ``L V T`` its parts, ``m`` mark, ``v`` mark that binds, ``e`` symbol,
    ``r`` half a flag, ``t`` flag letter, ``z`` and ``j`` joiner and its opposite, ``x`` what does not count, `` `` space."""
    kind, code = category(char), ord(char)
    if char in "\r\n":
        return "R" if char == "\r" else "N"
    if kind[0] == "Z" or kind == "Cc":
        return " "
    if char in (_JOINER, _NON_JOINER):
        return "z" if char == _JOINER else "j"
    if _flag_letter(char) or code == 0xE007F:
        return "t"
    if 0x1F1E6 <= code <= 0x1F1FF:
        return "r"
    if kind[0] == "M" or _DRAWN.match(char) or char in "\uff9e\uff9f":
        return "v" if unicodedata.combining(char) == 9 and char not in _ONLY_SILENT else "m"
    if kind[0] in "LN":
        name = unicodedata.name(char, "")
        if name.startswith("HANGUL"):
            part = name.split()[1]
            return "k" if part == "SYLLABLE" else {"CHOSEONG": "L", "JUNGSEONG": "V", "JONGSEONG": "T"}.get(part, "w")
        if name.startswith(_PICTURED):
            return "h"
        if kind != "Nd" and name.startswith(_NO_SPACES):
            return "p" if _VOWEL_BEFORE.match(char) else "f" if _VOWEL_BEHIND.match(char) else "c"
        return "w"
    if char == "%" or kind in ("Co", "Cn") or kind[0] == "S" and kind != "Sk" and char not in _LIKE_DOTS:
        return "e"
    return "x"


_KIND = _Table(_kind)
_COUNTS = _Table(lambda char: "" if _KIND[ord(char)] in " xjz" else char)


# -- One reading of a name for all --------------------------------------------------------------------------------------

_CONSONANT = "b-df-hj-np-tv-xz"
#: Signs that are read as a letter or a word, where they stand between the right neighbours. P!nk and Stop!Look: a small
#: letter and then a capital is the end of a word.
_READ_AS = (
    ("&", re.compile(r"(?<=\w)&(?=\w)|(?<=\s)&(?=\s)"), " and "),
    ("+", re.compile(r"(?<=\w)\+(?=\w)|(?<=\s)\+(?=\s)"), " and "),
    ("$", re.compile(r"(?<=[^\W\d_])\$|\$(?=[^\W\d_])"), "s"),
    ("!", re.compile(rf"(?<=[{_CONSONANT}])!(?=[{_CONSONANT}])|(?<=[{_CONSONANT.upper()}])!(?=(?i:[{_CONSONANT}]))"), "i"),
    ("#", re.compile(r"(?<=\b[A-Ga-g])#"), "♯"),
    (".", re.compile(r"(?<=\d)\.(?=\d)"), "⋅"),
    (":", re.compile(r"(?<=\d):(?=\d)"), "∶"),
    ("/", re.compile(r"(?<=\d)/(?=\d)"), "⁄"),
)


@lru_cache(maxsize=256)
def _read(name: str) -> tuple[str, str, str, str]:
    """The folded text and its kinds, and the same once more with every sign as it was written."""
    if not name.isascii():
        name = normalize("NFKC", name.translate(_FIRST))
    meant = name = name.strip()
    for sign, where, word in _READ_AS:
        if sign in meant:
            meant = where.sub(word, meant)
    written, kinds = _folded(name)
    return *((written, kinds) if meant == name else _folded(meant)), written, kinds


def _folded(text: str) -> tuple[str, str]:
    text = text.translate(_FOLD)
    kinds = text.translate(_KIND)
    if "z" in kinds:                                                # a joiner makes one emoji of two and is nothing elsewhere
        stays = [n for n, kind in enumerate(kinds) if kind != "z" or kinds[n - 1:n] == "e" == kinds[n + 1:n + 2]]
        text, kinds = ("".join(whole[n] for n in stays) for whole in (text, kinds))
    return text, kinds


# -- The same name ------------------------------------------------------------------------------------------------------

_THE_BEFORE = re.compile(r"\A\W*the (?!the$)(?=.*\w)")
_THE_BEHIND = re.compile(r"(?<=\w), ?the$")


def key(name: str) -> str:
    """Two names with the same key are the same name. Empty only for a name in which nothing can be seen.

    Capitals, accents, spaces, punctuation and a leading "The" do not count, and "&", "+" and "and" are one. A name of
    nothing but punctuation is its own key. It can be too generous (bôa and BoA are two bands), never too narrow for a
    spelling alone: the listener's "These Are Two" stands above it."""
    text = _read(name)[0]
    bare = _THE_BEHIND.sub("", _THE_BEFORE.sub("", text)).translate(_COUNTS)
    return bare or text.replace(" ", "")


# -- The order ----------------------------------------------------------------------------------------------------------

#: "An" is one only where English needs it: An Nhiên is somebody's name.
_ARTICLE_BEFORE = re.compile(r"\A\W*(?:the |a (?=\S\S)|an (?=[aeiouh]\S))(?=.*\w)")
_ARTICLE_BEHIND = re.compile(r"(?<=\w), ?(?:the|an?)$")
_NUMBER = re.compile("[0-9]+")
_LONG_KANA = re.compile("([ァ-ヺ])(ー+)")
_THAI_SWAP = re.compile(f"({_VOWEL_BEFORE.pattern})(.)")
#: Signs between two words without a space. All others leave no gap.
_GAP = "-/_\\|<>=⁄"
#: Letters whose number stands far from their place in the alphabet, and the letter they follow: Ukrainian, Belarusian,
#: Serbian, Macedonian and Kazakh, Persian and Urdu (each country's own alphabet).
_FOLLOWS = {letter: before for before, letters in {
    "г": "ґғ", "д": "ђѓ", "е": "є", "з": "ѕ", "и": "іїј", "л": "љ", "н": "њң", "т": "ћќ", "у": "ўұү", "ч": "џ", "а": "ә",
    "к": "қ", "о": "ө", "х": "һ", "ب": "پ", "ت": "ٹ", "ج": "چ", "د": "ڈ", "ر": "ڑ", "ز": "ژ", "ك": "گ", "ن": "ں"}.items()
    for letter in letters}
_BEHIND_ALL = "\U0010fffd"


def _large_kana(char: str) -> str:
    """か, が and small ヵ stand in one place; which it is decides only between names that are the same otherwise."""
    char = normalize("NFD", char)[0]
    return unicodedata.lookup(unicodedata.name(char).replace(" SMALL ", " "))


def _vowel(char: str) -> str:
    return dict(zip("AIUEO", "アイウエオ")).get(unicodedata.name(char)[-1], "")


def _place(char: str) -> str:
    """What stands for a character in a sort text. Space, ``!`` and a symbol, digits, then letters by their number, which puts
    Latin first, then Greek, Cyrillic, Armenian, Hebrew, Arabic, India's scripts, Thai and its neighbours, Georgian,
    Ethiopian, Khmer, kana, Chinese and Korean. What lies outside that row is led back to its place."""
    kind, code = _KIND[ord(char)], ord(char)
    if kind == " " or char in _GAP:
        return " "
    if kind in "xzj":
        return ""
    if kind in "ert":
        return "!" + char
    if char in _FOLLOWS:
        return _FOLLOWS[char] + _BEHIND_ALL + char
    if "ァ" <= char <= "ヺ":
        return _large_kana(char)
    if char in "\u3099\u309a" or 0xE47 <= code <= 0xE4C or 0xEC8 <= code <= 0xECC:       # voicing, Thai and Lao tones
        return ""
    if kind in "LVT":
        return "\uabff" + char                                      # a part of a Korean syllable: before the syllables
    if kind == "h":
        return "\u9fff" + char if code > 0xFFFF or 0x3400 <= code < 0x4E00 else char      # the rare Chinese behind the rest
    return "\u1fff" + char if code > 0x1FFF and kind != "k" else char                     # a rare alphabet: before kana


_PLACE = _Table(_place)


def _by_value(number: re.Match) -> str:
    """How many digits it has goes first, so that 9 stands before 10."""
    digits = number[0].lstrip("0") or "0"
    return (str(len(digits)) if len(digits) < 9 else f"9{len(digits):06}") + digits


def _unmistakable(char: str) -> str:
    """SQLite keeps no half of a surrogate pair, and a zero byte ends a text for some of its functions."""
    if char == "\0":
        return "\ufffd0"
    if category(char) == "Cs":
        return "\ufffd" + chr(ord(char) + 0x800)
    return "\ufffd\ufffd" if char == "\ufffd" else char


_LAST = _Table(_unmistakable)


def order(name: str, reading: str = "") -> str:
    """The text by which a list is sorted. ``reading`` is what the file's sort tag says, and where there is one it decides:
    only so can a Japanese or Chinese name stand where it is heard.

    "The", "A" and "An" at the beginning do not count, punctuation neither, and a number is a number. Behind a tab stands the
    name itself, so that two different names never have the same order, and accents and capitals decide where nothing
    else does."""
    return f"{_ordered(reading) or _ordered(name)}\t{name.translate(_LAST)}"


def _ordered(name: str) -> str:
    text = _read(name)[0]
    bare = _ARTICLE_BEHIND.sub("", _ARTICLE_BEFORE.sub("", text))
    if not bare.isascii():
        bare = _LONG_KANA.sub(lambda found: found[1] + (_vowel(found[1]) or "ー") * len(found[2]), bare)
        bare = _THAI_SWAP.sub(r"\2\1", bare).replace("\u0e4d\u0e32", "\u0e33").replace("\u0ecd\u0eb2", "\u0eb3")
    bare = " ".join(_NUMBER.sub(_by_value, bare.translate(_PLACE)).split())
    return bare or "".join("!" + char for char in text if char != " ")


# -- Search -------------------------------------------------------------------------------------------------------------

_WORD = "w[wmv]*"
_TOKEN = re.compile(rf"{_WORD}|(?:pc?|c)[mf]*(?:vc[mf]*)*v?|hm*|[kLVT]|e(?:ze)*t*|rr?|[mvf]+")
_BROKEN_WORD = re.compile(rf"(?<![wmv]){_WORD}+(?:[xj]++{_WORD}+)+")
_DOTS = re.compile("[xe]*x[xe]*|e+")
_NOT_COUNTED = _Table(lambda char: "" if _KIND[ord(char)] in "xj" else char)
#: Two marks out of the area Unicode leaves to everybody: nothing typed runs across the first, the second begins a whole name.
_WALL, _WHOLE = "\ue000", "\ue001"
#: A name whose key is longer is found by its words; the whole one would only make the table bigger.
_LONGEST_WHOLE = 24
#: Longer than what anybody types to find a song, and far from SQLite's limits.
_MOST_TYPED = 200
#: Korean vowels that are typed with two keys.
_TWO_KEYS = {"ᅪ": "ᅩᅡ", "ᅫ": "ᅩᅢ", "ᅬ": "ᅩᅵ", "ᅯ": "ᅮᅥ", "ᅰ": "ᅮᅦ", "ᅱ": "ᅮᅵ", "ᅴ": "ᅳᅵ"}


def _keys(part: str) -> str:
    """A part of a Korean syllable by the keys it is typed with. A consonant is the same key at the end of a syllable and at
    the beginning of the next: whoever types 사랑 has 살 on the screen for a moment."""
    if part in _TWO_KEYS:
        return _TWO_KEYS[part]
    head, last, names = unicodedata.name(part).partition("JONGSEONG ")
    try:
        return "".join(unicodedata.lookup(f"HANGUL CHOSEONG {name}") for name in names.split("-")) if last else part
    except KeyError:                                                # out of use for centuries, and no longer typed
        return part


def _in_table(char: str) -> str:
    """A character so that the table's tokenizer takes it for a part of a word: it knows no punctuation, and no sign that is
    newer than it is."""
    kind, code = _KIND[ord(char)], ord(char)
    if kind in "kLVT":
        return "".join(map(_keys, normalize("NFD", char)))
    if kind == "t":
        return chr(code - 0xE0000)
    if category(char) == "Cn":
        return f"\uf8fe{code:x}"
    if kind == "x" or char in "%\u166d":                            # the second was a full stop until Unicode 12
        return chr(0xF0000 + code)
    return "" if kind == "z" else char


_IN_TABLE = _Table(_in_table)


def _tokens(text: str, kinds: str) -> list[str]:
    return [text[found.start():found.end()] for found in _TOKEN.finditer(kinds)]


def _dots(text: str) -> str:
    """Signs in a row, each a word; a line of fifty dashes is found by its first eight."""
    return " ".join(text[:8])


def words(*names: str) -> str:
    """What the search table keeps for a column: one name or several (each composer of a song, a name and its reading).

    Its words come first and in their order. Behind them: a word with signs in it once more in one piece (AC/DC is "ac", "dc"
    and "acdc"), the signs for whoever looks for "!!!", and a short name of several words once as a whole, by its ``key``:
    so "jayz" finds Jay Z, and "sol" does not find So Long."""
    told: list[str] = []
    for name in names:
        text, kinds, written, as_written = _read(name)
        if told:
            told.append(_WALL)
        told += (its_words := _tokens(text, kinds))
        if broken := [*_BROKEN_WORD.finditer(kinds)]:
            told.append(_WALL)
            told += (text[found.start():found.end()].translate(_NOT_COUNTED) for found in broken)
        for found in _DOTS.finditer(as_written):
            if "x" in found[0] or written is not text:
                told += _WALL, _dots(written[found.start():found.end()])
        if len(its_words) > 1 and "w" in kinds and len(whole := key(name)) <= _LONGEST_WHOLE:
            told.append(_WHOLE + whole)
    return " ".join(told).translate(_IN_TABLE)


def question(typed: str) -> str:
    """What is asked of the search table (``MATCH``) for something typed; empty: nothing was asked, so everything is shown.

    Every word has to be there, and the last one may be a beginning. A whole name is found in any spelling that has the same
    ``key``. Nothing typed is ever read as SQLite's own language. To ask one column alone:
    ``title : (question)``."""
    typed = cut(typed.strip(), _MOST_TYPED)
    ways = [_asked(typed)]
    if typed.endswith("+"):                                         # Florence + ..., or C+ ...?
        ways.append(_asked(typed[:-1] + " and"))
    if ways[0]:
        whole = key(typed).translate(_IN_TABLE)
        ways += f'"{_WHOLE}{whole}"', f'"{whole}"'
    return " OR ".join(f"({way})" for way in ways if way)


def _asked(typed: str) -> str:
    text, kinds, *_ = _read(typed)
    pieces = [(text[found.start():found.end()], found[0]) for found in re.finditer("[^ ]+", kinds)]
    pieces = [piece for piece in pieces if piece[1].strip("xj")] or pieces     # a dash between two words is not looked for
    asked = []
    for number, (piece, its_kinds) in enumerate(pieces, 1):
        bare = piece.translate(_NOT_COUNTED)
        ways = [" ".join(_tokens(piece, its_kinds)) or _dots(piece), " ".join(_tokens(bare, bare.translate(_KIND)))]
        ways = [way.translate(_IN_TABLE) for way in dict.fromkeys(ways) if way]
        if number == len(pieces):
            if its_kinds[-1] == "k" and len(normalize("NFD", piece[-1])) == 3:
                ways.append(f"{ways[0][:-1]} {ways[0][-1]}")        # the last consonant may belong to the next syllable
            ways = [f'"{way}"*' for way in ways]
        else:
            ways = [f'"{way}"' for way in ways]
        asked.append(ways[0] if len(ways) == 1 else f"({' OR '.join(ways)})")
    return " AND ".join(asked)


# -- What a file says ---------------------------------------------------------------------------------------------------

#: Windows-1252 backwards. Its five empty places came through as the control characters of the same number.
_BYTE = {ord(bytes([n]).decode("cp1252", "ignore") or chr(n)): n for n in range(256)}
_MISREAD = re.compile("[\u00c2-\u00f4][^\u0000-\u007f\u00c0-\u00ff]+")
#: Signs that may well stand behind a letter with an accent: "CAFÉ’S" is no damage.
_AFTER_A_WORD = "’‘”“…–—™"
_AFTER_A_CAPITAL = _AFTER_A_WORD + "®©°²³·«» \u00a0"


def mended(text: str) -> str:
    """What a file says, as text that can be kept and shown. Every word of a tag and every file name goes through here first.

    "BeyoncÃ©" is UTF-8 that somebody read as Windows-1252, and becomes Beyoncé again; a text that only might be such
    damage stays. What is no text (half a surrogate pair out of a file name) becomes �."""
    if text.isascii():
        return text
    for _ in range(2):                                              # twice, because it happens twice
        if not any(_surely_misread(text, found) for found in _MISREAD.finditer(text)):
            break
        try:
            text = bytes(_BYTE[ord(char)] for char in text).decode("utf-8")
        except (KeyError, UnicodeDecodeError):
            break
    return "".join("\ufffd" if category(char) == "Cs" else char for char in text)


def _surely_misread(text: str, found: re.Match) -> bool:
    harmless = _AFTER_A_WORD if found[0][0] in "ÃÂ" else _AFTER_A_CAPITAL
    return found[0][1:].strip(harmless) != "" or not text[:found.start()][-1:].isalpha() and text[found.end():][:1].isalpha()


# -- Paths --------------------------------------------------------------------------------------------------------------

#: Windows' file names have no capitals beyond the first 65,536 characters, though Windows itself knows some there.
_ON_DISK = re.compile("[^\U00010000-\U0010ffff]+")


def path_bytes(path: str) -> bytes:
    """A path as it is kept. Nothing is brought into another form, for another way of writing é opens no file; a name that is no
    text comes back as it was (Windows: half a surrogate pair; Linux: any bytes)."""
    return os.fsencode(path)


def path_text(kept: bytes) -> str:
    """The path again, to open the file with. To show it or keep it as text, give it to ``mended``."""
    return os.fsdecode(kept)


def path_key(path: str) -> bytes:
    """Two paths with the same key are the same file. Python asks Windows itself which capitals are one (ß is not ss there, and
    é is not e), and on Linux every difference counts."""
    return os.fsencode(_ON_DISK.sub(lambda found: os.path.normcase(found[0]), path))


# -- Signs --------------------------------------------------------------------------------------------------------------

#: What belongs to the sign before it, at most 32 of them: more is no writing, and would leave a text that cannot be cut.
_SIGN = re.compile("(?:RN|rr?|pc?|L+k?V*T*|kV*T*|V+T*|.)(?:v[jz]*[wc]|ze|[mvjztf]){0,32}", re.DOTALL)
_LONGEST_SIGN = 100


def signs(text: str) -> list[str]:
    """What a reader sees as one sign each: a letter with its marks, a Korean syllable, a flag, a family. Close to Unicode's own
    rule (UAX 29) and never finer where it matters: a Thai or Lao vowel stays with its consonant as well."""
    return [text[found.start():found.end()] for found in _SIGN.finditer(text.translate(_KIND))]


def cut(text: str, most: int) -> str:
    """The beginning of a text, at most so many characters, with no sign cut in two. A first sign that is longer comes whole."""
    if len(text) <= most:
        return text
    end = 0
    for found in _SIGN.finditer(text[:most + _LONGEST_SIGN].translate(_KIND)):
        if end and found.end() > most:
            break
        end = found.end()
    return text[:end]
