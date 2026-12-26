// Pipelines made ahead of the render thread (Current_Plan.md step 6, "First pipeline creates off the render thread"; D9
// point 2, consumer (b); R-281).
//
// The warm-up job class (D9 point 2, consumer (b)). A build's warm units (WarmUnit, post_stages.h) are pipeline creates
// the render thread runs at the records after the build; a create the caches have not seen is a driver compile that
// held Qt Quick's render thread for seconds (R-281), and the GUI with it at its next sync. Now each unit is first made
// on the job thread, on the job QRhi, as a TWIN: the same shader stages and pipeline state, a binding set of the same
// layout over job-owned stand-ins, and a render pass of the same serialized format. The driver keys its own cache on the
// whole pipeline, so the render thread's create after the twin's is a hit (9 Dec: 3.8 s cold, 22 ms carried, from one
// QRhi of a device to another: each has a VkPipelineCache of its own, so only the driver's store can carry it).
//
// - The recipe (pipeline_recipe.h, taken on the render thread at the build's end) holds everything the twin needs and no
//   pointer to a render-thread object. A recipe the twin cannot express (multiview, a shading-rate map, a depth resolve,
//   a binding type the stand-ins lack) is unusable: its unit is Skipped and created in-frame.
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
//   recipe's. A twin pipeline is released at once, and the compile still carries (measured 9 Dec); the job QRhi's
//   pipeline cache keeps it and is saved in srpss_core_vulkan at the orderly teardown. A mesh pass's twin (ABI 92) is
//   Vulkan's own, over two layouts of its own and the render pass twin; no cache of ours holds it, the driver's does.
// - A list (RecipeList, ABI 92) is recipes from outside: each its key, the bytes the key was made of (others are
//   refused, ABI 93) and the packs that hold its shaders. A compile thread finds its code, judges by that what it asks of
//   the card, and makes its twin; it answers made, skipped (no driver was asked) or failed, how long, and why. When a
//   list may run is the service's rule (job_service.h), and it runs on a QRhi that keeps no file: the threads' files are
//   the contents'. A process with nothing but a device does the same with a workshop of its own (pipeline_prepare.h).
// OpenGL has no prime (its program binary cache, R-180), nor a device with one queue in all (no job service).
#pragma once

#include "pipeline_recipe.h"

#include <rhi/qrhi.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QByteArray>
#include <QtCore/QHash>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QMutex>
#include <QtCore/QString>

#include <memory>

class QVulkanDeviceFunctions;

namespace srpss_core {

class JobNotifier; // job_service.h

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
    PrimeBatch(QList<PipelineRecipe> recipes, std::shared_ptr<JobNotifier> notifier,
               std::shared_ptr<PrimeProgress> progress);
    ~PrimeBatch();                // every unit still Pending abandoned (the progress's count stays exact)
    PrimeBatch(const PrimeBatch &) = delete;
    PrimeBatch &operator=(const PrimeBatch &) = delete;

    qsizetype size() const { return m_recipes.size(); }
    qsizetype usable() const { return m_usable; }
    const PipelineRecipe &recipe(qsizetype unit) const { return m_recipes.at(unit); }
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
    const QList<PipelineRecipe> m_recipes;
    qsizetype m_usable = 0;
    std::unique_ptr<QAtomicInteger<int>[]> m_states; // mutable through stateAfterAwait's ordered read
    std::unique_ptr<qint64[]> m_ns;
    qsizetype m_next = 0;        // under the service's lock: every unit before it was taken or is over
    QAtomicInteger<int> m_awaited { -1 };
    QAtomicInteger<int> m_released { 0 };
    const std::shared_ptr<JobNotifier> m_notifier;
    const std::shared_ptr<PrimeProgress> m_progress;
};

// "waiting", "running", "made", "skipped", "failed", "dropped".
const char *primeStateName(PrimeState state);

