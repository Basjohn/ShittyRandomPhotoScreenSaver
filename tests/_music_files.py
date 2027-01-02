"""Music files of every format, made here byte by byte with nothing but Python: for tests that ask what is read of a file and what
it says of itself. They hold silence, and mostly nobody unpacks it. Each has a title, and where it is wished a cover in front of the
sound or behind it, as its format has them.

``FORMATS`` names every maker: ``make(title, cover, seconds)`` gives the file's bytes and how many frames it has."""
from __future__ import annotations

import base64
import struct
import zlib
from typing import Callable

RATE = 44100
_TURNED = bytes(int(f"{byte:08b}"[::-1], 2) for byte in range(256))


def png(size: int) -> bytes:
    """A picture by its first bytes, so many bytes long."""
    return (b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", 600, 600)).ljust(size, b"y")


# ------------------------------------------------------------------ tags


def id3(title: str, cover: bytes = b"") -> bytes:
    frames = b""
    for name, body in (("TIT2", b"\1\xff\xfe" + title.encode("utf-16-le")), ("APIC", cover and b"\0image/png\0\3\0" + cover)):
        frames += name.encode() + struct.pack(">I2x", len(body)) + body if body else b""
    return b"ID3\3\0\0" + bytes(len(frames) >> shift & 127 for shift in (21, 14, 7, 0)) + frames


def _ape_tag(title: str, cover: bytes) -> bytes:
    text = title.encode()
    items = struct.pack("<II", len(text), 0) + b"Title\0" + text
    if cover:
        items += struct.pack("<II", len(cover) + 10, 2) + b"Cover Art (Front)\0cover.png\0" + cover
    count = 2 if cover else 1
    head, foot = (b"APETAGEX" + struct.pack("<IIII8x", 2000, len(items) + 32, count, flags) for flags in (0xA0000000, 0x80000000))
    return head + items + foot


def _picture(cover: bytes) -> bytes:
    return struct.pack(">II9sIIIIII", 3, 9, b"image/png", 0, 600, 600, 24, 0, len(cover)) + cover


def _comments(title: str, cover: bytes = b"") -> bytes:
    texts = [b"TITLE=" + title.encode(), *([b"METADATA_BLOCK_PICTURE=" + base64.b64encode(_picture(cover))] if cover else [])]
    return struct.pack("<I4sI", 4, b"test", len(texts)) + b"".join(struct.pack("<I", len(text)) + text for text in texts)


# ------------------------------------------------------------------ files


def _wav(title: str, cover: bytes, seconds: float) -> tuple[bytes, int]:
    frames, tag = round(seconds * RATE), id3(title, cover)
    inside = b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 2, RATE, RATE * 4, 4, 16) + b"data" + struct.pack("<I", frames * 4) + bytes(frames * 4)
    inside += b"id3 " + struct.pack("<I", len(tag)) + tag + bytes(len(tag) % 2)
    return b"RIFF" + struct.pack("<I", len(inside)) + inside, frames


def _aiff(title: str, cover: bytes, seconds: float) -> tuple[bytes, int]:
    frames, tag = round(seconds * RATE), id3(title, cover)
    rate = struct.pack(">HQ", 16383 + 15, RATE << 48)                   # a number of 80 bits
    inside = b"AIFFCOMM" + struct.pack(">IHIH", 18, 2, frames, 16) + rate + b"SSND" + struct.pack(">I8x", frames * 4 + 8) + bytes(frames * 4)
    inside += b"ID3 " + struct.pack(">I", len(tag)) + tag + bytes(len(tag) % 2)
    return b"FORM" + struct.pack(">I", len(inside)) + inside, frames


def _sum(data: bytes, width: int, shape: int) -> int:
    value = 0
    for byte in data:
        value ^= byte << (width - 8)
        for _ in range(8):
            value = (value << 1 ^ (shape if value >> (width - 1) & 1 else 0)) & ((1 << width) - 1)
    return value


