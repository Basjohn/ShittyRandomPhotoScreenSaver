// A title bar of our own on a window that Windows knows as an ordinary one (ABI 104; the player's window,
// Docs/Architecture/Player_Window.md; measured first, Docs/Research/Player_Window_Probe_2027-01-02.md).
//
// The window is a frameless one of Qt's that was given Windows' real styles, so Windows lists, snaps, maximises and
// minimises it. With those styles Windows would draw its own frame and bar. A hook on the window answers the questions
// that decide it, in C++, because Windows asks them for every movement of the pointer and inside its own loops, where
// each answer of Python's would wait for the interpreter. Nothing here calls Python.
//
// - WM_NCCALCSIZE: the whole window is client area; maximised, what hangs over the work area is taken off.
// - WM_NCHITTEST: our edges and corners, HTMAXBUTTON over our maximise button (Windows hangs its snap choices on that
//   answer), client area everywhere else.
// - What follows from that answer: over the button Windows speaks of a part of the frame, so Qt hears neither the pointer
//   nor the press there, and Windows would draw its old button under the press and hold the thread until the release. The
//   button's item is told instead, from the event queue: its properties `over` and `held`, its signal `clicked`.
// - WM_SIZE: once Qt's plugin has put the new size into Qt's queue, the sizes waiting there are handed on at once, in
//   their order and nothing else with them. Otherwise a frame that was asked for before the change comes first, with the
//   scene laid out for the old size. (The whole queue, flushWindowSystemEvents, would bring an exposure with it and hold
//   Windows' sizing call for a whole frame; handing over the newest size alone would bring the older ones after it.)
//
// Every other message goes on untouched. The hook ends with the window, whoever ends first.
//
// The arithmetic stands apart from Windows and is built on every system: its tests need no window
// (tests/test_native_window_frame.py).
#pragma once

#include <QtCore/QString>
#include <QtCore/QtGlobal>

class QQuickItem;
class QWindow;

namespace srpss_core {

// Device pixels on the screen, right and bottom exclusive (Windows' RECT).
struct FrameRect
{
    int left = 0;
    int top = 0;
    int right = 0;
    int bottom = 0;
    bool empty() const { return right <= left || bottom <= top; }
};

// The edges of a monitor at which a taskbar hides itself.
enum HidingBar { HidesLeft = 1, HidesTop = 2, HidesRight = 4, HidesBottom = 8 };

// What lies under the pointer, in Windows' own numbers (HTCLIENT and so on).
enum class FrameHit { Client = 1, MaximiseButton = 9, Left = 10, Right = 11, Top = 12, TopLeft = 13, TopRight = 14,
                      Bottom = 15, BottomLeft = 16, BottomRight = 17 };

// The client area of the maximised `window`: its part of the work area. Where that is the whole monitor (no taskbar
// there, or one that hides itself), it is never the monitor exactly, which Windows may promote to a flip of its own and
// answer with black flashes (R-63): two pixels are left free at the edge where a taskbar hides, so that the pointer still
// reaches it; else the area keeps a little of what hangs over, past an edge nobody shares (rendering/quick/
// device_geometry.py compat_native_rect, the displays' own rule).
FrameRect maximisedClient(const FrameRect &window, const FrameRect &work, const FrameRect &monitor,
                          const FrameRect &desktop, int hidingBars, double ratio);

// `grip`: how far an edge reaches into the window; `corner`: how far along an edge its corner goes. `button` may be
// empty. A window that is not `sizable` (maximised, full screen) has no edges.
FrameHit frameHit(const FrameRect &client, const FrameRect &button, int grip, int corner, bool sizable, int x, int y);

// GUI thread, all of them. A handle is never given twice, and one whose window is gone answers false.
//
// The hook on `window`, whose native window exists and was not shown yet; `grip` and `corner` are logical. 0 with `error`
// where it cannot be had: on another system than Windows, without a native window, or when the window has one already.
qint64 attachWindowFrame(QWindow *window, double grip, double corner, QString *error);
// The item that is our maximise button (null: none). It lies in the window, and where it does is asked at every question.
bool setWindowFrameButton(qint64 handle, QQuickItem *button);
// Whether the edges size the window: off in full screen, of which Windows knows nothing.
bool setWindowFrameSizable(qint64 handle, bool sizable);
bool detachWindowFrame(qint64 handle);
int liveWindowFrames();

} // namespace srpss_core
