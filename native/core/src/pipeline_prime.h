// First pipeline creates off the render thread (Current_Plan.md step 6, "First pipeline creates off the render thread";
// D9 point 2, consumer (b); R-281).
//
// Rung 1, the feasibility self-test (harness only, GPU): whether a pipeline the driver compiled on one QRhi makes the
// same pipeline's create on ANOTHER QRhi of the same device fast. Each QRhi has its own VkPipelineCache, so only the
// driver's own cache can carry the compile across; that is what the job thread's prime (rung 2) relies on, since the
// window's QRhi (Qt Quick's, on the render thread) and the job QRhi never share a pipeline cache.
//
// The probe makes its own device (VulkanDevice::create on the process instance, no window) and two QRhis on it, at the
// job queue (queue 1 of Qt's family, where it exists) and at queue 0, the job QRhi's and the window QRhi's forms. They
// create pipelines and nothing else: no frame, no submission. A pipeline is a real pack's vertex and fragment stages
// (`vertexQsb`, `fragmentQsb`: serialized QShaders) with the pipeline state a mode pass has, over a render target of the
// fragment's outputs (the format and sample count of the options) with depth, a binding set laid out from both stages'
// reflection over stand-in resources, and one vertex binding per input. Every SPIR-V in a stage is salted so that no
// cache has seen it: its generator word, a debug string, and the low mantissa bit of each 32-bit float constant
// (the bytes and the code differ; a probe's output is never drawn). Steps, each timed around the create alone:
//   cold_a_on_job      salt A on the job-form QRhi: the cold compile;
//   a_on_window        salt A on the window-form QRhi (its own empty pipeline cache): the question;
//   cold_b_on_window   salt B on the window-form QRhi: the control, a cold compile there;
//   b_on_job           salt B on the job-form QRhi;
//   a_on_job_again     salt A on the job-form QRhi again (its own cache: the floor);
//   unsalted_on_window the pack as shipped (the caches of earlier runs).
// `optionsJson`: {"format": "rgba8"|"rgba16f", "samples": n, "salt": n (0: random)}. One JSON object: the device, the
// reflection the pipeline was built from, every step's milliseconds and result, and the verdict figures.
#pragma once

#include <rhi/qrhi.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QByteArray>
#include <QtCore/QHash>
#include <QtCore/QList>
#include <QtCore/QString>

#include <memory>

