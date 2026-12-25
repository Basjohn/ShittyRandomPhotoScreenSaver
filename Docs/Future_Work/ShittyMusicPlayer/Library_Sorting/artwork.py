"""Artwork helpers: how much detail does a picture really hold, are two covers the same, and who is this artist?

    python artwork.py detail PICTURE...           nominal size and the size that holds real detail
    python artwork.py artist "NAME" ["A SONG" SECONDS]   candidates; with a song, the one proven by it
    python artwork.py sheet OUT.png PICTURE...    contact sheet, the quickest way to spot a wrong face

Needs pillow, numpy and certifi. The lookups only send names. Check Deezer's terms before a product uses it.
"""
import io
import json
import os
import re
import ssl
import sys
import time
import urllib.parse
import urllib.request

import certifi
import numpy as np
from PIL import Image, ImageDraw

from names import key, primary, title_key

TLS = ssl.create_default_context(cafile=certifi.where())  # a fresh Windows misses roots that Python will not fetch
AGENT = {"User-Agent": "music-artwork/1.0"}


def real_size(image):
    """Shortest side that still holds detail. Shrinks and enlarges the picture back: if nothing is lost, it was padding."""
    image = image.convert("RGB")
    short = min(image.size)
    grey = np.asarray(image.convert("L"), "f4")
    for size in (300, 500, 700, 1000, 1200):
        if size >= short * 0.95:
            break
        small = image.resize([round(side * size / short) for side in image.size], Image.LANCZOS)
        back = np.asarray(small.resize(image.size, Image.BICUBIC).convert("L"), "f4")
        if np.percentile(np.abs(back - grey), 99.5) < 4:
            return size
    return short


def look(image):
    """256-bit fingerprint of a picture. Up to about 40 differing bits is the same cover at another size."""
    grey = np.asarray(image.convert("L").resize((17, 16)), "i2")
    return (grey[:, :-1] > grey[:, 1:]).ravel()


def same_picture(a, b):
    return int((look(a) != look(b)).sum()) <= 40


def is_blank(image):
    """Placeholder silhouettes and plain colours. Dark photos can trip it, so let a person see what it rejects."""
    return float(np.asarray(image.convert("RGB").resize((32, 32)), "f4").std()) < 14


def ask(path):
    """One Deezer question. Their limit is 50 in 5 seconds; code 4 means wait."""
    for attempt in range(5):
        request = urllib.request.Request("https://api.deezer.com/" + path, headers=AGENT)
        answer = json.load(urllib.request.urlopen(request, timeout=20, context=TLS))
        if answer.get("error", {}).get("code") != 4:
            return answer.get("data", [])
        time.sleep(2 + attempt)
    return []


def picture(url, size=1400):
    """Deezer serves any size up to 1900, enlarging small originals without saying so: always check real_size."""
    url = re.sub(r"\d+x\d+-000000-80", f"{size}x{size}-000000-90", url)
    data = urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=25, context=TLS).read()
    return Image.open(io.BytesIO(data))


def artist_by_song(artist, title, seconds):
    """The artist who has this very song: name, title, version and length must all agree. None beats a guess."""
    base = re.sub(r"[\(\[].*?[\)\]]", " ", title)
    # Plain words. The documented artist:"" track:"" form returns nothing for Bastille's "Pompeii" and many others.
    for hit in ask("search?limit=15&q=" + urllib.parse.quote(f"{artist} {base}")):
        name = hit["artist"]["name"]
        if key(artist) in (key(name), key(primary(name))) and title_key(hit["title"]) == title_key(title) \
                and abs(hit["duration"] - seconds) <= 12:
            return dict(name=name, id=hit["artist"]["id"], album=hit["album"]["title"],
                        photo=hit["artist"]["picture_xl"], cover=hit["album"]["cover_xl"])
    return None


def artists_by_name(artist):
    """Everyone with that name. More than one is common: this alone never proves who it is."""
    found = ask("search/artist?limit=8&q=" + urllib.parse.quote(artist))
    return [dict(name=x["name"], id=x["id"], fans=x["nb_fan"], photo=x["picture_xl"])
            for x in found if key(x["name"]) == key(artist)]


def sheet(paths, out, columns=12, cell=120):
    canvas = Image.new("RGB", (columns * cell, -(-len(paths) // columns) * (cell + 14)), "white")
    draw = ImageDraw.Draw(canvas)
    for i, path in enumerate(paths):
        x, y = i % columns * cell, i // columns * (cell + 14)
        canvas.paste(Image.open(path).convert("RGB").resize((cell, cell)), (x, y))
        label = os.path.basename(os.path.dirname(os.path.abspath(path)))
        draw.text((x + 2, y + cell + 1), label.encode("latin-1", "replace").decode("latin-1")[:20], fill="black")
    canvas.save(out)


if __name__ == "__main__":
    command, rest = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 2 else ("", [])
    if command == "detail":
        for path in rest:
            picture_file = Image.open(path)
            print(path, "nominal", min(picture_file.size), "real", real_size(picture_file))
    elif command == "artist":
        proven = artist_by_song(rest[0], rest[1], float(rest[2])) if len(rest) == 3 else None
        print(json.dumps(proven or artists_by_name(rest[0]), ensure_ascii=False, indent=1))
    elif command == "sheet":
        sheet(rest[1:], rest[0])
    else:
        sys.exit(__doc__)
