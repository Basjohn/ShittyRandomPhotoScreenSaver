// The job service under a scripted backend: job_service_harness.h has the contract.
#include "job_service_harness.h"

#include "job_service.h"
#include "mode_content.h" // TextureImage
#include "pipeline_prime.h"

#include <QtCore/QDeadlineTimer>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonObject>
#include <QtCore/QMutex>
#include <QtCore/QThread>
#include <QtCore/QWaitCondition>

namespace srpss_core {

namespace {

// A GPU-free backend whose "GPU wait" a script holds and releases, and whose next upload or set-up it can fail.
class ScriptedBackend final : public JobBackend
{
public:
    bool setUp(QString *error) override
    {
        QMutexLocker lock(&m_mutex);
        ++m_setUps;
        if (m_failSetUp) {
            *error = QStringLiteral("scripted set-up failure");
            return false;
        }
        return true;
    }

    bool upload(UploadJob &job, quint64 id, QString *error) override
    {
        {
            QMutexLocker lock(&m_mutex);
            if (m_failNext) {
                m_failNext = false;
                *error = QStringLiteral("scripted upload failure");
                return false; // nothing submitted: the pixels stay
            }
            if (m_loseNext) {
                // L1's control: the upload was submitted and its completion edge found the device lost.
                m_loseNext = false;
                m_lost = true;
                job.dropPixels();
                *error = QStringLiteral("the device was lost (scripted)");
                return false;
            }
        }
        // ABI 43: a field job needs pixels only when its recipe samples an input.
        const bool needsPixels = !job.recipe || !job.recipe->input.isEmpty();
        if (needsPixels && !job.pixels()) {
            *error = QStringLiteral("the job has no pixels");
            return false;
        }
        job.recordedNs = jobClockNs();
        job.dropPixels();
        QMutexLocker lock(&m_mutex);
        ++m_entered;
        m_changed.wakeAll();
        while (m_hold)
            m_changed.wait(&m_mutex); // the "GPU wait" the script holds
        if (job.recipe) {
            qint64 total = 0;
            for (int i = 0; i < job.outputCount(); ++i) {
                JobOutput &o = job.fieldOutputs[i];
                o.id = id + quint64(i);
                o.nativeImage = 0x2000 + o.id;
                o.nativeLayout = 1;           // VK_IMAGE_LAYOUT_GENERAL, a load-store image's
                o.bytes = job.recipe->outputBytes(i);
                total += o.bytes;
                m_outputs.insert(o.id, true);
            }
            job.outputId = id;
            job.nativeImage = job.fieldOutputs[0].nativeImage;
            job.nativeLayout = 1;
            job.outputBytes = total;
            ++m_fields;
            return true;
        }
        job.outputId = id;
        job.nativeImage = 0x1000 + id;
        job.nativeLayout = 7;
        job.outputBytes = modeTextureBytes(job.size, job.mips, job.format);
        m_outputs.insert(id, true);
        ++m_uploads;
        return true;
    }

    void destroy(quint64 id) override
    {
        QMutexLocker lock(&m_mutex);
        if (m_outputs.remove(id))
            ++m_destroyed;
    }

    void flush() override
    {
        QMutexLocker lock(&m_mutex);
        ++m_flushes;
    }

    void tearDown() override
    {
        QMutexLocker lock(&m_mutex);
        m_destroyedAtTearDown += int(m_outputs.size());
        m_outputs.clear();
        m_tornDown = true;
    }

    void save() override
    {
        QMutexLocker lock(&m_mutex);
        ++m_saves;
    }

    bool prime(const PipelineRecipe &recipe, bool *, QString *error) override
    {
        QMutexLocker lock(&m_mutex);
        ++m_entered;
        m_twice += recipe.key && m_compiling.contains(recipe.key) ? 1 : 0;
        m_compiling.append(recipe.key);
        m_order.append(double(recipe.key));
        m_mostAtOnce = qMax(m_mostAtOnce, int(m_compiling.size()));
        m_changed.wakeAll();
        while (m_hold || m_holdPrimes)
            m_changed.wait(&m_mutex);            // the "compile" the script holds
        m_compiling.removeOne(recipe.key);
        if (!m_refused.contains(recipe.key))
            return true;
        *error = QStringLiteral("scripted: the driver refused it");
        return false;
    }

