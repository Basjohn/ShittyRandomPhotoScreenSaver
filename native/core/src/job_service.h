// The async job service (D9; Current_Plan.md item 8b, N3.8): GPU work that must not lengthen one frame's command buffer
// runs on a job thread with its own queue, and is published to the frame by a latch. D9's "As built (N3.8)" is the
// contract, N0.7 the proof it is built to. The first job is a photo's upload and its GPU mips into one of N4.a's
// core-owned textures (mode_content.h).
//
// - One service per Vulkan device (vulkan_context.h asks for the second queue of Qt's graphics family; a family with one
//   queue gets no service and every job runs in its in-frame form). The service object exists from the device's
//   creation; its thread and its backend (a QRhi on our VkDevice and the job queue, its own allocator) are created at
//   the first job. The thread has no event loop: it is parked on a QWaitCondition (no polling, no timer) and every
//   return from the wait is counted (wakeups). A backend that cannot be set up fails the service closed: every job then
//   fails at once and its consumer runs the in-frame form.
// - A job (UploadJob) owns every input it reads: the image's pixels (shared, immutable), its size, whether it has mips.
//   It reads nothing of a live frame, of an item or of Qt's QRhi. Its output is a new texture in the job's QRhi (never
//   a slot a frame may read).
// - The latch: a job is a ticket with one atomic state. The job thread publishes by compare-and-set from running to done
//   after writing the result (the native image and its layout), then tells the job's notifier (the item's: a queued
//   frame request on the GUI thread). The consumer reads the state at its record, on the render thread; a frame never
//   waits for a job.
// - Cancellation by compare-and-set (UploadJob::cancel): a queued job never runs; a running one drops its output on the
//   job thread after its GPU wait; a job that published first hands its output to the consumer, which releases it.
// - An output Qt sampled is released (release()) only after Qt's frames that sampled it completed: the consumer's window
//   retire list (surfaces.h) decides when. The job thread destroys it with its own QRhi.
// - Teardown (stop(), from the device's destruction): queued jobs and the job in flight are abandoned (dropped
//   unpublished after its own GPU wait), every output still held is destroyed, the backend goes (its queue idle), the
//   thread is joined. The device then waits idle and goes.
// - ABI 88: a device kept for the next window keeps its service (windowGone): what was the gone window's goes, nothing
//   is joined.
//
// - ABI 59 (Current_Plan.md step 6, "First pipeline creates off the render thread"; D9 point 2, consumer (b)): the
//   warm-up class. A content's build submits its warm units' recipes as one batch (PrimeBatch, pipeline_prime.h has
//   the contract); each unit's twin is made on a QRhi of the service's, so the render thread's own create is a hit of
//   the driver's cache. One unit at a time from the batches in turn (a display's switch never waits behind another's
//   whole batch). A released batch (its build went or finished) is dropped; the stop abandons every unit still pending.
// - ABI 88: the units compile on prime threads (PrimeBackend), several at once, each with a QRhi of its own on a queue of
//   its own that it never submits to; they are started as units wait for them, parked afterwards. The job thread keeps
//   the uploads and field jobs, which never wait for a compile again, and a window that goes leaves no reason to wait
//   for one: the next window takes the device while it runs, and its own unit of the same shaders waits for that end
//   instead of compiling them a second time (PipelineRecipe::key). (23 Dec, Concrete Rain's first start: two shaders of 32
//   and 30 s one after the other, every upload behind them, and begun again by a layout loaded meanwhile.) Where the
//   family has no queue left for them, or none could be set up, the job thread makes the twins as it did under ABI 59:
//   only on a turn that took no job, and a job queued while a unit compiles waits for that compile.
// - ABI 92: a list (RecipeList, submitList) is compiled by the prime threads too, and gives way: they take one of its
//   recipes only while no unit of a content's waits, and never with the last of them that is free, so the next build
//   finds a thread. A service with fewer than two prime threads takes none. A list is dropped by its owner, and by a
//   window that goes. The app's lists go to one service of the process (submitRecipeList), named by a ticket. ABI 93:
//   a prime thread compiles them on a second QRhi of its own, which keeps no file and goes once no list waits: the
//   threads' files have a limit past which all in them is lost, and are the contents' alone; what a list compiles is in
//   the driver's store.
//
// The backend is an interface (JobBackend) so the service's thread, latch and cancellation run GPU-free under a scripted
// backend (jobServiceSelfTestJson: tests/test_native_core_jobs.py); the product's backend is the QRhi upload
// (job_service.cpp RhiUploadBackend).
#pragma once

