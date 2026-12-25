"""Match artist and song names the way a person would. Standard library only."""
import json
import os
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
# Names that contain a separator but are one act.
WHOLE = ("Oh, Weatherly", "Artist Vs Poet", "Tyler, The Creator", "Earth, Wind & Fire")
FEAT = re.compile(r"\s*[\(\[]?\b(?:feat|ft|featuring|f/|starring|with special guest)\b\.?.*$", re.I)
# Words that make two recordings with the same title different songs.
MARKERS = re.compile(
    r"\b(live|remix|rmx|mix|acoustic|instrumental|demo|karaoke|piano|orchestr\w*|unplugged|reprise|sped|slowed|"
    r"tv size|tv|off vocal|a ?cappella|stripped|interlude|skit|intro|outro|cover|dub|part|pt|session\w*|english|"
    r"spanish|japanese|chinese|ballad|club|extended|rework\w*|reimagined|alternate|symphonic|re-?recorded|"
    r"taylor.?s version|from the vault|\d{4})\b", re.I)


def fix_mojibake(text):
    """UTF-8 that was once read as Windows-1252 ("BeyoncÃ©") turns back into itself; anything else is returned as is."""
    try:
        return text.encode("cp1252").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text


def key(name):
    """Comparison key: capitals, accents, punctuation, spaces, a leading "The", & / + / and, and P!nk's "!" do not count.

    Japanese voicing marks are kept, because dropping them changes the word.
    """
    name = name.replace("Ø", "O").replace("ø", "o").replace("ß", "ss")
    if re.search(r"\w!\w", name):
        name = name.replace("!", "i")
    name = unicodedata.normalize("NFD", unicodedata.normalize("NFKC", name))
    name = "".join(c for c in name if not (unicodedata.combining(c) and ord(c) < 0x400))
    name = unicodedata.normalize("NFC", name).casefold()
    name = name.replace("&", " and ").replace("+", " and ").replace("$", "s")
    return re.sub(r"[\W_]+", "", re.sub(r"^the\s+", "", name))


def primary(artist):
    """The act a song is filed under: the first artist, without guests. "&" is never split (Florence & The Machine)."""
    artist = re.sub(r"\s+", " ", fix_mojibake(artist)).strip(" \x00")
    for whole in WHOLE:
        if artist.lower().startswith(whole.lower()):
            return whole
    artist = FEAT.sub("", artist).strip(" -,;(") or artist
    return re.split(r"\s*(?:, | / |;|\x00)\s*", artist)[0].strip()


def title_key(title):
    """(base title, version markers). Two songs may be the same only when both parts are equal."""
    markers = tuple(sorted({re.sub(r"\W", "", m.lower()) for m in MARKERS.findall(title)}))
    base = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", title)
    base = re.sub(r"\b(feat|ft|featuring)\b.*", "", base, flags=re.I)
    base = re.sub(r"\s-\s.*(version|remaster|edit|mix|live|single).*$", "", base, flags=re.I)
    return key(base) or key(title), markers


def load_aliases(path=os.path.join(HERE, "artist_aliases.json")):
    """{key of any spelling: canonical name}. Covers what no rule can: 2Pac/Tupac, name order, Japanese script."""
    table = {}
    with open(path, encoding="utf-8") as handle:
        for canonical, spellings in json.load(handle).items():
            for spelling in (canonical, *spellings):
                table[key(spelling)] = canonical
    return table


if __name__ == "__main__":
    for a, b in (("The Beatles", "beatles"), ("AC/DC", "AC-DC"), ("P!nk", "Pink"), ("Beyoncé", "Beyonce"),
                 ("Florence + The Machine", "Florence & the Machine"), ("RØRY", "Rory"), ("t.A.T.u.", "Tatu")):
        assert key(a) == key(b), (a, b, key(a), key(b))
    assert key("ガ") != key("カ")
    assert primary("Skylar Grey, Big Sean") == "Skylar Grey"
    assert primary("Oh, Weatherly") == "Oh, Weatherly"
    assert primary("m-flo feat. Crystal Kay") == "m-flo"
    assert title_key("Matcha Tea") != title_key("Matcha Tea - Remix")
    assert title_key("Airplanes") == title_key("Airplanes (feat. Hayley Williams)")
    assert fix_mojibake("BeyoncÃ©") == "Beyoncé"
    aliases = load_aliases()
    assert aliases[key("Tupac")] == "2Pac" and aliases[key("Utada Hikaru")] == "Hikaru Utada"
    print("names: all checks passed,", len(aliases), "spellings known")