    bool uploads() const override { return m_canUpload.loadAcquire() != 0; }
    void setUploads(bool on) { m_canUpload.storeRelease(on ? 1 : 0); }
    // ABI 88: the prime threads the script asks for; each compiles as the job thread would (the holds hold them too).
    int primeThreads() const override
    {
        QMutexLocker lock(&m_mutex);
        return m_primeThreads;
    }
    std::unique_ptr<PrimeBackend> createPrimeBackend(int) override
    {
        class Primer final : public PrimeBackend
        {
        public:
            explicit Primer(ScriptedBackend *owner) : m_owner(owner) {}
            bool setUp(QString *error) override
            {
                QMutexLocker lock(&m_owner->m_mutex);
                if (m_owner->m_failPrimeSetUp)
                    *error = QStringLiteral("scripted set-up failure");
                return !m_owner->m_failPrimeSetUp;
            }
            // A listed recipe's shaders "found": its key is the number its patch size carries (submit_list).
            bool supply(ListedUnit *unit, QString *why) override
            {
                unit->recipe.key = size_t(unit->recipe.patchControlPointCount);
                if (!unit->recipe.key)
                    *why = QStringLiteral("scripted: no pack holds its code");
                return unit->recipe.key != 0;
            }
            bool prime(const PipelineRecipe &recipe, bool *skipped, QString *error) override
            {
                return m_owner->prime(recipe, skipped, error);
            }
            void endLists() override
            {
                QMutexLocker lock(&m_owner->m_mutex);
                ++m_owner->m_listEnds;
            }
            void save() override
            {
                QMutexLocker lock(&m_owner->m_mutex);
                ++m_owner->m_primeSaves;
            }
            void tearDown() override
            {
                QMutexLocker lock(&m_owner->m_mutex);
                ++m_owner->m_primeTearDowns;
            }
            QJsonObject stateJson() const override { return {}; }

        private:
            ScriptedBackend *m_owner;            // the service's: it outlives its prime threads
        };
        return std::unique_ptr<PrimeBackend>(new Primer(this));
    }
    void setPrimeThreads(int count, bool failSetUp)
    {
        QMutexLocker lock(&m_mutex);
        m_primeThreads = count;
        m_failPrimeSetUp = failSetUp;
    }
    void refusePrime(size_t key)
    {
        QMutexLocker lock(&m_mutex);
        m_refused.append(key);
    }
    void holdPrimes(bool on)
    {
        QMutexLocker lock(&m_mutex);
        m_holdPrimes = on;
        m_changed.wakeAll();
    }

    void stopping() override
    {
        holdPrimes(false);
        hold(false); // the held "GPU wait" completes: the job in flight is then abandoned by the service
    }

    bool deviceLost() const override
    {
        QMutexLocker lock(&m_mutex);
        return m_lost;
    }
    void markDeviceLost() override
    {
        QMutexLocker lock(&m_mutex);
        m_lost = true;
    }
    void loseNext()
    {
        QMutexLocker lock(&m_mutex);
        m_loseNext = true;
    }

    QJsonObject stateJson() const override
    {
        QMutexLocker lock(&m_mutex);
        QJsonObject o;
        o.insert(QStringLiteral("kind"), QStringLiteral("scripted"));
        o.insert(QStringLiteral("set_ups"), m_setUps);
        o.insert(QStringLiteral("uploads"), m_uploads);
        o.insert(QStringLiteral("fields"), m_fields);   // ABI 43
        o.insert(QStringLiteral("outputs"), int(m_outputs.size()));
        o.insert(QStringLiteral("destroyed"), m_destroyed);
        o.insert(QStringLiteral("destroyed_at_teardown"), m_destroyedAtTearDown);
        o.insert(QStringLiteral("flushes"), m_flushes);
        o.insert(QStringLiteral("saves"), m_saves);     // ABI 88, as the four below
        o.insert(QStringLiteral("prime_saves"), m_primeSaves);
        o.insert(QStringLiteral("prime_tear_downs"), m_primeTearDowns);
        o.insert(QStringLiteral("most_at_once"), m_mostAtOnce);
        o.insert(QStringLiteral("compiled_twice_at_once"), m_twice);
        o.insert(QStringLiteral("compiled"), m_order);  // ABI 92: the keys as they began
        o.insert(QStringLiteral("list_ends"), m_listEnds);
        o.insert(QStringLiteral("torn_down"), m_tornDown);
        return o;
    }

