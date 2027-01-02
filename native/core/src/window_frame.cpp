// A title bar of our own on a window that Windows knows as an ordinary one: window_frame.h has the contract.
#include "window_frame.h"

#include <QtCore/QHash>
#include <QtCore/QPointer>
#include <QtCore/QRectF>
#include <QtGui/QWindow>
#include <QtQuick/QQuickItem>
#include <QtQuick/QQuickWindow>

#include <cmath>
#include <memory>
#include <utility>

#ifdef Q_OS_WIN
#include <QtCore/QCoreApplication>
#include <QtCore/QMetaObject>
#include <QtCore/QScopeGuard>
// Qt's own queue of window events (Qt6::GuiPrivate, pinned to PySide6's exact Qt like every QRhi header here).
#include <QtGui/private/qguiapplication_p.h>
#include <QtGui/private/qwindowsysteminterface_p.h>

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <windowsx.h>
#include <commctrl.h>
#include <shellapi.h>
#pragma comment(lib, "comctl32.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "user32.lib")
#endif

namespace srpss_core {

namespace {

constexpr int kRoomForAHidingBar = 2;

// The smallest step past an edge after which the length is a whole number of logical pixels; otherwise Qt Quick stretches
// the scene along it (R-192). One where no small step makes it whole.
int wholeOverhang(int length, double ratio)
{
    if (!(ratio > 0.0))
        return 1;
    const int most = 4 * int(std::ceil(ratio));
    for (int step = 1; step <= most; ++step) {
        const double logical = (length + step) / ratio;
        if (std::abs(logical - std::round(logical)) < 1e-6)
            return step;
    }
    return 1;
}

} // namespace

FrameRect maximisedClient(const FrameRect &window, const FrameRect &work, const FrameRect &monitor,
                          const FrameRect &desktop, int hidingBars, double ratio)
{
    FrameRect client { qMax(window.left, work.left), qMax(window.top, work.top), qMin(window.right, work.right),
                       qMin(window.bottom, work.bottom) };
    if (client.empty())
        return window; // on no monitor at all: Windows' own rectangle, whole
    if (client.left != monitor.left || client.top != monitor.top || client.right != monitor.right
        || client.bottom != monitor.bottom)
        return client;
    if (hidingBars) {
        client.left += hidingBars & HidesLeft ? kRoomForAHidingBar : 0;
        client.top += hidingBars & HidesTop ? kRoomForAHidingBar : 0;
        client.right -= hidingBars & HidesRight ? kRoomForAHidingBar : 0;
        client.bottom -= hidingBars & HidesBottom ? kRoomForAHidingBar : 0;
        return client;
    }
    const int down = wholeOverhang(monitor.bottom - monitor.top, ratio);
    const int across = wholeOverhang(monitor.right - monitor.left, ratio);
    if (monitor.top <= desktop.top && window.top < monitor.top)
        client.top = qMax(window.top, monitor.top - down);
    else if (monitor.bottom >= desktop.bottom && window.bottom > monitor.bottom)
        client.bottom = qMin(window.bottom, monitor.bottom + down);
    else if (monitor.left <= desktop.left && window.left < monitor.left)
        client.left = qMax(window.left, monitor.left - across);
    else if (monitor.right >= desktop.right && window.right > monitor.right)
        client.right = qMin(window.right, monitor.right + across);
    else
        client.top = monitor.top - down; // neighbours on all four sides: R-63's own way out
    return client;
}

FrameHit frameHit(const FrameRect &client, const FrameRect &button, int grip, int corner, bool sizable, int x, int y)
{
    if (sizable) {
        const bool left = x < client.left + grip;
        const bool right = x >= client.right - grip;
        const bool top = y < client.top + grip;
        const bool bottom = y >= client.bottom - grip;
        const bool nearLeft = x < client.left + corner;
        const bool nearRight = x >= client.right - corner;
        const bool nearTop = y < client.top + corner;
        const bool nearBottom = y >= client.bottom - corner;
        if ((top && nearLeft) || (left && nearTop))
            return FrameHit::TopLeft;
        if ((top && nearRight) || (right && nearTop))
            return FrameHit::TopRight;
        if ((bottom && nearLeft) || (left && nearBottom))
            return FrameHit::BottomLeft;
        if ((bottom && nearRight) || (right && nearBottom))
            return FrameHit::BottomRight;
        if (left)
            return FrameHit::Left;
        if (right)
            return FrameHit::Right;
        if (top)
            return FrameHit::Top;
        if (bottom)
            return FrameHit::Bottom;
    }
    if (!button.empty() && x >= button.left && x < button.right && y >= button.top && y < button.bottom)
        return FrameHit::MaximiseButton;
    return FrameHit::Client;
}

#ifdef Q_OS_WIN

namespace {

constexpr UINT_PTR kSubclass = 0x53525046; // "SRPF": ours among the hooks of one window

struct Frame
{
    HWND hwnd = nullptr;
    QPointer<QWindow> window;
    QPointer<QQuickItem> button;
    double grip = 0.0;
    double corner = 0.0;
    bool sizable = true;
    bool over = false; // the pointer is on our maximise button
    bool held = false; // and the left button went down there
};

struct Frames
{
    qint64 next = 1;
    QHash<qint64, std::shared_ptr<Frame>> live;
};

Frames &frames()
{
    static Frames &all = *new Frames;
    return all;
}

std::shared_ptr<Frame> frameOf(HWND hwnd)
{
    for (const std::shared_ptr<Frame> &frame : std::as_const(frames().live)) {
        if (frame->hwnd == hwnd)
            return frame;
    }
    return {};
}

FrameRect frameRect(const RECT &rect)
{
    return { int(rect.left), int(rect.top), int(rect.right), int(rect.bottom) };
}

FrameRect clientOnScreen(HWND hwnd)
{
    RECT client = {};
    POINT corner = {};
    GetClientRect(hwnd, &client);
    ClientToScreen(hwnd, &corner);
    return { int(corner.x), int(corner.y), int(corner.x + client.right), int(corner.y + client.bottom) };
}

double scaleOf(HWND hwnd)
{
    const UINT dpi = GetDpiForWindow(hwnd);
    return dpi ? double(dpi) / 96.0 : 1.0;
}

// Asked only where a maximised window would cover its whole monitor: the question goes to the shell.
int hidingBars(const RECT &monitor)
{
    constexpr struct { UINT edge; int bar; } edges[] = { { ABE_LEFT, HidesLeft }, { ABE_TOP, HidesTop },
                                                         { ABE_RIGHT, HidesRight }, { ABE_BOTTOM, HidesBottom } };
    int found = 0;
    for (const auto &[edge, bar] : edges) {
        APPBARDATA data = {};
        data.cbSize = sizeof(data);
        data.uEdge = edge;
        data.rc = monitor;
        if (SHAppBarMessage(ABM_GETAUTOHIDEBAREX, &data))
            found |= bar;
    }
    return found;
}

void maximise(const Frame &frame, RECT *rect)
{
    MONITORINFO info = {};
    info.cbSize = sizeof(info);
    if (!GetMonitorInfoW(MonitorFromRect(rect, MONITOR_DEFAULTTONEAREST), &info))
        return;
    const int left = GetSystemMetrics(SM_XVIRTUALSCREEN);
    const int top = GetSystemMetrics(SM_YVIRTUALSCREEN);
    const FrameRect desktop { left, top, left + GetSystemMetrics(SM_CXVIRTUALSCREEN),
                              top + GetSystemMetrics(SM_CYVIRTUALSCREEN) };
    const int bars = EqualRect(&info.rcWork, &info.rcMonitor) ? hidingBars(info.rcMonitor) : 0;
    const FrameRect client = maximisedClient(frameRect(*rect), frameRect(info.rcWork), frameRect(info.rcMonitor), desktop,
                                             bars, scaleOf(frame.hwnd));
    *rect = { client.left, client.top, client.right, client.bottom };
}

FrameRect buttonOnScreen(const Frame &frame, const FrameRect &client)
{
    QQuickItem *button = frame.button.data();
    QWindow *window = frame.window.data();
    if (!button || !window || !button->isVisible() || !button->isEnabled() || button->window() != window)
        return {};
    const QRectF place = button->mapRectToScene(QRectF(0.0, 0.0, button->width(), button->height()));
    const double ratio = window->devicePixelRatio();
    return { client.left + int(std::floor(place.left() * ratio)), client.top + int(std::floor(place.top() * ratio)),
             client.left + int(std::ceil(place.right() * ratio)), client.top + int(std::ceil(place.bottom() * ratio)) };
}

LRESULT hitAt(const Frame &frame, LPARAM where)
{
    const FrameRect client = clientOnScreen(frame.hwnd);
    const double scale = scaleOf(frame.hwnd);
    return LRESULT(frameHit(client, buttonOnScreen(frame, client), int(std::lround(frame.grip * scale)),
                            int(std::lround(frame.corner * scale)), frame.sizable && !IsZoomed(frame.hwnd),
                            GET_X_LPARAM(where), GET_Y_LPARAM(where)));
}

// The item hears it from the event queue: its bindings may be Python's, and none of that runs inside a message.
void pointerAt(Frame *frame, bool over, bool held)
{
    if (frame->over == over && frame->held == held)
        return;
    if (over && !frame->over) { // or Windows never says that the pointer has left
        TRACKMOUSEEVENT leave = {};
        leave.cbSize = sizeof(leave);
        leave.dwFlags = TME_LEAVE | TME_NONCLIENT;
        leave.hwndTrack = frame->hwnd;
        TrackMouseEvent(&leave);
    }
    frame->over = over;
    frame->held = held;
    if (QQuickItem *button = frame->button.data()) {
        QMetaObject::invokeMethod(button, [button, over, held]() {
            button->setProperty("over", over);
            button->setProperty("held", held);
        }, Qt::QueuedConnection);
    }
}

// Ours, and not Windows' old way with a button of its own frame.
bool onTheButton(Frame *frame, UINT message, WPARAM where)
{
    const bool there = where == HTMAXBUTTON && !frame->button.isNull();
    switch (message) {
    case WM_NCMOUSEMOVE:
        pointerAt(frame, there, there && frame->held);
        return false; // Windows hears of the movement: its snap choices wait for the pointer to rest here
    case WM_NCLBUTTONDOWN:
    case WM_NCLBUTTONDBLCLK:
        if (!there)
            return false;
        pointerAt(frame, true, true);
        return true;
    case WM_NCLBUTTONUP:
        if (!there)
            return false;
        if (frame->held)
            QMetaObject::invokeMethod(frame->button.data(), "clicked", Qt::QueuedConnection);
        pointerAt(frame, true, false);
        return true;
    default: // WM_NCMOUSELEAVE, and the pointer over the client area
        pointerAt(frame, false, false);
        return false;
    }
}

// Whoever hears of a size may size the window again. That one is queued behind and told by the same loop, never from
// inside the telling; and where it happens every time, the loop ends and leaves the rest to Qt's own turn.
constexpr int kSizesAtOnce = 16;
bool g_telling = false;

void tellSizes()
{
    using Waiting = QWindowSystemInterfacePrivate;
    if (g_telling)
        return;
    g_telling = true;
    const auto told = qScopeGuard([]() { g_telling = false; });
    for (int count = 0; count < kSizesAtOnce; ++count) {
        Waiting::WindowSystemEvent *waiting = Waiting::peekWindowSystemEvent(Waiting::GeometryChange);
        if (!waiting)
            return;
        // A copy: removeWindowSystemEvent deletes what it takes out of the queue (WindowSystemEventList::remove). And out
        // it goes before it is told, or a size set meanwhile would find this one there again.
        Waiting::GeometryChangeEvent size(*static_cast<const Waiting::GeometryChangeEvent *>(waiting));
        Waiting::removeWindowSystemEvent(waiting);
        QGuiApplicationPrivate::processWindowSystemEvent(&size);
    }
}

LRESULT CALLBACK answer(HWND hwnd, UINT message, WPARAM wparam, LPARAM lparam, UINT_PTR, DWORD_PTR)
{
    // Held for the whole message: what Qt does in it may end the hook or the window.
    const std::shared_ptr<Frame> frame = frameOf(hwnd);
    if (!frame)
        return DefSubclassProc(hwnd, message, wparam, lparam);
    switch (message) {
    case WM_NCCALCSIZE:
        if (!wparam)
            break;
        if (IsZoomed(hwnd))
            maximise(*frame, reinterpret_cast<RECT *>(lparam));
        return 0;
    case WM_NCHITTEST:
        return hitAt(*frame, lparam);
    case WM_NCMOUSEMOVE:
    case WM_NCLBUTTONDOWN:
    case WM_NCLBUTTONDBLCLK:
    case WM_NCLBUTTONUP:
    case WM_NCMOUSELEAVE:
    case WM_MOUSEMOVE:
        if (onTheButton(frame.get(), message, wparam))
            return 0;
        break;
    case WM_SIZE: {
        const LRESULT said = DefSubclassProc(hwnd, message, wparam, lparam);
        // Not while it is made or taken down: then no frame can come first.
        if (!frame->window.isNull() && frame->window->isVisible() && !QCoreApplication::closingDown())
            tellSizes();
        return said;
    }
    case WM_NCDESTROY:
        RemoveWindowSubclass(hwnd, answer, kSubclass);
        for (auto entry = frames().live.begin(); entry != frames().live.end(); ++entry) {
            if (entry.value()->hwnd == hwnd) {
                frames().live.erase(entry);
                break;
            }
        }
        break;
    default:
        break;
    }
    return DefSubclassProc(hwnd, message, wparam, lparam);
}

} // namespace

qint64 attachWindowFrame(QWindow *window, double grip, double corner, QString *error)
{
    if (!window || !window->handle()) {
        *error = QStringLiteral("the window has no native window yet: ask for its winId() first");
        return 0;
    }
    const HWND hwnd = reinterpret_cast<HWND>(window->winId());
    if (frameOf(hwnd)) {
        *error = QStringLiteral("the window has its frame already");
        return 0;
    }
    const auto frame = std::make_shared<Frame>();
    frame->hwnd = hwnd;
    frame->window = window;
    frame->grip = grip;
    frame->corner = corner;
    const qint64 handle = frames().next++;
    frames().live.insert(handle, frame);
    if (!SetWindowSubclass(hwnd, answer, kSubclass, 0)) {
        frames().live.remove(handle);
        *error = QStringLiteral("Windows took no hook on the window");
        return 0;
    }
    return handle;
}

bool setWindowFrameButton(qint64 handle, QQuickItem *button)
{
    const std::shared_ptr<Frame> frame = frames().live.value(handle);
    if (!frame)
        return false;
    if (frame->button.data() != button) {
        pointerAt(frame.get(), false, false);
        frame->button = button;
    }
    return true;
}

bool setWindowFrameSizable(qint64 handle, bool sizable)
{
    const std::shared_ptr<Frame> frame = frames().live.value(handle);
    if (frame)
        frame->sizable = sizable;
    return bool(frame);
}

bool detachWindowFrame(qint64 handle)
{
    const std::shared_ptr<Frame> frame = frames().live.take(handle);
    if (!frame)
        return false;
    pointerAt(frame.get(), false, false);
    RemoveWindowSubclass(frame->hwnd, answer, kSubclass);
    return true;
}

int liveWindowFrames()
{
    return int(frames().live.size());
}

#else

qint64 attachWindowFrame(QWindow *, double, double, QString *error)
{
    *error = QStringLiteral("only a window of Windows' has such a frame: elsewhere the compositor moves and sizes it");
    return 0;
}

bool setWindowFrameButton(qint64, QQuickItem *)
{
    return false;
}

bool setWindowFrameSizable(qint64, bool)
{
    return false;
}

bool detachWindowFrame(qint64)
{
    return false;
}

int liveWindowFrames()
{
    return 0;
}

#endif

} // namespace srpss_core