def _flac(title: str, cover: bytes, seconds: float) -> tuple[bytes, int]:
    """Every sample as it is: 1152 of them in a frame, in one channel."""
    count, song = round(seconds * RATE / 1152), b""
    for number in range(count):
        head = b"\xff\xf8\x39\x08" + chr(number).encode()
        frame = head + bytes([_sum(head, 8, 0x07)]) + b"\x02" + bytes(2304)
        ends = _sum(head + frame[len(head):len(head) + 2], 16, 0x8005)
        song += frame + struct.pack(">H", _past_zeros(ends, 2304))
    info = struct.pack(">HH6xQ16x", 1152, 1152, RATE << 44 | 15 << 36 | count * 1152)
    blocks = [(0, info), (4, _comments(title)), *([(6, _picture(cover))] if cover else []), (1, bytes(4000))]
    heads = b"".join(struct.pack(">I", (kind | (128 if kind == 1 else 0)) << 24 | len(body)) + body for kind, body in blocks)
    return b"fLaC" + heads + song, count * 1152


_ZEROS: dict[int, list[int]] = {}


def _past_zeros(value: int, zeros: int) -> int:
    """FLAC's sum goes on over so many zeros. It is linear, so each of its bits goes its own way."""
    if zeros not in _ZEROS:
        _ZEROS[zeros] = [_sum(struct.pack(">H", 1 << bit) + bytes(zeros - 2), 16, 0x8005) for bit in range(16)]
    after = 0
    for bit in range(16):
        after ^= _ZEROS[zeros][bit] if value >> bit & 1 else 0
    return after


def _mp3(title: str, cover: bytes, seconds: float, *, changing: bool, noted: bool) -> tuple[bytes, int]:
    """With an encoder's notes in the first frame or without. Only its heads are there: all else is zero, which is silence."""
    sizes = {0x90: 417, 0x50: 208, 0xE0: 1044}
    codes = [0x90, 0xE0, 0x50, 0x90, 0x50] if changing else [0x90]
    some = b"".join((b"\xff\xfb" + bytes([code]) + b"\x64").ljust(sizes[code], b"\0") for code in codes)
    times = round(seconds * RATE / 1152 / len(codes))
    count, song = times * len(codes), some * times
    if noted:
        notes = b"\xff\xfb\x90\x64" + bytes(32) + (b"Xing" if changing else b"Info") + struct.pack(">III", 3, count, len(song) + 417)
        song = notes.ljust(417, b"\0") + song
    return id3(title, cover) + song + b"TAG" + bytes(125), count * 1152


def _adts(title: str, cover: bytes, seconds: float) -> tuple[bytes, int]:
    """One channel, at 48 kHz."""
    packet = b"\0\0\0\7".ljust(200, b"\0")                                # its sound is over after four bytes
    size = 7 + len(packet)
    frame = bytes((0xFF, 0xF1, 0x4C, 0x40 | size >> 11, size >> 3 & 255, (size & 7) << 5 | 0x1F, 0xFC)) + packet
    count = round(seconds * 48000 / 1024)
    return id3(title, cover) + frame * count, count * 1024


def _box(kind: bytes, *inside: bytes) -> bytes:
    return struct.pack(">I", 8 + sum(map(len, inside))) + kind + b"".join(inside)


def _mp4(title: str, cover: bytes, seconds: float, *, lossless: bool, last: bool) -> tuple[bytes, int]:
    """The tables in front of the sound or, as most encoders leave them, behind it."""
    each, size = (4096, 900) if lossless else (1024, 200)
    count = round(seconds * 48000 / each)
    if lossless:
        setup, kind = _box(b"alac", bytes(4), struct.pack(">IBBBBBBH8xI", 4096, 0, 16, 40, 10, 14, 2, 255, 48000)), b"alac"
    else:
        config = b"\4\x12\x40\x15" + bytes(11) + b"\5\2\x11\x88"            # AAC-LC, 48 kHz, one channel
        config = config[:1] + bytes([len(config) - 2]) + config[2:]
        config = b"\0\0\0" + config + b"\6\1\2"
        setup, kind = _box(b"esds", bytes(4), b"\3" + bytes([len(config)]) + config), b"mp4a"
    channels = 2 if lossless else 1
    entry = _box(kind, struct.pack(">6xH8xHHIHxx", 1, channels, 16, 0, 48000), setup)
    packet = (b"\x20\0\0\0" if lossless else b"\0\0\0\7").ljust(size, b"\0")

    def movie(at: int) -> bytes:
        tables = _box(b"stbl", _box(b"stsd", struct.pack(">4xI", 1), entry), _box(b"stts", struct.pack(">4xIII", 1, count, each)),
                      _box(b"stsc", struct.pack(">4xIIII", 1, 1, count, 1)), _box(b"stsz", struct.pack(">8xI", count), struct.pack(">I", size) * count),
                      _box(b"stco", struct.pack(">4xII", 1, at)))
        media = _box(b"mdia", _box(b"mdhd", struct.pack(">12xII4x", 48000, count * each)), _box(b"hdlr", b"\0" * 8 + b"soun" + bytes(13)),
                     _box(b"minf", _box(b"smhd", bytes(8)), tables))
        items = _box(b"\xa9nam", _box(b"data", struct.pack(">I4x", 1), title.encode()))
        if cover:
            items += _box(b"covr", _box(b"data", struct.pack(">I4x", 14), cover))
        meta = _box(b"meta", bytes(4), _box(b"hdlr", b"\0" * 8 + b"mdir" + bytes(13)), _box(b"ilst", items))
        return _box(b"moov", _box(b"mvhd", struct.pack(">12xI84x", 48000)), _box(b"trak", media), _box(b"udta", meta))

    begins, sound = _box(b"ftyp", b"M4A \0\0\0\0"), _box(b"mdat", packet * count)
    if last:
        return begins + sound + movie(len(begins) + 8), count * each
    return begins + movie(len(begins) + len(movie(0)) + 8) + sound, count * each