namespace srpss_core {

class JobNotifier; // job_service.h

// Any thread (it makes and uses its own device and QRhis); the process instance must exist.
QByteArray pipelinePrimeProbeJson(const QByteArray &vertexQsb, const QByteArray &fragmentQsb,
                                  const QByteArray &optionsJson);

// ------------------------------------------------------------------------------------------------- rung 2 (ABI 59)
//
// The warm-up job class (D9 point 2, consumer (b)). A build's warm units (WarmUnit, post_stages.h) are pipeline creates
// the render thread runs at the records after the build; a create the caches have not seen is a driver compile that
// held Qt Quick's render thread for seconds (R-281), and the GUI with it at its next sync. Now each unit is first made
// on the job thread, on the job QRhi, as a TWIN: the same shader stages and pipeline state, a binding set of the same
// layout over job-owned stand-ins, and a render pass of the same serialized format. The driver keys its own cache on the
// whole pipeline, so the render thread's create after the twin's is a hit (rung 1: 3.8 s cold, 22 ms carried).
//
// - The recipe (primeRecipe, render thread, at the build's end) copies everything the twin needs: the stages (QShader is
//   implicitly shared and only read), the state through the pipeline's getters, the vertex layout, each binding's
//   number, stages, type, array size and dynamic offset, and the render pass's serializedFormat(). It holds no pointer
//   to a render-thread object. A recipe the twin cannot express (multiview, a shading-rate map, a depth resolve, a
//   binding type the stand-ins lack) is unusable: its unit is Skipped and created in-frame as before.
// - The batch (PrimeBatch) is one build's recipes, shared by the content (render thread) and the job service (its prime
//   threads, ABI 88; the job thread where the device has no queue for them: "job thread" below is either). Each unit has
//   an atomic state: Pending, Running (a prime thread took it), then Primed, Skipped (no twin alike, nothing compiled),
//   Failed (the twin's create failed) or Abandoned (released, the service stopped, or the render thread claimed it). The
//   units are taken in order, except that one whose shaders compile elsewhere now (its recipe's `key`: a gone window's
//   compile, another display's) waits for that compile, so nothing is ever compiled twice at once. The render thread's warm step creates a unit
//   only once its state is terminal, or in-frame after kPrimeWaitNs of waiting on it with no unit of any batch
//   compiling (ABI 88: a slow compile is waited for, never begun again on the render thread), seen at its records (a
//   still or paused content asks for none while it waits: it waits for the prime's end; the claim leaves a Pending unit
//   Abandoned). While it waits it names the unit (await); the job thread's end of that unit calls the content's notifier
//   (a queued frame request: the item's next sync records), so a waiting content asks for no frames of its own.
// - Progress (PrimeProgress, the source's, any thread): every take and every end of a unit counts an edge, and the
//   units not ended yet (Pending or Running) are counted, so the activation's liveness sees a prime that runs for
//   seconds, or waits behind another display's (audit 7 Dec, finding 4: the prepared reveal's 1.5 s bound saw nothing
//   move while a unit queued behind another batch's cold compile). Each unit leaves the count once: at its end
//   (finish), at its claim, or abandoned while Pending (release, the stop, the batch's destruction).
// - The workshop (PrimeWorkshop, job thread only, the job QRhi's): stand-ins made once (a uniform buffer, a storage
//   buffer, a sampled texture, a load/store texture, a sampler), render pass twins by serialized format and binding sets
//   by layout, kept (bounded) across batches. A render pass twin is refused unless its serializedFormat() equals the
//   recipe's. A twin pipeline is released at once (rung 1's probe released each create at once and the compile still
//   carried); the job QRhi's pipeline cache keeps it and is saved in srpss_core_vulkan at the orderly teardown.
// OpenGL has no prime (its program binary cache, R-180), nor a device whose family has one queue (no job service).
struct PrimeBinding
{
    int binding = 0;
    quint32 stages = 0;          // QRhiShaderResourceBinding::StageFlags
    int type = 0;                // QRhiShaderResourceBinding::Type
    int count = 1;               // a sampled texture array's size
    bool dynamicOffset = false;  // a uniform buffer with a dynamic offset (VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC)
    quint32 size = 0;            // a uniform buffer's bound size (0: the whole buffer)
};

struct PrimeRecipe
{
    bool usable = false;
    QString why;                 // unusable: the reason
    bool compute = false;
    // Graphics (the getters of QRhiGraphicsPipeline).
    QRhiGraphicsPipeline::Flags flags;
    QRhiGraphicsPipeline::Topology topology = QRhiGraphicsPipeline::Triangles;
    QRhiGraphicsPipeline::CullMode cullMode = QRhiGraphicsPipeline::None;
    QRhiGraphicsPipeline::FrontFace frontFace = QRhiGraphicsPipeline::CCW;
    QList<QRhiGraphicsPipeline::TargetBlend> blends;
    bool depthTest = false;
    bool depthWrite = false;
    bool depthClamp = false;
    QRhiGraphicsPipeline::CompareOp depthOp = QRhiGraphicsPipeline::Less;
    bool stencilTest = false;
    QRhiGraphicsPipeline::StencilOpState stencilFront;
    QRhiGraphicsPipeline::StencilOpState stencilBack;
    quint32 stencilReadMask = 0xFF;
    quint32 stencilWriteMask = 0xFF;
    int sampleCount = 1;
    float lineWidth = 1.0f;
    int depthBias = 0;
    float slopeScaledDepthBias = 0.0f;
    int patchControlPointCount = 3;
    QRhiGraphicsPipeline::PolygonMode polygonMode = QRhiGraphicsPipeline::Fill;
    QList<QRhiShaderStage> stages;
    QRhiVertexInputLayout input;
    QList<quint32> renderPass;   // QRhiRenderPassDescriptor::serializedFormat()
    // Compute.
    QRhiComputePipeline::Flags computeFlags;
    QRhiShaderStage computeStage;
    // Both: the binding set's layout, in the set's order.
    QList<PrimeBinding> bindings;
    // ABI 88: its shaders' hash (0: unknown, never alike). Two recipes of one key are never compiled at the same time.
    size_t key = 0;
};

// Render thread, at the build's end (the pipeline configured, not created).
PrimeRecipe primeRecipe(const QRhiGraphicsPipeline *pipeline);
PrimeRecipe primeRecipe(const QRhiComputePipeline *pipeline);

enum class PrimeState : int { Pending = 0, Running = 1, Primed = 2, Skipped = 3, Failed = 4, Abandoned = 5 };
constexpr bool primeTerminal(PrimeState state)
{
    return state != PrimeState::Pending && state != PrimeState::Running;
}

// A source's prime progress (StreamSource::primeProgress): written by the job thread, read at the route's status.
struct PrimeProgress
{
    QAtomicInteger<qint64> edges { 0 };   // every take and every end of one of its units (lifetime)
    QAtomicInteger<int> unfinished { 0 }; // its units Pending or Running now (submitted batches' and abandoned ones')
};

class PrimeBatch
{
public:
    PrimeBatch(QList<PrimeRecipe> recipes, std::shared_ptr<JobNotifier> notifier,
               std::shared_ptr<PrimeProgress> progress);
    ~PrimeBatch();                // every unit still Pending abandoned (the progress's count stays exact)
    PrimeBatch(const PrimeBatch &) = delete;
    PrimeBatch &operator=(const PrimeBatch &) = delete;

