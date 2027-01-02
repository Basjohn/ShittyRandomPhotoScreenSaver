// The entries that ask for the arithmetic of a window's frame (window_frame.h), which needs no window.
#include "module_harness.h"
#include "module_shared.h"

#include "window_frame.h"

using namespace srpss_module;

namespace {

PyObject *window_frames_live(PyObject *, PyObject *)
{
    return PyLong_FromLong(srpss_core::liveWindowFrames());
}

PyObject *window_frame_client(PyObject *, PyObject *args)
{
    srpss_core::FrameRect window;
    srpss_core::FrameRect work;
    srpss_core::FrameRect monitor;
    srpss_core::FrameRect desktop;
    int bars = 0;
    double ratio = 1.0;
    if (!PyArg_ParseTuple(args, "(iiii)(iiii)(iiii)(iiii)id", &window.left, &window.top, &window.right, &window.bottom,
                          &work.left, &work.top, &work.right, &work.bottom, &monitor.left, &monitor.top, &monitor.right,
                          &monitor.bottom, &desktop.left, &desktop.top, &desktop.right, &desktop.bottom, &bars, &ratio))
        return nullptr;
    const srpss_core::FrameRect client = srpss_core::maximisedClient(window, work, monitor, desktop, bars, ratio);
    return Py_BuildValue("(iiii)", client.left, client.top, client.right, client.bottom);
}

PyObject *window_frame_hit(PyObject *, PyObject *args)
{
    srpss_core::FrameRect client;
    srpss_core::FrameRect button;
    int grip = 0;
    int corner = 0;
    int sizable = 1;
    int x = 0;
    int y = 0;
    if (!PyArg_ParseTuple(args, "(iiii)(iiii)iipii", &client.left, &client.top, &client.right, &client.bottom,
                          &button.left, &button.top, &button.right, &button.bottom, &grip, &corner, &sizable, &x, &y))
        return nullptr;
    return PyLong_FromLong(long(srpss_core::frameHit(client, button, grip, corner, sizable != 0, x, y)));
}

} // namespace

PyMethodDef srpss_module::kHarnessWindowMethods[] = {
    { "window_frames_live", window_frames_live, METH_NOARGS, "() -> int: the windows that hold a frame of ours." },
    { "window_frame_client", window_frame_client, METH_VARARGS,
      "(window, work, monitor, desktop, hiding_bars, ratio) -> (left, top, right, bottom): a maximised window's client "
      "area; every rectangle in device pixels; hiding_bars: 1 left, 2 top, 4 right, 8 bottom." },
    { "window_frame_hit", window_frame_hit, METH_VARARGS,
      "(client, button, grip, corner, sizable, x, y) -> int: what Windows is told lies there (HTCLIENT and so on)." },
    { nullptr, nullptr, 0, nullptr }
};
