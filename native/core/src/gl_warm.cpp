// The OpenGL program warmer: gl_warm.h has the contract.
#include "gl_warm.h"
#include "mode_program.h" // fragmentUv: the core's own triangle choice for a fragment
#include "rhi_owned.h"

#include "core_shader_files.h" // the core's triangle (mode.vert, v_uv; mode_up.vert, vUv), its built-ins
#include "pipeline_door.h"

#include <rhi/qrhi.h>
#include <rhi/qrhi_platform.h>
#include <rhi/qshader.h>
#include <rhi/qshaderdescription.h>

#include <QtCore/QCoreApplication>
#include <QtCore/QCryptographicHash>
#include <QtCore/QDeadlineTimer>
#include <QtCore/QElapsedTimer>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QMutex>
#include <QtCore/QSet>
#include <QtCore/QThread>
#include <QtCore/QWaitCondition>
#include <QtGui/QOffscreenSurface>
#include <QtGui/QOpenGLContext>
#include <QtGui/QSurfaceFormat>

#include <memory> // the QRhi and its context (no resource: rhi_owned.h)

namespace srpss_core {

namespace {

constexpr int kLogEntries = 64;
constexpr int kStopWaitMs = 3000; // stop's join: a cold link is ~150 ms; past this the thread is left running, logged
constexpr int kMaxRebuilds = 2;   // device losses the warmer makes a new device after; at the next it stops warming

QByteArray packOf(const unsigned char *data, unsigned int size)
{
    return QByteArray(reinterpret_cast<const char *>(data), int(size));
}

// The core's own programs a mode program links only when it first uses them (a step, a target form, a population's
// storage, an environment's mips), each with the stages the core pairs it with: mode_content.cpp (the scene clears,
// capture, nearest and transparency resolves on mode.vert; a composite step's fragment on its pass's vUv triangle),
// post_stages.cpp (every stage on the vUv triangle mode_content gives PostStages::build, the defocus sprites on their
// own vertex), mip_chain.cpp, compute_passes.cpp and cube_prefilter.cpp. Not in a program's packs, so the warmer queues
// them itself at its first start (the 2160p cold OpenGL session: Glass Shatter's first frame linked five, 56 ms;
// Exploding Tiles' the bloom chain). Startup's own programs (backdrop, composite, load, probe, pattern, spectrum) are
// linked before any run and are not here.
// Vulkan only (no OpenGL run links them, so not warmed): defocus_cull_comp, defocus_tiles_comp, defocus_tiles_vert, upscale_fade_comp
struct BuiltIn
{
    const char *name;
    const unsigned char *vertex; // null: a compute shader alone
    unsigned int vertexSize;
    const unsigned char *shader;
    unsigned int shaderSize;
};

#define SRPSS_WARM_ON(vert, frag) { #frag, vert##_qsb, vert##_qsb_size, frag##_qsb, frag##_qsb_size }
#define SRPSS_WARM_COMPUTE(comp) { #comp, nullptr, 0, comp##_qsb, comp##_qsb_size }

const BuiltIn kBuiltIns[] = {
    SRPSS_WARM_ON(mode_vert, clear_frag),
    SRPSS_WARM_ON(mode_vert, scene_capture_frag),
    SRPSS_WARM_ON(mode_vert, scene_capture_colour_frag),
    SRPSS_WARM_ON(mode_vert, scene_nearest_frag),
    SRPSS_WARM_ON(mode_vert, scene_clear1_frag),
    SRPSS_WARM_ON(mode_vert, scene_clear2_frag),
    SRPSS_WARM_ON(mode_vert, scene_clear3_frag),
    SRPSS_WARM_ON(mode_vert, scene_clear4_frag),
    SRPSS_WARM_ON(mode_vert, scene_oit_resolve_frag),
    SRPSS_WARM_ON(mode_vert, scene_oit_resolve_sample0_frag),
    SRPSS_WARM_ON(mode_vert, scene_oit_resolve_samples_frag),
    SRPSS_WARM_ON(mode_up_vert, composite_opaque_frag),
    SRPSS_WARM_ON(mode_up_vert, composite_opaque_glow_frag),
    SRPSS_WARM_ON(mode_up_vert, composite_overlay_frag),
    SRPSS_WARM_ON(mode_up_vert, composite_overlay_glow_frag),
    SRPSS_WARM_ON(mode_up_vert, composite_overlay_shafts_frag),       // ABI 48 (N5.5)
    SRPSS_WARM_ON(mode_up_vert, composite_overlay_shafts_alone_frag), // ABI 48 (N5.5)
    SRPSS_WARM_ON(mode_up_vert, environment_frag),
    SRPSS_WARM_ON(mode_up_vert, bloom_down_first_frag),
    SRPSS_WARM_ON(mode_up_vert, bloom_down_frag),
    SRPSS_WARM_ON(mode_up_vert, bloom_up_frag),
    SRPSS_WARM_ON(mode_up_vert, defocus_clip_frag),
    SRPSS_WARM_ON(mode_up_vert, defocus_gather_frag),
    SRPSS_WARM_ON(defocus_sprites_vert, defocus_sprites_frag),
    SRPSS_WARM_ON(cube_prefilter_vert, cube_prefilter_frag),
    SRPSS_WARM_COMPUTE(mip_box_comp),
    SRPSS_WARM_COMPUTE(mip_box_rgba8_comp),
    SRPSS_WARM_COMPUTE(storage_clear_comp),
    SRPSS_WARM_COMPUTE(storage_copy_comp),
};

#undef SRPSS_WARM_ON
#undef SRPSS_WARM_COMPUTE

GlWarmSet builtInSet(const BuiltIn &b)
{
    GlWarmSet set;
    if (b.vertex)
        set.append(packOf(b.vertex, b.vertexSize));
    set.append(packOf(b.shader, b.shaderSize));
    return set;
}

class WarmThread;

// The warmer's one state (process-wide, never destroyed: the thread is joined at aboutToQuit or stop()).
struct Warmer
{
    QMutex mutex;
    QWaitCondition wake;          // the thread's park: a set queued, or stop
    QList<GlWarmSet> queue;
    QSet<QByteArray> seen;        // every set queued by this process (its digest)
    bool started = false;
    bool stopping = false;
    bool stopped = false;
    QString setupError;
    int builtIns = 0;             // the core's own sets queued at the first start (kBuiltIns)
    int queued = 0;
    int linked = 0;
    int failed = 0;
    int skipped = 0;              // sets refused before a pipeline (a pack that does not load, compute unsupported)
    double totalMs = 0.0;
    double maxMs = 0.0;
    bool contextMade = false;     // the thread's own context was created (the two facts below are its)
    bool contextShared = true;    // it shares objects with any context (never: it is made with no share context)
    bool globalShare = false;     // the process has Qt's global share context (AA_ShareOpenGLContexts)
    bool exited = false;          // the thread returned (its device released)
    bool stopTimedOut = false;    // stop's join gave up (the thread and the surface it uses are left)
    int deviceLosses = 0;
    int index = 0;
    QJsonArray log;
    QOffscreenSurface *surface = nullptr; // GUI thread's (made and destroyed there)
    WarmThread *thread = nullptr;
};

Warmer &warmer()
{
    static Warmer *w = new Warmer; // never destroyed: no static destruction order with Qt's own
    return *w;
}

QByteArray digestOf(const GlWarmSet &set)
{
    QCryptographicHash hash(QCryptographicHash::Sha1);
    for (const QByteArray &pack : set) {
        const qint64 size = pack.size();
        hash.addData(QByteArrayView(reinterpret_cast<const char *>(&size), sizeof(size)));
        hash.addData(pack);
    }
    return hash.result();
}

void record(Warmer &w, const QString &stages, double ms, bool ok)
{
    QJsonObject entry;
    entry.insert(QStringLiteral("index"), w.index++);
    entry.insert(QStringLiteral("stages"), stages);
    entry.insert(QStringLiteral("ms"), ms);
    entry.insert(QStringLiteral("ok"), ok);
    w.log.append(entry);
    while (w.log.size() > kLogEntries)
        w.log.removeAt(0);
}

// The thread's GL objects: its own context (made on the thread, shared with no other), its QRhi on that context and
// the GUI thread's offscreen surface, a 1x1 target's pass and an empty srb.
struct Device
{
    std::unique_ptr<QOpenGLContext> context; // the QRhi imports it and never deletes it: released after the QRhi
    std::unique_ptr<QRhi> rhi;
    RhiOwned<QRhiTexture> texture;
    RhiOwned<QRhiTextureRenderTarget> target;
    RhiOwned<QRhiRenderPassDescriptor> pass;
    RhiOwned<QRhiShaderResourceBindings> srb;
    QShader vs;
    QShader vsUp;