#include "field_recipe.h"
#include "pipeline_cache.h"
#include "thread_probe.h"

#include <QtCore/QAtomicInteger>
#include <QtCore/QByteArray>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QMutex>
#include <QtCore/QSharedPointer>
#include <QtCore/QSize>
#include <QtCore/QString>
#include <QtCore/QWaitCondition>

#include <memory>

class QVulkanDeviceFunctions;
class QVulkanInstance;

namespace srpss_core {

struct TextureImage; // mode_content.h
struct PipelineRecipe; // pipeline_recipe.h
class PrimeBatch;      // pipeline_prime.h (ABI 59)
class RecipeList;      // the same (ABI 92)
struct ListedRecipe;
struct ListedUnit;
class PrimeThread;
enum class ModeTextureFormat; // mode_content.h (ABI 33: RGBA8 or RGBA16F)
class JobThread;

enum class JobState : int {
    Queued = 0,    // submitted, not taken by the job thread yet
    Running = 1,   // the job thread records it or waits for its GPU work
    Done = 2,      // published: its output is the consumer's
    Failed = 3,    // it could not run (the pixels are kept for the in-frame form)
    Cancelled = 4, // the consumer cancelled it (superseded, removed, released); its output, if any, was dropped
    Abandoned = 5, // the service stopped first; its output, if any, was dropped
};
QString jobStateName(JobState state);
bool jobTerminal(JobState state);

// Told by the job thread when a job of its consumer finished (published or failed): any thread may call it; it must not
// block (the item's notifier queues a frame request on the GUI thread).
class JobNotifier
{
public:
    virtual ~JobNotifier() = default;
    virtual void jobFinished() = 0;
};

// ABI 43 (N5.2g): one published output of a field job (its ids are consecutive from the first).
struct JobOutput
{
    quint64 id = 0;
    quint64 nativeImage = 0;   // VkImage
    int nativeLayout = 0;      // VkImageLayout the job left it in
    qint64 bytes = 0;
};

// One upload job: a photo's pixels into a new texture of the job's QRhi, with its mips when asked. The ticket the
// consumer (render thread) and the job thread share.
// ABI 43 (N5.2g, D9 point 2 consumer (a)): or a field job: a field recipe (field_recipe.h) recorded on the job queue by
// the shared FieldRecorder, its input photo uploaded by the job from `pixels` (null: the recipe samples none), its outputs
// (one to kMaxFieldOutputs) published together under consecutive ids. Everything else (the latch, cancellation, release,
// teardown) is the upload's.
class UploadJob
{
public:
    UploadJob(const QByteArray &name, quint64 generation, const QSharedPointer<TextureImage> &pixels,
              std::shared_ptr<JobNotifier> notifier);
    UploadJob(const QByteArray &name, quint64 generation, const QSharedPointer<TextureImage> &pixels,
              std::shared_ptr<const FieldRecipe> recipe, std::shared_ptr<JobNotifier> notifier);
    ~UploadJob();
    UploadJob(const UploadJob &) = delete;
    UploadJob &operator=(const UploadJob &) = delete;

