#include "pipeline_prepare.h"

#include "job_service.h"
#include "pipeline_recipe.h"
#include "vulkan_context.h"

#include <rhi/qrhi.h>
#include <rhi/qrhi_platform.h>

#include <QtCore/QElapsedTimer>
#include <QtCore/QThread>

#include <memory>

namespace srpss_core {

namespace {

struct Preparer                               // the members go from the last to the first
{
    const QThread *thread = nullptr;
    QJsonObject head;
    std::unique_ptr<VulkanDevice> device;     // none: the Null backend's
    std::unique_ptr<QRhi> rhi;
    std::unique_ptr<PrimeWorkshop> workshop;
};

Preparer *g_preparer = nullptr;               // of the thread that opened it; one left open goes with its process

bool mine(QString *error)
{
    if (!g_preparer) {
        *error = QStringLiteral("no preparer is open");
        return false;
    }
    if (g_preparer->thread != QThread::currentThread()) {
        *error = QStringLiteral("the preparer is another thread's");
        return false;
    }
    return true;
}

bool openVulkan(Preparer *preparer, QString *error)
{
    DeviceAdmission admission;
    if (!processVulkanInstance()) {
        *error = QStringLiteral("no Vulkan process instance: it is made before the preparer");
        return false;
    }
    if (!admitDevice(&admission, error))
        return false;
    preparer->device = VulkanDevice::create(admission, error);
    if (!preparer->device)
        return false;
    JobDevice on;
    on.instance = processVulkanInstance();
    on.physicalDevice = preparer->device->physicalDevice();
    on.device = preparer->device->device();
    QJsonObject facts;
    qsizetype fileBytes = 0;
    QVulkanDeviceFunctions *functions = nullptr;
    preparer->rhi = createServiceRhi(on, preparer->device->family(), 0, QString(), &facts, &fileBytes, &functions,
                                     error);
    if (!preparer->rhi)
        return false;
    preparer->workshop = std::make_unique<PrimeWorkshop>(preparer->rhi.get(), functions);
    preparer->head = pipelineHeadJson(on.device);
    return true;
}

bool openNull(Preparer *preparer, QString *error)
{
    QRhiNullInitParams params;
    preparer->rhi.reset(QRhi::create(QRhi::Null, &params));
    if (!preparer->rhi) {
        *error = QStringLiteral("no Null QRhi");
        return false;
    }
    preparer->workshop = std::make_unique<PrimeWorkshop>(preparer->rhi.get(), nullptr);
    preparer->head.insert(QStringLiteral("backend"), QStringLiteral("null"));
    return true;
}

} // namespace

QJsonObject openPipelinePreparer(bool nullBackend, QString *error)
{
    if (g_preparer)
        return mine(error) ? g_preparer->head : QJsonObject();
    auto preparer = std::make_unique<Preparer>();
    preparer->thread = QThread::currentThread();
    if (!(nullBackend ? openNull(preparer.get(), error) : openVulkan(preparer.get(), error)))
        return {};
    g_preparer = preparer.release();
    return g_preparer->head;
}

bool prepareRecipe(const ListedRecipe &listed, PreparedRecipe *out, QString *error)
{
    if (!mine(error))
        return false;
    *out = {};
    PipelineRecipe recipe;
    if (!readListed(listed, &recipe, &out->why)
        || !g_preparer->workshop->supply(&recipe, listed.packs, &out->why))
        return true;
    QElapsedTimer timer;
    timer.start();
    bool skipped = false;
    const bool made = g_preparer->workshop->prime(recipe, &skipped, &out->why);
    out->ms = double(timer.nsecsElapsed()) / 1e6;
    g_preparer->rhi->finish();                // the twin's deferred releases: this QRhi has no frame
    out->state = made ? PrimeState::Primed : skipped ? PrimeState::Skipped : PrimeState::Failed;
    return true;
}

bool closePipelinePreparer(QString *error)
{
    if (!g_preparer)
        return true;
    if (!mine(error))
        return false;
    delete g_preparer;
    g_preparer = nullptr;
    return true;
}

} // namespace srpss_core