    ~Device() // every wrapper retired before its QRhi (rhi_owned.h)
    {
        srb.reset();
        pass.reset();
        target.reset();
        texture.reset();
        rhi.reset();
        context.reset();
    }
};

struct ContextFacts
{
    bool shared = true;
    bool globalShare = false;
};

// The warmer's context joins no share group. A QRhi that makes its own OpenGL context shares it with Qt's global share
// context whenever one exists (qrhigles2.cpp QRhiGles2::create), and the product makes one (AA_ShareOpenGLContexts):
// the warmer's cold links would then run in the display windows' share group, which the driver may serialise against
// the render thread's frames. Its own unshared context, imported (QRhiGles2NativeHandles), avoids that and costs
// nothing in what it warms: Qt's program binary cache (QOpenGLProgramBinaryCache, one Q_GLOBAL_STATIC per process in
// qrhigles2.cpp, keyed by the stages' source and the vertex inputs' locations, written with glGetProgramBinary and read
// with glProgramBinary into whatever context is current) is not per share group, so the render context's later
// create() of the same stages loads the binary this context wrote.
bool setUp(Device &d, QOffscreenSurface *surface, QString *error, ContextFacts *facts)
{
    const QSurfaceFormat format = QSurfaceFormat::defaultFormat(); // the bootstrap's default: the windows' GLSL variant
    d.context = std::make_unique<QOpenGLContext>();                 // on this thread: its affinity is the warmer's
    d.context->setFormat(format);                                   // and no setShareContext: its own share group
    if (!d.context->create()) {
        *error = QStringLiteral("the warmer's OpenGL context could not be created");
        return false;
    }
    QOpenGLContext *global = QOpenGLContext::globalShareContext();
    facts->globalShare = global != nullptr;
    facts->shared = d.context->shareContext() != nullptr || QOpenGLContext::areSharing(d.context.get(), global);
    QRhiGles2InitParams params;
    params.format = format;
    params.fallbackSurface = surface;
    QRhiGles2NativeHandles imported;
    imported.context = d.context.get();
    d.rhi.reset(QRhi::create(QRhi::OpenGLES2, &params, QRhi::Flags(), &imported));
    if (!d.rhi) {
        *error = QStringLiteral("the warmer's OpenGL QRhi could not be created");
        return false;
    }
    d.texture.reset(d.rhi->newTexture(QRhiTexture::RGBA8, QSize(1, 1), 1, QRhiTexture::RenderTarget));
    if (!d.texture->create()) {
        *error = QStringLiteral("the warmer's target texture could not be created");
        return false;
    }
    d.target.reset(d.rhi->newTextureRenderTarget({ QRhiColorAttachment(d.texture.get()) }));
    d.pass.reset(d.target->newCompatibleRenderPassDescriptor());
    d.target->setRenderPassDescriptor(d.pass.get());
    if (!d.target->create()) {
        *error = QStringLiteral("the warmer's render target could not be created");
        return false;
    }
    d.srb.reset(d.rhi->newShaderResourceBindings());
    if (!d.srb->create()) {
        *error = QStringLiteral("the warmer's shader resource bindings could not be created");
        return false;
    }
    d.vs = shaderFrom(mode_vert_qsb, mode_vert_qsb_size);
    d.vsUp = shaderFrom(mode_up_vert_qsb, mode_up_vert_qsb_size);
    if (!d.vs.isValid() || !d.vsUp.isValid()) {
        *error = QStringLiteral("the core's triangle shaders do not load");
        return false;
    }
    return true;
}

// One set's pipeline created and dropped (Qt links the program and writes its binary to the disk cache). Returns
// 1 linked, 0 failed, -1 refused before any pipeline; *stages names its form.
int link(Device &d, const GlWarmSet &set, QString *stages)
{
    const PipelineScope asked(PipelineAsker::List); // ahead of the window, on this thread (pipeline_door.h)
    QList<QShader> shaders;
    for (const QByteArray &pack : set) {
        const QShader shader = QShader::fromSerialized(pack);
        if (!shader.isValid())
            return -1;
        shaders.append(shader);
    }
    if (shaders.size() == 1 && shaders[0].stage() == QShader::ComputeStage) {
        *stages = QStringLiteral("compute");
        if (!d.rhi->isFeatureSupported(QRhi::Compute))
            return -1;
        RhiOwned<QRhiComputePipeline> pipeline(doorComputePipeline(d.rhi.get()));
        pipeline->setShaderStage({ QRhiShaderStage::Compute, shaders[0] });
        pipeline->setShaderResourceBindings(d.srb.get());
        const bool ok = createPipeline(pipeline.get());
        pipeline.reset();
        return ok ? 1 : 0;
    }
    QShader vertex;
    QShader fragment;
    if (shaders.size() == 1 && shaders[0].stage() == QShader::FragmentStage) {
        fragment = shaders[0];
        const bool up = fragmentUv(fragment.description()) == PassUv::Up; // the core's own choice (mode_program.h)
        vertex = up ? d.vsUp : d.vs;
        *stages = up ? QStringLiteral("triangle_vuv+fragment") : QStringLiteral("triangle+fragment");
    } else if (shaders.size() == 2 && shaders[0].stage() == QShader::VertexStage
               && shaders[1].stage() == QShader::FragmentStage) {
        vertex = shaders[0];
        fragment = shaders[1];
        *stages = QStringLiteral("vertex+fragment");
    } else {
        *stages = QStringLiteral("refused");
        return -1;
    }
    RhiOwned<QRhiGraphicsPipeline> pipeline(doorGraphicsPipeline(d.rhi.get()));
    pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vertex }, { QRhiShaderStage::Fragment, fragment } });
    pipeline->setShaderResourceBindings(d.srb.get());
    pipeline->setRenderPassDescriptor(d.pass.get());
    const bool ok = createPipeline(pipeline.get());
    pipeline.reset();
    return ok ? 1 : 0;
}

