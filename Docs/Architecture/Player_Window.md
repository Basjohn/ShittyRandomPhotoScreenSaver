# The player's window

What the player shows itself in, in the SMP build and in the Dashboard's Full view: one class, a plain window like any
application's, with a title bar of our own. What it is for and what the operator asked: [Hosts,
"A visible window"](../Future_Work/ShittyMusicPlayer/Hosts.md#a-normal-window). Why it is built this way:
[measured](../Research/Player_Window_Probe_2027-01-02.md).

[~] Written so far: the frame (C++, not built yet) and what Windows is asked and told (`smp/window/top_level.py`). The
class itself, its life, its places and its title bar are [piece
4](../Future_Work/ShittyMusicPlayer/Hosts.md#the-first-window-in-pieces).

## The frame, answered in the core

The window is a frameless one of Qt's with Windows' real styles. What its client area is and what lies under the pointer
the native core says, in C++ (`native/core/src/window_frame.h`, ABI 104; `NativeCore.window_frame`). It calls no Python,
changes nothing else, and ends with the window, whoever ends first. Only a window that asks for it has it: nothing of
the Screensaver or the Dashboard does.

| Asked | Answered |
| --- | --- |
| Client area | The whole window. Maximised, its part of the work area |
| Maximised where the work area is the whole monitor | Never the monitor exactly ([R-63](../Historical_Bugs/R-63_Display1_Black_Flash_Fullscreen_Flip_Promotion.md)). A taskbar that hides itself keeps two pixels at its edge, or the pointer could not fetch it. Without one, the area reaches a little past an edge that no other monitor shares, by the displays' own rule |
| Under the pointer | Edges and corners, as far in as the title bar's file says, by the window's own scale; the maximise button; else client area |

**The maximise button is Windows'.** Its snap choices hang on that answer, and with it Windows keeps the pointer and the
press for itself. Left alone it would also draw its old button under the press and hold our thread until the release. So
the hook takes the press, and tells the button's item from the event queue: its properties `over` and `held`, its signal
`clicked`.

<a id="sizes-told-at-once"></a>**A new size is told at once.** Qt knows a new size as soon as Windows has set it, but
tells its scene from its event queue, and a frame that was asked for before the change can come first, laid out for the
old size. Measured with a step every 11 ms (2 January 2027, `display/player_window/20270102_sizes_told`): 99 of 200
frames. So after `WM_SIZE` the hook hands on the sizes that wait in Qt's queue, in their order and nothing else. None
was late then, each size is told once, and it costs 0.04 ms.

- Each is copied, taken out and then told: Qt deletes an event as it takes it out. And it is taken out first, because
  whoever hears of a size may set another, which would find the old one there again. A size set meanwhile is told by the
  same loop after the one before it; after sixteen the rest waits for Qt's own turn, so one who sizes the window every
  time holds nobody.

- The whole queue at once (`flushWindowSystemEvents`) also mends it, but an exposure waits there when a window has
  become smaller, and then Windows' sizing call is held for a whole frame: 13 ms.
- The newest size alone, handed over past the queue, is wrong: the older ones come after it, and the scene goes back and
  forth.
- In Windows' own loop of a drag none was late even without it: there Qt's queue comes before the next frame. It is our
  own changes that need it (full screen, back, a place restored) and whatever Python sizes.
- A window without the hook has nothing of this: the Studio's, and the displays', which are never sized while they show.

**Pixels go with their ratio.** A card's place among the window's pixels is counted from what it read at its last
synchronisation. Taken to a monitor of another scale a window can keep its logical size, so the core compares the ratio
too (`CompositeItem::windowPixels`) and says nothing until the item has met the new pixels.

Held by `tests/test_native_window_frame.py`.