    const QByteArray name;     // the item's texture
    const quint64 generation;  // the image's (ModeTexture::generation)
    const QSize size;
    const bool mips;
    const ModeTextureFormat format; // ABI 33: the image's (its output texture's format)
    const std::shared_ptr<const FieldRecipe> recipe; // ABI 43: a field job's (null: an upload)
    QByteArray label;          // ABI 92: what a field is for (StreamSource::setLabel), set before it is submitted

    // ABI 43: the outputs it publishes (an upload one, a field job its recipe's), and output `index`'s id once published.
    int outputCount() const;
    quint64 outputIdOf(int index) const;

    JobState state() const { return JobState(m_state.loadAcquire()); }

    // Job thread.
    bool start();                          // queued -> running; false: cancelled or abandoned before it ran
    bool publish();                        // running -> done (after the output is written); false: cancelled meanwhile
    void fail(const QString &error);       // queued or running -> failed; the pixels are kept for the in-frame form
    void abandon();                        // queued or running -> abandoned (the service stops)
    QSharedPointer<TextureImage> pixels() const; // the input, until dropped
    void dropPixels();                     // the upload is recorded: the core's copy goes (the job's success path only)
    void notifyFinished();                 // the notifier, once (after publish or fail)

    // Consumer.
    enum class Cancelled { Pending, Published, Over };
    // queued or running -> cancelled (Pending: the job drops whatever it makes); done: Published (the output is the
    // consumer's to release); failed, cancelled or abandoned: Over.
    Cancelled cancel();
    // After failed: the pixels for the in-frame form (null when they were dropped).
    QSharedPointer<TextureImage> takePixels();

    // The output, written by the job thread before publish() (read after state() == Done).
    quint64 outputId = 0;
    quint64 nativeImage = 0;   // VkImage
    int nativeLayout = 0;      // VkImageLayout the job left it in
    qint64 outputBytes = 0;    // every level (a field job: every output)
    JobOutput fieldOutputs[kMaxFieldOutputs]; // ABI 43: a field job's, in its recipe's output order (outputId the first)
    QList<QByteArray> pipelines;              // ABI 93: a field job's: what made them (FieldOutputs::pipelines)
    QString error;             // failed: why