// The thread's device made (again, after a loss); false with the queue counted as skipped and setup_error set (later
// submits are counted as skipped too).
bool makeDevice(Warmer &w, std::unique_ptr<Device> &device, QOffscreenSurface *surface)
{
    device = std::make_unique<Device>();
    QString error;
    ContextFacts facts;
    const bool ready = setUp(*device, surface, &error, &facts);
    QMutexLocker lock(&w.mutex);
    w.contextMade = device->context && device->context->isValid();
    w.contextShared = facts.shared;
    w.globalShare = facts.globalShare;
    if (!ready) {
        w.setupError = error;
        w.skipped += int(w.queue.size());
        w.queue.clear();
    }
    return ready;
}

void warmLoop(Warmer &w, QOffscreenSurface *surface)
{
    std::unique_ptr<Device> device;
    if (!makeDevice(w, device, surface))
        return;
    int rebuilds = 0;
    for (;;) {
        GlWarmSet set;
        {
            QMutexLocker lock(&w.mutex);
            while (w.queue.isEmpty() && !w.stopping)
                w.wake.wait(&w.mutex);
            if (w.stopping)
                break;
            set = w.queue.takeFirst();
        }
        QString stages;
        QElapsedTimer timer;
        timer.start();
        int result = link(*device, set, &stages);
        // The dropped pipeline's GL objects go at the frame's deferred releases.
        QRhiCommandBuffer *cb = nullptr;
        const QRhi::FrameOpResult frame = device->rhi->beginOffscreenFrame(&cb);
        if (frame == QRhi::FrameOpSuccess)
            device->rhi->endOffscreenFrame();
        const bool lost = frame == QRhi::FrameOpDeviceLost || device->rhi->isDeviceLost();
        if (lost)
            result = 0;                           // not linked for the render thread's context: it links it itself
        const double ms = double(timer.nsecsElapsed()) / 1e6;
        {
            QMutexLocker lock(&w.mutex);
            if (result < 0) {
                ++w.skipped;
            } else {
                (result ? w.linked : w.failed) += 1;
                w.totalMs += ms;
                w.maxMs = qMax(w.maxMs, ms);
            }
            record(w, stages, ms, result > 0);
            if (lost)
                ++w.deviceLosses;
        }
        if (lost) {
            // The context is gone (a reset, a driver update): a new device, a bounded number of times; then the warmer
            // stops warming (setup_error) and the render thread links what it needs, as without a warmer.
            device.reset();
            if (++rebuilds > kMaxRebuilds) {
                QMutexLocker lock(&w.mutex);
                w.setupError = QStringLiteral("the warmer's OpenGL device was lost %1 times").arg(rebuilds);
                w.skipped += int(w.queue.size());
                w.queue.clear();
                return;
            }
            if (!makeDevice(w, device, surface))
                return;
        }
    }
}

