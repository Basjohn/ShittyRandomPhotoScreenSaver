// The OpenGL program warmer (N5.2h Fix 7 follow-up).
//
// On OpenGL a mode program's pipelines are created at its first record on the render thread, and each create() of a
// program not yet in Qt's program binary disk cache (QOpenGLProgramBinaryCache, keyed by the stages' GLSL text and the
// vertex inputs' locations) compiles and links on that thread: up to ~150 ms for one of the 3D transitions' programs,
// the first frame's stall. One link cannot be split into short units, so the warmer links them where no frame waits:
// its own thread with its own QRhi on an offscreen surface (the process's default format, the windows' own), which
// creates one pipeline of each submitted stage set and drops it. Qt writes each linked binary to its disk cache, and the
// render thread's later create() of the same stages loads it (a few ms). The QRhi's context is the thread's own,
// shared with no other (not the display windows' share group, which Qt joins any context it makes itself to under
// AA_ShareOpenGLContexts): Qt's program binary cache is per process, not per share group.
//
// The GUI thread submits sets (one warm unit each: the packs' bytes, no GL); the thread is started at the first submit
// (the offscreen surface is made on the GUI thread, as Qt requires), parked on a QWaitCondition between sets (no
// polling, no timer), and stopped at aboutToQuit or by stop(). A set already linked by this process is skipped. At its
// first start it also queues, after the submitted sets, the core's own programs a mode program links only when it first
// uses them (scene clears and resolves, composite, environment, bloom and defocus stages, mips, storage copies: gl_warm.cpp
// kBuiltIns). On any other backend nothing is created: the caller submits only on OpenGL.
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QList>
#include <QtCore/QString>

namespace srpss_core {

// One pipeline's stages as packs (serialized QShader): a compute shader alone, a fragment alone (drawn by the core's
// full-target triangle, vUv or v_uv as the fragment reads), or a vertex and a fragment.
using GlWarmSet = QList<QByteArray>;

// GUI thread: queues the sets not yet queued in this process; returns how many were queued. False with *error when the
// worker cannot be started (no application, not the GUI thread).
bool glWarmSubmit(const QList<GlWarmSet> &sets, int *queued, QString *error);

// The warmer's facts as JSON: started, setup_error, queued, built_ins (of them the core's own), built_in_names (every
// built-in's shader, queued or not), pending, linked, failed, skipped, total_ms, max_ms, context_made, context_shared
// (the thread's context shares with another: never), global_share_context (the process has Qt's), exited (the thread
// returned), stop_timed_out, device_losses (each lost device is made again, up to kMaxRebuilds; then setup_error), and
// (with_log) its last links (name-free: index, stages, ms, ok).
QByteArray glWarmStateJson(bool withLog);

// GUI thread: stops the thread (the set being linked finishes), releases its QRhi there and the surface here. Called at
// aboutToQuit, from the application's destructor (a post routine: an exit without exec()), and at the module's free.
// The join is bounded (kStopWaitMs): past it the thread is left and logged (stop_timed_out). False (and nothing done)
// off the GUI thread.
bool glWarmStop();

} // namespace srpss_core