    // Times (ns on one monotonic clock): submitted (consumer), started, recorded (submitted to the GPU), completed (the
    // GPU wait returned), published or finished.
    qint64 submittedNs = 0;
    qint64 startedNs = 0;
    qint64 recordedNs = 0;
    qint64 completedNs = 0;
    qint64 finishedNs = 0;
    // Every field: only once the job thread's own edge is set (done, failed, abandoned: written before it), or on the
    // job thread itself.
    QJsonObject toJson() const;
    // Audit N38 L2: what any thread may read while the job thread may be writing its fields (the job in flight): its
    // constant fields and its atomic state only.
    QJsonObject briefJson() const;

private:
    QAtomicInteger<int> m_state { int(JobState::Queued) };
    mutable QMutex m_pixelsMutex;
    QSharedPointer<TextureImage> m_pixels;
    std::shared_ptr<JobNotifier> m_notifier;
    QAtomicInteger<int> m_notified { 0 };
};

// ABI 88: what one prime thread compiles with. Every call but stateJson() is made on that thread.
class PrimeBackend
{
public:
    virtual ~PrimeBackend() = default;
    virtual bool setUp(QString *error) = 0;
    // ABI 92: a listed recipe's shaders found and what they ask checked against the device (PrimeWorkshop::supply).
    virtual bool supply(ListedUnit *unit, QString *why) = 0;
    virtual bool prime(const PipelineRecipe &recipe, bool *skipped, QString *error) = 0; // as JobBackend::prime
    // ABI 93: no list waits any more: whatever this thread held for them alone goes.
    virtual void endLists() {}
    virtual void save() {}      // as JobBackend::save, its own file; never called after a device loss
    virtual void tearDown() = 0; // one prime thread at a time, the job thread gone
    virtual QJsonObject stateJson() const = 0;
};

// What does the work, on the job thread only.
class JobBackend
{
public:
    virtual ~JobBackend() = default;
    // At the first job. False with the reason: the service fails closed.
    virtual bool setUp(QString *error) = 0;
    // Records the upload (and mips), submits, drops the job's pixels (job.dropPixels()) and waits for its own GPU work.
    // True: the output exists under `id` (job.outputId, nativeImage, nativeLayout, outputBytes written). False with the
    // reason: nothing exists under `id` and the pixels are kept unless the upload was submitted.
    // ABI 43: a field job (job.recipe) records its recipe instead; true: its outputs exist under `id` to `id` +
    // outputCount() - 1 (job.fieldOutputs written, outputId the first); false: none of them exists.
    virtual bool upload(UploadJob &job, quint64 id, QString *error) = 0;
    // An output nobody will sample: destroyed (after flush(), its memory is free).
    virtual void destroy(quint64 id) = 0;
    // After destroys: the backend's deferred releases run (the job QRhi's finish()).
    virtual void flush() = 0;
    // ABI 88: what it compiled since the last save goes to its file (JobService::windowGone, the job thread at rest); a
    // backend without a file does nothing.
    virtual void save() {}
    // Every output it holds and itself go (the service stops).
    virtual void tearDown() = 0;
    // The service's stop() was asked (any thread, before the join): the job in flight will be abandoned. The QRhi
    // backend has nothing to do (its GPU wait ends by itself); the scripted one opens its held "GPU wait".
    virtual void stopping() {}
    // Audit N38 L1, job thread: the device was found lost (an upload's completion edge returned it). The service then
    // fails closed: the job fails, every later job fails at once and its consumer runs the in-frame form.
    virtual bool deviceLost() const { return false; }
    // N3.6, checkpoint audit 11 L2 (any thread, before the service's stop): the device was found lost outside the job
    // thread (its window's QRhi reported it). deviceLost() is true afterwards: no job touches it, the teardown saves
    // nothing of it.
    virtual void markDeviceLost() {}
    // ABI 59: a warm unit's twin made and released on the backend's QRhi (pipeline_prime.h PrimeWorkshop). True: its
    // create succeeded (the driver compiled it); false with the reason, `skipped` when no twin alike could be made.
    virtual bool prime(const PipelineRecipe &, bool *skipped, QString *error)
    {
        *skipped = true;
        *error = QStringLiteral("this backend primes nothing");
        return false;
    }
    // ABI 88: whether it uploads. False on a device whose graphics family has one queue: the service then has its prime
    // threads only, no job thread is ever started and every upload runs in its in-frame form.
    virtual bool uploads() const { return true; }
    // ABI 88: the prime threads this backend can serve (0: the job thread primes), and what one of them works with
    // (GUI or render thread; it is set up, used and torn down on its own thread).
    virtual int primeThreads() const { return 0; }
    virtual std::unique_ptr<PrimeBackend> createPrimeBackend(int) { return {}; }
    virtual QJsonObject stateJson() const = 0;
};

// The prime threads a device asks queues for: a quarter of the processor's threads, one to three.
int primeThreadsWanted();

// The product's backend: a QRhi on the module's VkDevice and the job queue (D9 as built point 1).
struct JobDevice
{
    QVulkanInstance *instance = nullptr;
    quint64 physicalDevice = 0; // VkPhysicalDevice
    quint64 device = 0;         // VkDevice
    quint32 family = 0;         // Qt's graphics family
    bool uploads = true;        // ABI 88: the graphics family has a job queue
    quint32 queueIndex = 1;     // the job queue
    // ABI 88: one queue for each prime thread, on which nothing is submitted: of the graphics family after the job
    // queue, or of another family when that one has none to spare (AMD's and Intel's usually has one queue in all).
    int primeQueues = 0;
    quint32 primeFamily = 0;
    quint32 firstPrimeQueue = 2;
    bool debugMarkers = false;  // validation loaded: the job QRhi names its objects
    // N3.6 (pipeline_cache.h): the core's pipeline cache file and the device it must have been made on. The job QRhi
    // loads it when it is created and saves it at its orderly teardown (not after a device loss).
    PipelineCacheIdentity cacheIdentity;
    QString cacheFile;
};
std::unique_ptr<JobBackend> createRhiUploadBackend(const JobDevice &device);
// A QRhi of the core's own on the module's device and one of its queues, the pipeline cache file it starts from loaded
// (empty: none); null with the reason. `facts`: the report (create_ms, the queue, pipeline_cache_load); `fileBytes`: the
// size of the blob the file held; `functions`: the device's, looked up here once for the thread's life (the instance's
// table of them is every window's, and this is where threads take turns at it).
std::unique_ptr<QRhi> createServiceRhi(const JobDevice &device, quint32 family, quint32 queueIndex,
                                       const QString &cacheFile, QJsonObject *facts, qsizetype *fileBytes,
                                       QVulkanDeviceFunctions **functions, QString *error);

// Process-wide counts (the destruction barrier's reading, lifecycle proofs).
struct JobCounts
{
    int services = 0;      // services alive
    int threads = 0;       // job threads running
    int queued = 0;        // jobs queued
    int running = 0;       // jobs the job thread is running
    int images = 0;        // outputs the services hold (published, not yet released)
    qint64 imageBytes = 0;
    int releasesPending = 0; // releases asked for and not yet done
    qint64 wakeups = 0;    // returns from the park, every service
};
JobCounts jobCounts();
QJsonObject jobCountsJson();

class JobService
{
public:
    // GUI thread (the device's creation): a service over `backend`, registered under `key` (the VkDevice; 0: not
    // registered, the self-test's).
    static std::shared_ptr<JobService> create(std::unique_ptr<JobBackend> backend, quint64 key, const QString &label);
    // Any thread: the service of this VkDevice (null: none, or stopped).
    static std::shared_ptr<JobService> forDevice(quint64 device);
    ~JobService();
    JobService(const JobService &) = delete;
    JobService &operator=(const JobService &) = delete;

