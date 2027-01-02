"""One table of names from every script, for whatever a name goes through: keys, search, sorting, tags, file names, the pipe,
lists, playlist files, the export (``Docs/Future_Work/ShittyMusicPlayer/Library_Store.md``, section 4).

It says what a listener expects and nothing of how it is done. ``NAMES`` are names as they stand in tags. ``same`` are other
spellings of that very name. ``other`` are names that look much like it and are not it: whoever types one must not be shown
the name. ``near`` are other names too, but whoever types one is rightly shown the name as well, for they are its beginning
or some of its words. ``reading`` is a sort tag. ``NO_TEXT`` are file names that are no text at all.
"""
from __future__ import annotations

import os
import unicodedata
from typing import NamedTuple


class Name(NamedTuple):
    script: str
    name: str
    same: tuple[str, ...] = ()
    other: tuple[str, ...] = ()
    near: tuple[str, ...] = ()
    reading: str = ""


NAMES = (
    # Latin, and what people do with it
    Name("Latin", "The Beatles", ("beatles", "THE BEATLES", "Beatles, The"), ("The Beetles",)),
    Name("Latin", "The The", (), ("Them",), ("The",)),
    Name("Latin", "AC/DC", ("AC-DC", "AC DC", "acdc"), ("DC/AC", "ABDC")),
    Name("Latin", "P!nk", ("Pink", "PINK", "P!NK"), ("Punk", "P nk")),
    Name("Latin", "Beyoncé", ("Beyonce", "BEYONCÉ", "Beyonce\u0301"), ("Beyond",)),
    Name("Latin", "Florence + The Machine", ("Florence & the Machine", "Florence and the Machine"), ("Florence The Machine Gun",)),
    Name("Latin", "t.A.T.u.", ("Tatu", "TATU"), ("Tattoo",)),
    Name("Latin", "A$AP Rocky", ("ASAP Rocky", "a$ap rocky"), ("A AP Rocky",)),
    Name("Latin", "$uicideboy$", ("suicideboys",), ("uicideboy",)),
    Name("Latin", "C+C Music Factory", ("C & C Music Factory", "C&C Music Factory"), ("CC Music Factory",)),
    Name("Latin", "C++", (), ("C#",), ("C", "C--")),
    Name("Latin", "Prelude in C# Minor", ("Prelude in C♯ minor",), ("Prelude in D# Minor",), ("Prelude in C Minor",)),
    Name("Latin", "R&B", ("R & B", "r and b"), ("RB",)),
    Name("Latin", "Guns N' Roses", ("Guns N’ Roses", "guns n roses", "Guns´n´Roses"), ("Guns N Posies",), ("Guns Roses",)),
    Name("Latin", "Rock'n'Roll Ain't Noise", ("Rock’n’Roll ain’t noise", "rocknroll aint noise"), ("Rocking Roll",), ("Rock Roll",)),
    Name("Latin", "(What’s the Story) Morning Glory?", ("Whats the story morning glory",), ("What a Story",), ("What the Story",)),
    Name("Latin", "*NSYNC", ("NSYNC", "'N Sync", "’n sync"), ("SYNC*N",)),
    Name("Latin", "1,000 Oceans", ("1000 Oceans",), ("100 Oceans",)),
    Name("Latin", "4:44", (), ("444", "4.44")),
    Name("Latin", "Symphony No. 1.5", ("symphony no 1.5",), ("Symphony No. 15",)),
    Name("Latin", "Ty Dolla $ign", ("ty dolla sign",), ("Ty Dolla Sing",), ("Ty Dolla",)),
    Name("Latin", "Hunter×Hunter", ("Hunter x Hunter",), ("Hunter y Hunter",), ("Hunter Hunter",)),
    Name("Latin", "Ｆｕｌｌ Ｗｉｄｔｈ ①", ("Full Width 1",), ("Full Width 2",)),
    Name("Latin", "𝓛𝓸𝓿𝓮", ("Love",), ("Live",)),
    Name("Latin", "Jay Z", ("JAY-Z", "jayz", "Jay–Z"), ("Jay X",)),
    Name("Latin", "HOMEMADE", ("Home Made", "home-made"), ("Homemaker",)),
    Name("Danish", "RØRY", ("Rory", "røry"), ("Rary",)),
    Name("Icelandic", "Ævi", ("Aevi", "ævi"), ("Avi", "Evi")),
    Name("Icelandic", "Sigur Rós", ("sigur ros", "Sigur Ro\u0301s"), ("Sigur Ras",)),
    Name("Icelandic", "Þórunn Antonía", ("Thorunn Antonia",), ("Porunn Antonia",)),
    Name("German", "Straße", ("Strasse", "STRASSE", "STRAẞE"), ("Strafe", "Strabe")),
    Name("German", "Die Ärzte", ("die arzte", "DIE A\u0308RZTE"), ("Die Ernte",)),
    Name("Polish", "Łąki Łan", ("Laki Lan", "ŁĄKI ŁAN"), ("Taki Tan",)),
    Name("Czech", "Čechomor", ("Cechomor",), ("Gechomor",)),
    Name("Turkish", "Işın Karaca", ("IŞIN KARACA", "isin karaca", "İşin Karaca"), ("Aşın Karaca",)),
    Name("Azerbaijani", "Əzizə Mustafazadə", ("Ezize Mustafazade", "ƏZİZƏ MUSTAFAZADƏ"), ("Aziza Mustafa Zadeh",)),
    Name("Hawaiian", "Hawaiʻi Aloha", ("Hawai'i Aloha", "Hawaii Aloha"), ("Hawaiki Aloha",), ("Hawai Aloha",)),
    Name("Vietnamese", "Tiếng Việt", ("tieng viet", "TIẾNG VIỆT", unicodedata.normalize("NFD", "Tiếng Việt")), ("Tiếng Vịt",)),
    Name("Vietnamese", "Đen Vâu", ("Den Vau",), ("Ben Vau",)),
    # Europe's other alphabets
    Name("Greek", "Ελλάδα Άνοιξη", ("ΕΛΛΑΔΑ ΑΝΟΙΞΗ", "ελλαδα ανοιξη"), ("Ελλάδι",)),
    Name("Greek", "Μάνος", ("ΜΑΝΟΣ", "μανος"), ("Μάνοσα",)),
    Name("Cyrillic", "Подмосковные вечера", ("ПОДМОСКОВНЫЕ ВЕЧЕРА",), ("Подмосковные вечере",)),
    Name("Cyrillic", "Йога", ("ЙОГА", "И\u0306ога"), ("Иога",)),
    Name("Cyrillic", "Ёлка", ("Елка", "ЁЛКА", "ёлка"), ("Юлка", "Elka")),
    Name("Ukrainian", "Їжак", ("їжак",), ("Іжак", "Ижак")),
    Name("Serbian", "Ђорђе", ("ЂОРЂЕ",), ("Дорде", "Ћорће")),
    Name("Georgian", "სიმღერა", ("ᲡᲘᲛᲦᲔᲠᲐ",), ("სიმღერი",)),
    Name("Armenian", "Երգ", ("ԵՐԳ", "երգ"), ("Երկ",)),
    # from right to left
    Name("Hebrew", "שָׁלוֹם", ("שלום",), ("שלוס", "שולם")),
    Name("Hebrew", "שיר השירים", ("שִׁיר הַשִּׁירִים",), ("שר השירים",)),
    Name("Arabic", "مُحَمَّد عبده", ("محمد عبده", "محمّد عبده"), ("محمود عبده",)),
    Name("Arabic", "أغنية", ("اغنية", "أُغْنِيَة", "اغنيه"), ("أغنيات",)),
    Name("Persian", "گوگوش ترانه‌ها", ("گوگوش ترانه ها", "گوگوش ترانهها"), ("كوكوش ترانه‌ها",)),
    Name("Persian", "پری", (), ("بری",)),
    Name("Urdu", "نصرت فتح علی خان", ("نصرت فتح علي خان",), ("نصرت فتح على خانم",), ("نصرت فتح خان",)),
    Name("Syriac", "ܫܠܡܐ", ("ܫܠܵܡܵܐ",), ("ܫܡܠܐ",)),
    # Africa
    Name("Ethiopic", "ዘፈን", (), ("ዘፋን",)),
    Name("N'Ko", "ߒߞߏ", (), ("ߒߞߊ",)),
    Name("Adlam", "𞤀𞤁𞤂𞤃", ("𞤢𞤣𞤤𞤥",), ("𞤀𞤁𞤃𞤂",)),
    Name("Tifinagh", "ⵜⵉⵏⴰⵔⵉⵡⵉⵏ", (), ("ⵜⵏⵔⵡⵏ",)),
    # India and around
    Name("Devanagari", "हिन्दी गीत", (), ("हिन्दी गत", "हन्दी गीत")),
    Name("Devanagari", "ज़िंदगी", ("जिंदगी", "ज़िँदगी"), ("जंदगी",)),
    Name("Tamil", "தமிழ் பாடல்", (), ("தமிழ பாடல்", "தமழ் பாடல்")),
    Name("Bengali", "আমার সোনার বাংলা", (), ("আমর সোনার বাংলা",)),
    Name("Bengali", "ড়", ("\u09a1\u09bc",), ("ঢ়",), ("ড",)),
    Name("Gujarati", "ગુજરાતી ગીત", (), ("ગજરાતી ગીત",)),
    Name("Kannada", "ಕನ್ನಡ ಹಾಡು", (), ("ಕನಡ ಹಾಡು",)),
    Name("Telugu", "పాట", (), ("పట",)),
    Name("Malayalam", "മലയാളം", (), ("മലയളം",)),
    Name("Gurmukhi", "ਪੰਜਾਬੀ", (), ("ਪੰਜਬੀ",)),
    Name("Sinhala", "ශ්‍රී ලංකා", ("ශ්රී ලංකා",), ("ශ්‍රි ලංකා",)),
    Name("Tibetan", "བོད་གཞས", (), ("བད་གཞས",)),
    # no spaces between words
    Name("Thai", "เพลงรัก", (), ("เพลงรก", "เพลงรุก")),
    Name("Thai", "น้ำตา", ("น\u0e49\u0e4d\u0e32ตา",), ("นำตา", "น้าตา")),
    Name("Lao", "ເພງຮັກ", (), ("ເພງຮກ",)),
    Name("Khmer", "ចម្រៀងខ្មែរ", (), ("ចរៀងខែរ",)),
    Name("Burmese", "သီချင်းမြန်မာ", (), ("သချငးမနမ",)),
    # East Asia
    Name("Japanese", "星の夜空へ", ("星ノ夜空ヘ",), ("星の空夜へ",), reading="ほしのよぞらへ"),
    Name("Japanese", "夜空", (), ("空夜", "夜明"), reading="よぞら"),
    Name("Japanese", "中島美嘉", (), ("中島美雪",), reading="Nakashima, Mika"),
    Name("Kana", "ガラス", ("がらす", "ｶﾞﾗｽ", "カ\u3099ラス", "カ゛ラス"), ("カラス", "ガラヌ")),
    Name("Kana", "ラーメン", ("らーめん", "ﾗｰﾒﾝ"), ("ラメン", "ラ一メン")),
    Name("Kana", "キャノン", ("きゃのん",), ("キヤノン",)),
    Name("Kana", "カルタ", ("かるた",), ("力ルタ", "カルダ")),
    Name("Kana", "ザ・ブルーハーツ", ("ザ ブルーハーツ", "ザブルーハーツ"), ("ザ・ブルーハート",)),
    Name("Japanese", "HINOIチーム", ("hinoi ちーむ",), ("HINOIテーム",)),
    Name("Japanese", "𠮷野家", (), ("吉野家",)),
    Name("Japanese", "佐々木 葛\U000e0100", ("佐々木葛",), ("佐木 葛",)),
    Name("Chinese", "鄧麗君", (), ("君麗鄧",), ("鄧麗",)),
    Name("Chinese", "愛", (), ("爱", "受")),
    Name("Bopomofo", "ㄅㄆㄇ", (), ("ㄅㄇㄆ",)),
    Name("Korean", "사랑 노래", (unicodedata.normalize("NFD", "사랑 노래"), "사랑노래"), ("시랑 노래", "사람 노래")),
    Name("Korean", "닭과 의자", ("닭과의자",), ("달과 의자",)),
    Name("Korean", "ㅋㅋㅋ 노래", (), ("ㅋㅎㅋ 노래",)),
    Name("Canadian syllabics", "ᓄᓇᕗᑦ ᙭", (), ("ᓄᓇᕗᑕ",)),
    Name("Cherokee", "ᏣᎳᎩ", ("ꮳꮃꭹ",), ("ᏣᎳᎨ",)),
    Name("Mongolian", "ᠮᠣᠩᠭᠣᠯ", (), ("ᠮᠣᠩᠭᠣᠨ",)),
    # signs
    Name("Signs", "!!!", (), ("???", "!?!")),
    Name("Signs", "?", ("？",), ("!",)),
    Name("Signs", "...", ("…",), ("—",)),
    Name("Signs", "÷", (), ("×", "+")),
    Name("Signs", "+", ("＋",), ("÷", "And")),
    Name("Signs", "98°", (), ("89°",)),
    Name("Signs", "¿Dónde Está?", ("donde esta",), ("¿Dónde Estás Tú?",)),
    Name("Emoji", "❤️ love", ("❤ LOVE",), ("💔 love",)),
    Name("Emoji", "👩‍🚀", ("👩🏽‍🚀",), ("🚀", "👨‍🚀")),
    Name("Emoji", "🇯🇵", (), ("🇰🇷", "🇵🇯")),
    Name("Emoji", "🏴󠁧󠁢󠁥󠁮󠁧󠁿", (), ("🏴󠁧󠁢󠁳󠁣󠁴󠁿",)),
    Name("Emoji", "👨‍👩‍👧‍👦 family", (), ("👨‍👩‍👦 family",)),
    Name("Emoji", "1️⃣ song", ("1 song",), ("2️⃣ song",)),
    Name("Emoji", "🫨🪉", (), ("🫨🪊",)),                            # of Unicode 15 and 16: newer than SQLite's own table
)

#: File names that are no text, as Python gives them: bytes that are no UTF-8 (Linux allows them), and half of a surrogate pair,
#: which only Windows does.
NO_TEXT = ("Bj\udcf6rk - J\udcf3ga.mp3",) + (("lone \ud83d half.flac", "two \udc00\ud800 wrong way.mp3") if os.name == "nt" else ())