void threadMain()
{
    Warmer &w = warmer();
    QOffscreenSurface *surface = nullptr;
    {
        QMutexLocker lock(&w.mutex);
        surface = w.surface;
    }
    warmLoop(w, surface);                         // its device released on this thread before the exit is noted
    QMutexLocker lock(&w.mutex);
    w.exited = true;
}

class WarmThread final : public QThread
{
protected:
    void run() override { threadMain(); }
};

void glWarmStopAtExit() // qAddPostRoutine's: the application's destructor
{
    glWarmStop();
}

} // namespace

bool glWarmSubmit(const QList<GlWarmSet> &sets, int *queued, QString *error)
{
    *queued = 0;
    QCoreApplication *app = QCoreApplication::instance();
    if (!app || QThread::currentThread() != app->thread()) {
        *error = QStringLiteral("the OpenGL warmer is driven from the GUI thread of a running application");
        return false;
    }
    Warmer &w = warmer();
    QMutexLocker lock(&w.mutex);
    if (w.stopped) {
        *error = QStringLiteral("the OpenGL warmer was stopped");
        return false;
    }
    for (const GlWarmSet &set : sets) {
        if (set.isEmpty())
            continue;
        const QByteArray digest = digestOf(set);
        if (w.seen.contains(digest))
            continue;
        w.seen.insert(digest);
        if (!w.setupError.isEmpty()) {
            ++w.skipped;
            continue;
        }
        w.queue.append(set);
        ++w.queued;
        ++*queued;
    }
    if (!w.started && *queued > 0) {
        w.started = true;
        // After the submitted run's own sets: the core's built-ins, once per process (a later run's first frame).
        for (const BuiltIn &b : kBuiltIns) {
            const GlWarmSet set = builtInSet(b);
            const QByteArray digest = digestOf(set);
            if (w.seen.contains(digest))
                continue;
            w.seen.insert(digest);
            w.queue.append(set);
            ++w.queued;
            ++w.builtIns;
        }
        // Qt makes an offscreen surface's window on the GUI thread; the thread's context renders to it. A bare surface
        // of the default format, not QRhiGles2InitParams::newFallbackSurface: that creates a temporary context on this
        // thread first to resolve the format (qrhigles2.cpp), ~19 ms of GUI-thread time with the driver warm and ~250 ms
        // as a process's first context; the thread's own context resolves the same format.
        w.surface = new QOffscreenSurface;
        w.surface->setFormat(QSurfaceFormat::defaultFormat());
        w.surface->create();
        QObject::connect(app, &QCoreApplication::aboutToQuit, app, [] { glWarmStop(); });
        // An application destroyed without exec()'s aboutToQuit (a harness, a Python exit) still joins the thread:
        // Qt calls post routines from the application's destructor, on this thread, before the platform goes.
        qAddPostRoutine(glWarmStopAtExit);
        w.thread = new WarmThread;
        w.thread->setObjectName(QStringLiteral("srpss gl warm"));
        w.thread->start(QThread::LowPriority); // a link never takes time from the GUI or render thread first
    }
    w.wake.wakeOne();
    return true;
}