    // Any thread (the consumer: the render thread). Queues the job and wakes the thread (started at the first job).
    // False when the service failed or stopped: the consumer runs the in-frame form.
    bool submit(const std::shared_ptr<UploadJob> &job);
    // Any thread: an output nobody samples any more; the job thread destroys it at its next wake.
    void release(quint64 id);
    // ABI 59, the render thread (a content's build): a batch of warm units to prime (started at the first, like a job).
    // False when the service failed or stopped, or the thread could not start: the units are created in-frame.
    bool submitPrimes(const std::shared_ptr<PrimeBatch> &batch);
    // The batch's owner released it (PrimeBatch::release first): it leaves the queue now; a unit in flight ends alone.
    void dropPrimes(const std::shared_ptr<PrimeBatch> &batch);
    // ABI 92, any thread: a list for the prime threads. False: the service failed or stopped, or has fewer than two.
    bool submitList(const std::shared_ptr<RecipeList> &list);
    // Its owner wants no more of it (RecipeList::drop is called here); a recipe in flight ends alone.
    void dropList(const std::shared_ptr<RecipeList> &list);
    // The thread that destroys the device (GUI). Abandons, destroys every output, tears the backend down, joins.
    // Idempotent; the service refuses jobs afterwards.
    QJsonObject stop();
    // ABI 88, the GUI thread: the window whose contents used this service is gone, its QRhi too, and the device is kept
    // for the next window (keepWindowDevice). What was the window's goes: queued jobs are abandoned, the job in flight is
    // cancelled, primes not begun are abandoned, every output is destroyed on the job thread, and the files are written if
    // something was compiled. The threads, their QRhis and their caches stay. Waits for that at most `waitMs`, and never
    // for a compile (seconds): a prime thread ends its unit, then writes. False: the service failed or stopped.
    bool windowGone(int waitMs);
    // Nothing of an earlier window is in the next one's way: no upload, no output, and no compile on the job thread (it
    // would hold the next window's uploads). A prime thread's compile is in nobody's way: the next window profits by it.
    bool freeForAWindow() const;
    // The render thread, a warm unit's wait (ModeContent::primeHolds): how long no unit of any batch has been compiling,
    // from `sinceNs` (the wait's begin) at the earliest. 0 while one compiles, however long it takes.
    qint64 idlePrimeNs(qint64 sinceNs, qint64 nowNs) const;
    // N3.6, checkpoint audit 11 L2: the device's destruction, before stop(), for a device its window found lost (the
    // backend's markDeviceLost; the stop record's told_device_lost and device_lost say so).
    void deviceWasLost();
    // ABI 88: false when it only compiles (JobBackend::uploads); submit() then refuses every job.
    bool uploads() const { return m_backend->uploads(); }
    bool failed() const { return m_failed.loadAcquire() != 0; }
    bool stopped() const { return m_stopped.loadAcquire() != 0; }