    qsizetype size() const { return m_recipes.size(); }
    qsizetype usable() const { return m_usable; }
    const PrimeRecipe &recipe(qsizetype unit) const { return m_recipes.at(unit); }
    PrimeState state(qsizetype unit) const { return PrimeState(m_states[unit].loadAcquire()); }
    // The look after await(): a sequentially consistent read (QAtomicInteger has no ordered load; an ordered
    // read-modify-write of nothing is one), so it and finish()'s ordered state write and name read are totally ordered.
    PrimeState stateAfterAwait(qsizetype unit) const { return PrimeState(m_states[unit].fetchAndAddOrdered(0)); }
    qint64 primeNs(qsizetype unit) const { return m_ns[unit]; } // after a terminal state() (written before it)
    bool released() const { return m_released.loadAcquire() != 0; }

    // A prime thread (under the service's lock): the first Pending unit whose key is not one of `compiling`, now Running
    // (-1: none left, or every one left waits for a compile under way: hasPending() tells).
    qsizetype takeNext(const QList<size_t> &compiling = {});
    bool hasPending() const;
    // Job thread: the unit's end (Primed, Skipped, Failed or Abandoned) and the compile's time; the waiting content's
    // notifier when the render thread awaits this unit.
    void finish(qsizetype unit, PrimeState state, qint64 ns);
    // The service's stop: every Pending unit Abandoned.
    void abandonRest();

    // Render thread.
    void await(qsizetype unit) { m_awaited.fetchAndStoreOrdered(int(unit)); }
    bool claim(qsizetype unit);  // Pending -> Abandoned (the in-frame create takes it); false: taken already
    void release();              // the build goes or finished warming: nothing Pending runs any more

private:
    const QList<PrimeRecipe> m_recipes;
    qsizetype m_usable = 0;
    std::unique_ptr<QAtomicInteger<int>[]> m_states; // mutable through stateAfterAwait's ordered read
    std::unique_ptr<qint64[]> m_ns;
    qsizetype m_next = 0;        // under the service's lock: every unit before it was taken or is over
    QAtomicInteger<int> m_awaited { -1 };
    QAtomicInteger<int> m_released { 0 };
    const std::shared_ptr<JobNotifier> m_notifier;
    const std::shared_ptr<PrimeProgress> m_progress;
};

// Job thread only, on the job QRhi (RhiUploadBackend). Released before its QRhi.
class PrimeWorkshop
{
public:
    explicit PrimeWorkshop(QRhi *rhi) : m_rhi(rhi) {}
    ~PrimeWorkshop();
    PrimeWorkshop(const PrimeWorkshop &) = delete;
    PrimeWorkshop &operator=(const PrimeWorkshop &) = delete;
    // The twin made and released: true when its create succeeded; false with the reason, `skipped` when no twin alike
    // could be made (nothing was compiled).
    bool prime(const PrimeRecipe &recipe, bool *skipped, QString *error);
    int renderPasses() const { return int(m_passes.size()); }
    int bindingSets() const { return int(m_sets.size()); }

private:
    struct Pass
    {
        QList<QRhiResource *> owned;  // released in reverse
        QRhiRenderPassDescriptor *renderPass = nullptr;
    };
    bool standIns(QString *error);
    QRhiRenderPassDescriptor *renderPass(const QList<quint32> &format, bool *skipped, QString *error);
    QRhiShaderResourceBindings *bindingSet(const QList<PrimeBinding> &bindings, bool *skipped, QString *error);
    void clearPasses();
    void clearSets();

    QRhi *m_rhi;
    QList<QRhiResource *> m_standIns;  // released last, in reverse
    QRhiBuffer *m_uniform = nullptr;
    QRhiBuffer *m_storage = nullptr;
    QRhiTexture *m_sampled = nullptr;
    QRhiTexture *m_image = nullptr;
    QRhiSampler *m_sampler = nullptr;
    QHash<QByteArray, Pass> m_passes;
    QHash<QByteArray, QString> m_refusedPasses; // audit finding 7: a format no twin is made alike for, never retried
    QHash<QByteArray, QRhiShaderResourceBindings *> m_sets;
};

} // namespace srpss_core