QByteArray glWarmStateJson(bool withLog)
{
    Warmer &w = warmer();
    QMutexLocker lock(&w.mutex);
    QJsonObject o;
    o.insert(QStringLiteral("started"), w.started);
    o.insert(QStringLiteral("stopped"), w.stopped);
    o.insert(QStringLiteral("setup_error"), w.setupError);
    o.insert(QStringLiteral("queued"), w.queued);
    o.insert(QStringLiteral("built_ins"), w.builtIns);
    QJsonArray names;
    for (const BuiltIn &b : kBuiltIns)
        names.append(QString::fromLatin1(b.name));
    o.insert(QStringLiteral("built_in_names"), names);
    o.insert(QStringLiteral("pending"), int(w.queue.size()));
    o.insert(QStringLiteral("linked"), w.linked);
    o.insert(QStringLiteral("failed"), w.failed);
    o.insert(QStringLiteral("skipped"), w.skipped);
    o.insert(QStringLiteral("total_ms"), w.totalMs);
    o.insert(QStringLiteral("max_ms"), w.maxMs);
    o.insert(QStringLiteral("context_made"), w.contextMade);
    o.insert(QStringLiteral("context_shared"), w.contextShared);
    o.insert(QStringLiteral("global_share_context"), w.globalShare);
    o.insert(QStringLiteral("exited"), w.exited);
    o.insert(QStringLiteral("stop_timed_out"), w.stopTimedOut);
    o.insert(QStringLiteral("device_losses"), w.deviceLosses);
    if (withLog)
        o.insert(QStringLiteral("log"), w.log);
    return QJsonDocument(o).toJson(QJsonDocument::Compact);
}