// ABI 92: a list of recipes to compile while nothing of a content's waits (JobService::submitList). Any thread.
struct ListedRecipe
{
    QByteArray key;                          // recipeKey() of the bytes, 32 bytes, as they were noted
    QByteArray recipe;                       // the bytes
    QList<QByteArray> packs;                 // that hold its shaders; one in no pack is found among the core's own
};
// Its recipe, still without its shaders. False with the reason: the bytes are not the key's, or do not read.
bool readListed(const ListedRecipe &listed, PipelineRecipe *out, QString *why);
struct ListedUnit                            // one of them, with the thread that compiles it
{
    qsizetype index = -1;                    // -1: none
    PipelineRecipe recipe;                   // without its shaders at first (key 0), with them once they were found
    QList<QByteArray> packs;                 // until then: the list holds them no more
};
class RecipeList
{
public:
    // Read on the caller's thread; one that does not read is skipped with its reason.
    explicit RecipeList(const QList<ListedRecipe> &recipes);
    RecipeList(const RecipeList &) = delete;
    RecipeList &operator=(const RecipeList &) = delete;

    qsizetype pending() const;
    // The next one whose shaders are not among `compiling`, now Running.
    ListedUnit takeNext(const QList<size_t> &compiling);
    // Pending again, its shaders found: they compile elsewhere now, or something of a content's goes first.
    void putBack(const ListedUnit &unit);
    void finish(const ListedUnit &unit, PrimeState state, qint64 ns, const QString &why);
    void drop();                             // whatever has not begun is Abandoned, its packs let go; one that runs ends
    qsizetype packsHeld() const;             // the self-test's
    // {"left": n, "recipes": [{"state", "ms", "why"}, ...]} in the list's order.
    QJsonObject toJson() const;

private:
    struct Unit
    {
        PrimeState state = PrimeState::Pending;
        PipelineRecipe recipe;               // these two are the thread's while it runs, and gone once it is over
        QList<QByteArray> packs;
        double ms = 0.0;
        QString why;
    };
    static Unit over(PrimeState state, const QString &why = QString(), qint64 ns = 0);

    mutable QMutex m_mutex;                  // guards the members below
    QList<Unit> m_units;
    bool m_dropped = false;
};

// One thread only, on that thread's QRhi (a compile thread's, the job thread's, the preparer's). Released before it.
class PrimeWorkshop
{
public:
    // `functions`: the device's, as createServiceRhi gave them (job_service.h); null on another backend than Vulkan.
    PrimeWorkshop(QRhi *rhi, QVulkanDeviceFunctions *functions) : m_rhi(rhi), m_functions(functions) {}
    ~PrimeWorkshop();
    PrimeWorkshop(const PrimeWorkshop &) = delete;
    PrimeWorkshop &operator=(const PrimeWorkshop &) = delete;
    // A recipe read from bytes: its shaders found, then what they ask checked against this device. False with the reason.
    bool supply(PipelineRecipe *recipe, const QList<QByteArray> &packs, QString *why) const;
    // The twin made and released: true when its create succeeded; false with the reason, `skipped` when the driver was
    // never asked (no twin alike, or what it needs could not be made).
    bool prime(const PipelineRecipe &recipe, bool *skipped, QString *error);
    int renderPasses() const { return int(m_passes.size()); }
    int bindingSets() const { return int(m_sets.size()); }

private:
    struct Pass
    {
        QList<QRhiResource *> owned;  // released in reverse
        QRhiRenderPassDescriptor *renderPass = nullptr;
    };
    bool standIns(QString *error);
    QRhiRenderPassDescriptor *renderPass(const QList<quint32> &format, QString *error);
    QRhiShaderResourceBindings *bindingSet(const QList<RecipeBinding> &bindings, QString *error);
    void clearPasses();
    void clearSets();

    QRhi *const m_rhi;
    QVulkanDeviceFunctions *const m_functions;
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
