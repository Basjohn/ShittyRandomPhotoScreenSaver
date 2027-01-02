# The player's window

What the player shows itself in, in the SMP build and in the Dashboard's Full view: one class, a plain window like any
application's, with a title bar of our own. What it is for and what the operator asked: [Hosts,
"A visible window"](../Future_Work/ShittyMusicPlayer/Hosts.md#a-normal-window). Why it is built this way:
[measured](../Research/Player_Window_Probe_2027-01-02.md).

[~] Built, and opened by nothing yet: a plain window in the theme's surface colour with its bar. The Visualizer in it,
its panels and its look are [the pieces after this
one](../Future_Work/ShittyMusicPlayer/Hosts.md#the-first-window-in-pieces). The lead looks at it on a real screen with
`tools/player_window_probe.py player`.

| Part | Where |
| --- | --- |
| The window and its life | `smp/window/player_window.py`, its picture `smp/window/qml/PlayerShell.qml` |
| Its states, asked of the system | `smp/window/windows_states.py` over `top_level.py`; `qt_states.py` on Linux |
| Its places | `smp/window/place.py` |
| Its frame | the native core, below |
| How a window of ours comes up and ends | `ui/window_life.py`, shared with the Studio |
| The QML in a window of its own, and its engine | `ui/quick_shell.py`, shared with the Studio |
| Bar, buttons and edges | `ui/studio/qml/WindowFrame.qml`, shared with the Studio. It decides nothing: it draws what it is told and says what the hand asks for |

Nothing of `smp/` is loaded by what the Studio shares with it.

## It comes up once and whole

Shown cloaked, put into its state (maximised the first time in Full), and uncloaked with the second frame after the
first was drawn. If no frame comes for five seconds it is shown as it is: late, never invisible. Closed before that it
is never seen, and where it stood unseen is not kept.

## Its state is asked for, never remembered

`state()` is `minimised`, `maximised`, `full screen` or `normal`, and Windows is asked each time. Minimised is among
them because Qt goes on calling such a window exposed. What stands in it keeps its size then, while Windows has
237 x 39 pixels left of the window, so whoever draws into it hears `stateChanged` and rests.

**Full screen is an ordinary window on the displays' own rectangle** (`compat_native_rect`), never the monitor exactly
([R-63](../Historical_Bugs/R-63_Display1_Black_Flash_Fullscreen_Flip_Promotion.md)), with its styles kept. Windows knows
no such state, so the window is in it as long as it stands there. Each sign of a change asks for one look from the event
loop, and where it does not stand there any more:

| Why | What follows |
| --- | --- |
| Its monitor is another one, or has another size or scale | it covers that one |
| Win+Up | maximised, and the way back from there is its old place: Windows would bring the cover back |
| Win+Left, moved or sized from outside | an ordinary window where it was put, its edges size it again |
| Win+Down | in the taskbar, and back in full screen |

The maximise button and a double click on the bar lead from full screen to maximised. F11 goes in and out, Escape out.
In full screen the bar does not move the window.

## Its place

`ui.player_window` in the app's own settings, one record each for Small and Full: the monitor by the name every saved
layout uses (`get_screen_signature`), the rectangle from the corner of the work area in logical pixels, and the state.
It is the rectangle beneath a maximised or full-screen window too. A monitor that is gone: where the mouse is, whole in
the work area, as large as it was to the eye.

It is written when the window is left for another, when its state changes, when Small and Full change places and at its
end. Nothing tells us that a hand let go of the bar or an edge, and a clock of our own only for that is not worth it: a
program that is killed loses the last move.

## On Linux

[~] Not run on a Linux desktop. Frameless there too, one look everywhere, since GNOME gives no decorations on Wayland:
the bar asks the window manager to move it (`startSystemMove`), the edges to size it. The states are Qt's, each ordered
by its own slot from the event loop. Nothing can be cloaked, so it is shown in its state at its first frame. Wayland
tells nobody where a window stands, so there its size and state are kept and its place is the compositor's.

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
- A window without the hook has nothing of this: the Studio's, which has our own edges over no real styles, and the
  displays', which are never sized while they show.

**Pixels go with their ratio.** A card's place among the window's pixels is counted from what it read at its last
synchronisation. Taken to a monitor of another scale a window can keep its logical size, so the core compares the ratio
too (`CompositeItem::windowPixels`) and says nothing until the item has met the new pixels.

Held by `tests/test_native_window_frame.py`, the window itself by `tests/test_smp_desktop_hosts.py`.
