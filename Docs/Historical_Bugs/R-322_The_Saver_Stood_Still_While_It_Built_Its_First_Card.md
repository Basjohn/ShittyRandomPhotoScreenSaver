# R-322: The saver stood still while it built its first card (2027-01-02)

**Status:** fixed. The rule: `Docs/Guardrails.md`, "Pictures on a worker". Bar: `tests/test_pictures_on_workers.py`.

## What was seen

A start on Vulkan stopped for good. The console's last line was "Skipping display for screen 0", which belongs to the
step before; the lifecycle log's last line was the Media card's `retained_item_construct_begin`. In the same second the
RSS pass had its answer for a wallpaper. The next start fell back to OpenGL, because the Vulkan one had never shown a
frame. The backend has no part in it: the standstill comes before the first frame, and the stress run below stands
still on OpenGL too.

The same standstill was seen twice on 30 August 2026, then with a cover being decoded (`b29aa973f`, "H1"). That mend
kept the cards' own decodes away from the building of cards. The RSS pass starts before the displays, so it stayed.

## Cause

Two locks taken in opposite order.

- **The worker** calls `QImageReader` on a `QBuffer` made in Python. Qt takes the one lock of all its image formats and
  asks the device what it holds. PySide's device answers through Python, so the worker waits for Python.
- **The GUI thread** builds a card with `QQmlComponent.createWithInitialProperties`, which holds Python throughout. An
  image in the card makes Qt ask for the same image formats, so it waits for that lock.

Cards built in a loop beside one thread reading pictures this way stood still within seconds, every time. By file name
they never did: 46,000 headers and 3,700 whole decodes beside 1,700 and 1,800 cards.

The log of the stalled start holds no stacks, so that start is tied to this cause by its last lines, not by a dump;
about thirty hidden starts with the same flags did not hit it.

## Mend

- A wallpaper's size is read from the file it is being written to (`sources/rss/image_fetch.py`).
- A cover is written to a temporary file and read from there (`widgets/media_runtime.py`), 6 to 8 ms on the worker.
  `QImage.fromData` needs no file, but holds Python for the whole decode: 119 ms for a 9-megapixel cover, against 1 ms
  by file name.