    // A harness's wait (GUI thread, never the render thread): until nothing is queued, running or waiting for release,
    // or the timeout. True when idle.
    bool waitIdle(int timeoutMs);
    QJsonObject stateJson(bool withLog) const;
    // Every registered service (the devices'): their states; the harness's wait for all of them.
    static QJsonArray allStatesJson(bool withLog);
    static bool waitAllIdle(int timeoutMs);
    QString label() const { return m_label; }

    // The job thread's body (JobThread::run).
    void threadMain();
    // ABI 88: a prime thread's body (PrimeThread::run).
    struct Primer;
    void primeThreadMain(Primer *primer);
    // The self-test's control (GUI thread, before the first job): the thread's start fails (audit N38 L3).
    void failThreadStartForTest()
    {
        QMutexLocker lock(&m_mutex);
        m_failThreadStart = true;
    }

private:
    JobService(std::unique_ptr<JobBackend> backend, quint64 key, const QString &label);
    // Under m_mutex: the thread started at the first job; false when it is not running (the service then fails closed).
    bool startThread();
    // Under m_mutex (submit, submitPrimes): the first submission starts the thread; false: the service failed closed.
    bool startedLocked();
    // Job thread: the backend set up at its first use; false with the reason (the service fails closed).
    bool backendReady(QString *error);
    void runJob(const std::shared_ptr<UploadJob> &job);
    // ABI 59, under m_mutex: whether a batch has a unit to prime (released and spent batches leave the queue), and the
    // next unit (its batch moved to the back) whose shaders no prime thread compiles now.
    bool primeWorkLocked();
    std::shared_ptr<PrimeBatch> takePrimeLocked(qsizetype *unit);
    void runPrime(const std::shared_ptr<PrimeBatch> &batch, qsizetype unit, Primer *primer = nullptr);
    // ABI 92, under m_mutex: whether a list has a recipe to compile (spent ones leave the queue); the next one, when a
    // list may run now; every list dropped.
    bool listWorkLocked();
    std::shared_ptr<RecipeList> takeListedLocked(ListedUnit *unit);
    void dropListsLocked();
    // A prime thread, its lock released: the recipe's shaders found, then its twin.
    void runListed(const std::shared_ptr<RecipeList> &list, ListedUnit unit, Primer *primer);
    QList<size_t> compilingLocked() const;
    // ABI 88, under m_mutex: as many prime threads as units wait for one, up to the backend's; how many serve (none: the
    // job thread primes); whether one still has a file to write that no compile holds back.
    void startPrimersLocked();
    void giveBackPrimesLocked();
    int primersServingLocked() const;
    bool primersSavingLocked() const;
    QJsonArray primersJsonLocked() const;
    void runReleases(const QList<quint64> &ids, bool counted = true);
    void logJob(const UploadJob &job);
    bool idleLocked() const;