def _page(lengths: bytes, body: bytes, *, flags: int, place: int, number: int) -> bytes:
    """A page of Ogg. Its sum runs through every byte from its highest bit on, zlib's from the lowest: so each byte is turned round."""
    page = b"OggS\0" + struct.pack("<BqIIIB", flags, place, 7, number, 0, len(lengths)) + lengths + body
    turned = zlib.crc32(page.translate(_TURNED), 0xFFFFFFFF) ^ 0xFFFFFFFF
    return page[:22] + turned.to_bytes(4, "big").translate(_TURNED) + page[26:]


def _lengths(packet: bytes) -> bytes:
    return b"\xff" * (len(packet) // 255) + bytes([len(packet) % 255])


def _pages(packet: bytes, number: int) -> list[bytes]:
    """One long packet on as many pages as it takes."""
    lengths, pages = _lengths(packet), []
    for first in range(0, len(lengths), 255):
        ends = first + 255 >= len(lengths)
        pages.append(_page(lengths[first:first + 255], packet[first * 255:(first + 255) * 255], flags=1 if first else 0, place=0 if ends else -1,
                           number=number + len(pages)))
    return pages


def _ogg(heads: list[bytes], packet: bytes, each: int, count: int, before: int) -> bytes:
    """What the codec needs on a page of its own first, then the words and the rest of that, then the sound, 20 packets on a page."""
    pages = [_page(_lengths(heads[0]), heads[0], flags=2, place=0, number=0)]
    for one in heads[1:]:
        pages += _pages(one, len(pages))
    for done in range(0, count, 20):
        some = min(20, count - done)
        pages.append(_page(_lengths(packet) * some, packet * some, flags=4 if done + some == count else 0, place=before + (done + some) * each, number=len(pages)))
    return b"".join(pages)


def _opus(title: str, cover: bytes, seconds: float) -> tuple[bytes, int]:
    count = round(seconds * 50)
    heads = [b"OpusHead" + struct.pack("<BBHIhB", 1, 2, 312, 48000, 0, 0), b"OpusTags" + _comments(title, cover)]
    return _ogg(heads, b"\xfc".ljust(200, b"\0"), 960, count, 0), count * 960 - 312


class _Bits:
    """Numbers of any width, their lowest bit first, as Vorbis writes them."""

    def __init__(self) -> None:
        self.value = self.count = 0

    def put(self, *pairs: tuple[int, int]) -> _Bits:
        for value, width in pairs:
            self.value |= value << self.count
            self.count += width
        return self

    def done(self) -> bytes:
        return self.value.to_bytes((self.count + 7) // 8, "little")


def _vorbis(title: str, cover: bytes, seconds: float) -> tuple[bytes, int]:
    """The smallest description there can be: one code book of two words, and every packet says that it is silent."""
    setup = _Bits().put((0, 8), (0x564342, 24), (1, 16), (2, 24), (0, 1), (0, 1), (0, 5), (0, 5), (0, 4))            # the code book
    setup.put((0, 6), (0, 16))                                                                                     # nothing, which has to be there
    setup.put((0, 6), (1, 16), (0, 5), (0, 2), (4, 4))                                                             # a floor that is flat
    setup.put((0, 6), (2, 16), (0, 24), (256, 24), (255, 24), (0, 6), (0, 8), (0, 3), (0, 1))                        # a residue of nothing
    setup.put((0, 6), (0, 16), (0, 1), (0, 1), (0, 2), (0, 8), (0, 8), (0, 8))                                      # which belongs to which
    setup.put((0, 6), (0, 1), (0, 16), (0, 16), (0, 8), (1, 1))                                                    # one mode, and the end
    heads = [b"\1vorbis" + struct.pack("<IBIiiiBB", 0, 2, RATE, 0, 0, 0, 0xAA, 1), b"\3vorbis" + _comments(title, cover) + b"\1", b"\5vorbis" + setup.done()]
    count = round(seconds * RATE / 512)
    return _ogg(heads, bytes(100), 512, count, -512), (count - 1) * 512


def _ape(title: str, cover: bytes, seconds: float) -> tuple[bytes, int]:
    each, size = 73728 * 4, 200_000
    count = max(2, round(seconds * RATE / each))
    table = struct.pack(f"<{count}I", *(52 + 24 + 4 * count + number * size for number in range(count)))
    head = b"MAC " + struct.pack("<HHIIIIIII16x", 3990, 0, 52, 24, len(table), 0, count * size, 0, 0)
    head += struct.pack("<HHIIIHHI", 2000, 32, each, each, count, 16, 2, RATE)                     # 32: it has no WAV file's head
    return head + table + bytes(count * size) + _ape_tag(title, cover), count * each


def _wavpack(title: str, cover: bytes, seconds: float) -> tuple[bytes, int]:
    """Nothing but zeros in a block are so many samples of silence, and its sum grows ninefold with each of them."""
    each, size = 22050, 30_000
    count = round(seconds * RATE / each)
    flags = 1 | 0x1800 | 9 << 23                                          # 16 bits, all channels in one block, 44100 Hz
    body = struct.pack("<BB12x", 5, 6) + b"\x8a" + (size // 2).to_bytes(3, "little") + bytes(size)
    song = b"".join(b"wvpk" + struct.pack("<IHBBIIIII", 24 + len(body), 0x410, 0, 0, count * each, number * each, each, flags, -pow(9, each, 2 ** 32) % 2 ** 32) + body
                    for number in range(count))
    return song + _ape_tag(title, cover), count * each


#: Each with the name of its file's end and of its codec, whether its length stands in it, and its maker.
FORMATS: dict[str, tuple[str, str, bool, Callable[[str, bytes, float], tuple[bytes, int]]]] = {
    "WAV": ("wav", "pcm", True, _wav),
    "AIFF": ("aiff", "pcm", True, _aiff),
    "FLAC": ("flac", "flac", True, _flac),
    "MP3 with notes, constant": ("mp3", "mp3", True, lambda *wish: _mp3(*wish, changing=False, noted=True)),
    "MP3 with notes, changing": ("mp3", "mp3", True, lambda *wish: _mp3(*wish, changing=True, noted=True)),
    "MP3 without notes, constant": ("mp3", "mp3", False, lambda *wish: _mp3(*wish, changing=False, noted=False)),
    "MP3 without notes, changing": ("mp3", "mp3", False, lambda *wish: _mp3(*wish, changing=True, noted=False)),
    "AAC in a file of its own": ("aac", "aac", False, _adts),
    "AAC in MP4, tables first": ("m4a", "aac", True, lambda *wish: _mp4(*wish, lossless=False, last=False)),
    "AAC in MP4, tables last": ("m4a", "aac", True, lambda *wish: _mp4(*wish, lossless=False, last=True)),
    "ALAC": ("m4a", "alac", True, lambda *wish: _mp4(*wish, lossless=True, last=True)),
    "Opus": ("opus", "opus", True, _opus),
    "Vorbis": ("ogg", "vorbis", True, _vorbis),
    "Monkey's Audio": ("ape", "ape", True, _ape),
    "WavPack": ("wv", "wavpack", True, _wavpack),
}