    // The script's controls (GUI thread).
    void hold(bool on)
    {
        QMutexLocker lock(&m_mutex);
        m_hold = on;
        m_changed.wakeAll();
    }
    void failNext()
    {
        QMutexLocker lock(&m_mutex);
        m_failNext = true;
    }
    void failSetUp()
    {
        QMutexLocker lock(&m_mutex);
        m_failSetUp = true;
    }
    // Until `count` uploads have entered their GPU wait, or the timeout.
    bool waitEntered(int count, int timeoutMs)
    {
        QDeadlineTimer deadline(timeoutMs);
        QMutexLocker lock(&m_mutex);
        while (m_entered < count) {
            if (!m_changed.wait(&m_mutex, deadline))
                break;
        }
        return m_entered >= count;
    }

private:
    mutable QMutex m_mutex;
    QWaitCondition m_changed;
    bool m_hold = false;
    bool m_failNext = false;
    bool m_loseNext = false;
    bool m_lost = false;
    bool m_failSetUp = false;
    int m_entered = 0;
    int m_setUps = 0;
    int m_uploads = 0;
    int m_fields = 0;                            // ABI 43: field jobs run
    int m_destroyed = 0;
    int m_destroyedAtTearDown = 0;
    int m_flushes = 0;
    int m_saves = 0;                             // ABI 88, to m_twice
    QAtomicInt m_canUpload { 1 };
    int m_primeThreads = 0;
    bool m_failPrimeSetUp = false;
    bool m_holdPrimes = false;
    int m_primeSaves = 0;
    int m_primeTearDowns = 0;
    int m_mostAtOnce = 0;
    int m_twice = 0;
    QList<size_t> m_compiling;
    QList<size_t> m_refused;                     // the keys whose compile fails
    int m_listEnds = 0;
    QJsonArray m_order;
    bool m_tornDown = false;
    QHash<quint64, bool> m_outputs;
};

// ABI 93: a list's entry as a file would give it. `key` (0 to 32): its shaders' once the scripted backend supplies it.
ListedRecipe scriptedEntry(int key)
{
    PipelineRecipe recipe;
    recipe.usable = true;
    recipe.patchControlPointCount = key;
    for (const int type : { int(QRhiShaderStage::Vertex), int(QRhiShaderStage::Fragment) }) {
        RecipeStage stage;
        stage.type = type;
        stage.code = QByteArray(32, char(type));
        recipe.stages.append(stage);
    }
    const QByteArray bytes = recipeBytes(recipe);
    return { recipeKey(bytes), bytes, { QByteArrayLiteral("a pack") } };
}

class CountingNotifier final : public JobNotifier
{
public:
    void jobFinished() override { calls.fetchAndAddRelaxed(1); }
    QAtomicInteger<int> calls { 0 };
};

} // namespace

QByteArray jobServiceSelfTestJson(const QByteArray &scriptJson)
{
    QJsonObject out;
    const QJsonDocument document = QJsonDocument::fromJson(scriptJson);
    if (!document.isArray()) {
        out.insert(QStringLiteral("error"), QStringLiteral("the script is a JSON list of steps"));
        return QJsonDocument(out).toJson(QJsonDocument::Compact);
    }
    auto *backend = new ScriptedBackend;
    std::shared_ptr<JobService> service = JobService::create(std::unique_ptr<JobBackend>(backend), 0,
                                                             QStringLiteral("self-test"));
    const std::shared_ptr<CountingNotifier> notifier = std::make_shared<CountingNotifier>();
    QHash<QString, std::shared_ptr<UploadJob>> jobs;
    QHash<QString, std::shared_ptr<PrimeBatch>> batches; // ABI 88
    QHash<QString, std::shared_ptr<RecipeList>> lists;   // ABI 92
    QJsonArray steps;
    for (const QJsonValue &value : document.array()) {
        const QJsonObject step = value.toObject();
        const QString op = step.value(QStringLiteral("op")).toString();
        const QString name = step.value(QStringLiteral("name")).toString();
        QJsonObject seen;
        seen.insert(QStringLiteral("op"), op);
        if (!name.isEmpty())
            seen.insert(QStringLiteral("name"), name);
        if (op == QLatin1String("submit")) {
            const int side = step.value(QStringLiteral("side")).toInt(4);
            const QSize size(side, side);
            const QByteArray pixels(qsizetype(side) * side * 4, char(step.value(QStringLiteral("fill")).toInt(7)));
            const auto image = QSharedPointer<TextureImage>::create(pixels, size,
                                                                     step.value(QStringLiteral("mips")).toBool());
            auto job = std::make_shared<UploadJob>(name.toLatin1(), quint64(step.value(QStringLiteral("generation"))
                                                                               .toInt(1)),
                                                   image, notifier);
            jobs.insert(name, job);
            seen.insert(QStringLiteral("submitted"), service->submit(job));
        } else if (op == QLatin1String("submit_field")) {
            // ABI 43: a field job of `outputs` 2 x 2 rgba16f outputs, sampling an input (with `pixels`) or none.
            auto recipe = std::make_shared<FieldRecipe>();
            const int outputs = qBound(1, step.value(QStringLiteral("outputs")).toInt(1), kMaxFieldOutputs);
            for (int i = 0; i < outputs; ++i) {
                FieldImage image;
                image.name = QByteArray("out") + QByteArray::number(i);
                image.format = QRhiTexture::RGBA16F;
                image.size = QSize(2, 2);
                recipe->images.append(image);
                FieldOutput output;
                output.image = i;
                output.texture = QByteArray("field") + QByteArray::number(i);
                recipe->outputs.append(output);
            }
            if (step.value(QStringLiteral("input")).toBool())
                recipe->input = QByteArrayLiteral("photo");
            QSharedPointer<TextureImage> image;
            if (step.value(QStringLiteral("pixels")).toBool(true) && !recipe->input.isEmpty())
                image = QSharedPointer<TextureImage>::create(QByteArray(64, 0), QSize(4, 4), false);
            auto job = std::make_shared<UploadJob>(name.toLatin1(), quint64(step.value(QStringLiteral("generation"))
                                                                               .toInt(1)),
                                                   image, std::shared_ptr<const FieldRecipe>(recipe), notifier);
            jobs.insert(name, job);
            seen.insert(QStringLiteral("submitted"), service->submit(job));
        } else if (op == QLatin1String("submit_primes")) {
            // ABI 88: a batch of `units` warm units, each compiled by the scripted backend (which `hold` and
            // `hold_primes` hold); or of one unit for each of `keys` (its shaders' key).
            PipelineRecipe recipe;
            recipe.usable = true;
            const QJsonArray keys = step.value(QStringLiteral("keys")).toArray();
            QList<PipelineRecipe> recipes;
            for (int i = 0; i < step.value(QStringLiteral("units")).toInt(qMax(1, int(keys.size()))); ++i) {
                recipe.key = size_t(keys.at(i).toInt(0));
                recipes.append(recipe);
            }
            auto batch = std::make_shared<PrimeBatch>(recipes, notifier, nullptr);
            batches.insert(name, batch);
            seen.insert(QStringLiteral("submitted"), service->submitPrimes(batch));
        } else if (op == QLatin1String("submit_list")) {
            // ABI 92: a list of one recipe for each of `keys`, a key known once it is supplied (0: nothing holds its
            // code). `unread` more stand before them whose bytes are another key's.
            QList<ListedRecipe> recipes(step.value(QStringLiteral("unread")).toInt(), scriptedEntry(1));
            for (ListedRecipe &recipe : recipes)
                recipe.recipe = scriptedEntry(2).recipe;
            for (const QJsonValue &key : step.value(QStringLiteral("keys")).toArray())
                recipes.append(scriptedEntry(key.toInt()));
            const auto list = std::make_shared<RecipeList>(recipes);
            lists.insert(name, list);
            seen.insert(QStringLiteral("submitted"), service->submitList(list));
        } else if (op == QLatin1String("drop_list")) {
            service->dropList(lists.value(name));
        } else if (op == QLatin1String("refuse_prime")) {
            backend->refusePrime(size_t(step.value(QStringLiteral("key")).toInt())); // ABI 93: its compile fails
        } else if (op == QLatin1String("idle_prime")) {
            // The wait's clock since `since_ms` ago (ModeContent::primeHolds), whole milliseconds.
            const qint64 now = jobClockNs();
            const qint64 since = now - qint64(step.value(QStringLiteral("since_ms")).toInt()) * 1000000;
            seen.insert(QStringLiteral("idle_ms"), double(service->idlePrimeNs(since, now) / 1000000));
        } else if (op == QLatin1String("window_gone")) {
            QElapsedTimer timer;
            timer.start();
            seen.insert(QStringLiteral("kept"), service->windowGone(step.value(QStringLiteral("wait_ms")).toInt(5000)));
            seen.insert(QStringLiteral("waited_ms"), double(timer.elapsed()));
        } else if (op == QLatin1String("prime_threads")) {
            // ABI 88: as many prime threads (before the first batch); `fail`: none can be set up.
            // `uploads` false: a device with one graphics queue (its service only compiles).
            backend->setUploads(step.value(QStringLiteral("uploads")).toBool(true));
            backend->setPrimeThreads(step.value(QStringLiteral("count")).toInt(2),
                                     step.value(QStringLiteral("fail")).toBool());
        } else if (op == QLatin1String("hold_primes")) {
            backend->holdPrimes(true);
        } else if (op == QLatin1String("go_primes")) {
            backend->holdPrimes(false);
        } else if (op == QLatin1String("hold")) {
            backend->hold(true);
        } else if (op == QLatin1String("go")) {
            backend->hold(false);
        } else if (op == QLatin1String("fail_next")) {
            backend->failNext();
        } else if (op == QLatin1String("fail_setup")) {
            backend->failSetUp();
        } else if (op == QLatin1String("lose_device")) {
            backend->loseNext();                 // audit N38 L1
        } else if (op == QLatin1String("device_was_lost")) {
            service->deviceWasLost();            // audit 11 L2: the device's destruction says so before the stop
        } else if (op == QLatin1String("fail_thread_start")) {
            service->failThreadStartForTest();   // audit N38 L3
        } else if (op == QLatin1String("running_state")) {
            // Audit N38 L2: the service's state while a job runs reports only its constant fields and state.
            const QJsonObject running = service->stateJson(false).value(QStringLiteral("running")).toObject();
            seen.insert(QStringLiteral("running_keys"), QJsonArray::fromStringList(running.keys()));
        } else if (op == QLatin1String("wait_entered")) {
            seen.insert(QStringLiteral("entered"), backend->waitEntered(step.value(QStringLiteral("count")).toInt(1),
                                                                        step.value(QStringLiteral("timeout_ms"))
                                                                            .toInt(5000)));
        } else if (op == QLatin1String("wait_idle")) {
            seen.insert(QStringLiteral("idle"), service->waitIdle(step.value(QStringLiteral("timeout_ms")).toInt(5000)));
        } else if (op == QLatin1String("cancel")) {
            const std::shared_ptr<UploadJob> job = jobs.value(name);
            const UploadJob::Cancelled result = job ? job->cancel() : UploadJob::Cancelled::Over;
            seen.insert(QStringLiteral("result"), result == UploadJob::Cancelled::Pending ? QStringLiteral("pending")
                                                  : result == UploadJob::Cancelled::Published
                                                      ? QStringLiteral("published")
                                                      : QStringLiteral("over"));
            if (job && result == UploadJob::Cancelled::Published && step.value(QStringLiteral("release")).toBool(true)) {
                for (int i = 0; i < job->outputCount(); ++i)
                    service->release(job->outputIdOf(i)); // the consumer's duty for every output it was handed
            }
        } else if (op == QLatin1String("release")) {
            const std::shared_ptr<UploadJob> job = jobs.value(name);
            // ABI 43: "outputs" releases the first n of a field job's outputs (all by default).
            const int count = job ? qMin(job->outputCount(), step.value(QStringLiteral("outputs"))
                                                                  .toInt(job->outputCount()))
                                  : 0;
            for (int i = 0; i < count; ++i)
                service->release(job->outputIdOf(i));
        } else if (op == QLatin1String("take_pixels")) {
            const std::shared_ptr<UploadJob> job = jobs.value(name);
            seen.insert(QStringLiteral("pixels"), job && !job->takePixels().isNull());
        } else if (op == QLatin1String("rest")) {
            const qint64 before = jobCounts().wakeups;
            QThread::msleep(ulong(step.value(QStringLiteral("ms")).toInt(200)));
            seen.insert(QStringLiteral("wakeups_during_rest"), double(jobCounts().wakeups - before));
        } else if (op == QLatin1String("stop")) {
            seen.insert(QStringLiteral("stop"), service->stop());
            seen.insert(QStringLiteral("submit_after_stop"),
                        service->submit(std::make_shared<UploadJob>(
                            QByteArrayLiteral("late"), 99,
                            QSharedPointer<TextureImage>::create(QByteArray(64, 0), QSize(4, 4), false), notifier)));
        } else if (op != QLatin1String("state")) {
            seen.insert(QStringLiteral("error"), QStringLiteral("unknown op"));
        }
        // A job's fields are read only after the job thread's own edge (done, failed, abandoned: written before it);
        // otherwise (queued, running, or cancelled by the consumer while the job thread may still run it) its state and
        // whether it still holds its pixels.
        QJsonObject states;
        for (auto it = jobs.cbegin(); it != jobs.cend(); ++it) {
            const JobState state = it.value()->state();
            const bool settled = state == JobState::Done || state == JobState::Failed || state == JobState::Abandoned;
            QJsonObject j = settled ? it.value()->toJson() : QJsonObject();
            j.insert(QStringLiteral("state"), jobStateName(state));
            j.insert(QStringLiteral("pixels_held"), !it.value()->pixels().isNull());
            states.insert(it.key(), j);
        }
        seen.insert(QStringLiteral("jobs"), states);
        QJsonObject units;
        for (auto it = batches.cbegin(); it != batches.cend(); ++it) {
            QJsonArray list;
            for (qsizetype unit = 0; unit < it.value()->size(); ++unit)
                list.append(int(it.value()->state(unit)));   // PrimeState: 0 pending, 1 running, 2 primed, 5 abandoned
            units.insert(it.key(), list);
        }
        seen.insert(QStringLiteral("primes"), units);
        QJsonObject listed, packs;
        for (auto it = lists.cbegin(); it != lists.cend(); ++it) {
            listed.insert(it.key(), it.value()->toJson());
            packs.insert(it.key(), double(it.value()->packsHeld()));
        }
        seen.insert(QStringLiteral("lists"), listed);
        seen.insert(QStringLiteral("packs_held"), packs);
        seen.insert(QStringLiteral("free_for_a_window"), service->freeForAWindow());
        seen.insert(QStringLiteral("service"), service->stateJson(false));
        seen.insert(QStringLiteral("counts"), jobCountsJson());
        seen.insert(QStringLiteral("notified"), notifier->calls.loadRelaxed());
        steps.append(seen);
    }
    out.insert(QStringLiteral("steps"), steps);
    out.insert(QStringLiteral("final_stop"), service->stop());
    jobs.clear();
    batches.clear();
    lists.clear();
    service.reset();
    out.insert(QStringLiteral("counts_after"), jobCountsJson());
    return QJsonDocument(out).toJson(QJsonDocument::Compact);
}

} // namespace srpss_core