    std::unique_ptr<JobBackend> m_backend;
    const quint64 m_key;
    const QString m_label;
    std::unique_ptr<JobThread> m_thread;

    mutable QMutex m_mutex;                      // guards the members below
    QWaitCondition m_wake;                       // the job thread's park
    QWaitCondition m_idle;                       // the harness's waitIdle
    QList<std::shared_ptr<UploadJob>> m_queue;
    QList<quint64> m_releases;
    QList<quint64> m_orphans;                    // ABI 88: a gone window's outputs (windowGone), no longer counted
    bool m_saveAsked = false;                    // ABI 88: windowGone's save, until it is done
    std::shared_ptr<UploadJob> m_running;
    QList<std::shared_ptr<PrimeBatch>> m_primes; // ABI 59: batches with units to prime, taken in turn
    std::shared_ptr<PrimeBatch> m_primeRunning;  // the job thread's own (no prime thread serves)
    QList<std::shared_ptr<RecipeList>> m_lists;  // ABI 92: in the order they came
    QList<std::shared_ptr<Primer>> m_primers;    // ABI 88: the prime threads started, for the service's life
    QWaitCondition m_primeWake;                  // their park
    QAtomicInteger<int> m_priming { 0 };         // ABI 88: the units compiling now (idlePrimeNs, read without the lock)
    QAtomicInteger<qint64> m_primeEndedNs { 0 }; // and when the last one ended (written before m_priming falls)
    qint64 m_primed = 0;
    qint64 m_primeSkipped = 0;
    qint64 m_primeFailed = 0;
    qint64 m_primeNs = 0;
    qint64 m_primeMaxNs = 0;
    qint64 m_primeBatches = 0;
    qint64 m_listed[3] = {};                     // ABI 92: a list's recipes made, skipped and failed
    qint64 m_listedNs = 0;                       // the made ones' time
    bool m_quit = false;
    bool m_setUp = false;
    QString m_setUpError;
    QHash<quint64, qint64> m_images;             // outputs held: id -> bytes
    quint64 m_nextId = 0;
    QJsonArray m_log;                            // the last jobs (bounded)
    qint64 m_wakeups = 0;
    qint64 m_published = 0;
    qint64 m_failedJobs = 0;
    qint64 m_cancelled = 0;
    qint64 m_abandoned = 0;
    qint64 m_destroyed = 0;
    qint64 m_releasesDone = 0;
    QJsonObject m_stopRecord;

    bool m_toldDeviceLost = false;               // deviceWasLost() (audit 11 L2)
    bool m_started = false;                      // the thread was started (at the first job)
    bool m_failThreadStart = false;              // the self-test's control (L3)

    QAtomicInteger<int> m_failed { 0 };
    QAtomicInteger<int> m_stopped { 0 };
    QAtomicInteger<int> m_abandon { 0 };
    ThreadProbe m_probe;                         // D5.4 on the job thread: no Python thread state, never the GUI's
};

// ABI 92, any thread: a list for the compile threads of this process's running windows. One service takes it, the first
// that can; its ticket (0: none can, `why` says so). The answers stand until dropRecipeList, which ends the list too.
quint64 submitRecipeList(const QList<ListedRecipe> &recipes, QString *why);
QJsonObject recipeListJson(quint64 ticket);      // empty: no such ticket
void dropRecipeList(quint64 ticket);

// GPU-free: the service's thread, latch, cancellation and teardown under a scripted backend. `scriptJson` is a list of
// steps run in order on the calling (GUI) thread (tests/test_native_core_jobs.py documents them); the result is one JSON
// object with each step's observations. Never registered under a device.
QByteArray jobServiceSelfTestJson(const QByteArray &scriptJson);

// The monotonic clock the job times use (ns).
qint64 jobClockNs();

} // namespace srpss_core