bool glWarmStop()
{
    // The surface is the GUI thread's (Qt makes and destroys its window there): stop is the GUI thread's too. Checked at
    // run time (a release build drops Q_ASSERT).
    QCoreApplication *app = QCoreApplication::instance();
    if (app && QThread::currentThread() != app->thread()) {
        qWarning("srpss gl warm: stop refused off the GUI thread");
        return false;
    }
    Warmer &w = warmer();
    WarmThread *thread = nullptr;
    QOffscreenSurface *surface = nullptr;
    {
        QMutexLocker lock(&w.mutex);
        if (w.stopped)
            return true;
        w.stopped = true;
        w.stopping = true;
        w.queue.clear();
        thread = w.thread;
        w.thread = nullptr;
        surface = w.surface;
        w.surface = nullptr;
        w.wake.wakeAll();
    }
    if (thread) {
        // The set being linked finishes; the QRhi goes on its thread. Bounded: a link the driver never returns from
        // must not hang the exit. Then the thread and the surface it may still use are left (never deleted under it).
        if (!thread->wait(QDeadlineTimer(kStopWaitMs))) {
            qWarning("srpss gl warm: the warmer thread did not stop within %d ms; it is left running", kStopWaitMs);
            QMutexLocker lock(&w.mutex);
            w.stopTimedOut = true;
            return true;
        }
        delete thread;
    }
    delete surface;                               // after the context that used it
    return true;
}

} // namespace srpss_core
