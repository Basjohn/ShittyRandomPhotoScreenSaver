// Vulkan failing on purpose, for the checks: vulkan_harness.h has the contract.
#include "vulkan_harness.h"

#include "vulkan_context.h"

#include <QtCore/QAtomicInteger>
#include <QtCore/QMutex>
#include <QtGui/QVulkanFunctions>
#include <QtGui/QVulkanInstance>
// The device-function table Qt's QRhi submits through (QVulkanDeviceFunctionsPrivate::m_funcs), Qt6::GuiPrivate, pinned
// to PySide6's exact Qt like every QRhi use.
#include <QtGui/private/qvulkanfunctions_p.h>

#ifndef VK_NO_PROTOTYPES
#define VK_NO_PROTOTYPES // the module never links vulkan-1.lib (vulkan_context.cpp)
#endif
#include <vulkan/vulkan.h>

#ifdef Q_OS_WIN
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#elif defined(Q_OS_LINUX)
#if (!defined(__GNUC__) && !defined(__clang__)) || !defined(__x86_64__)
#error "Linux Vulkan table exchange requires GCC/Clang amd64"
#endif
static_assert(sizeof(void *) == 8 && __atomic_always_lock_free(sizeof(PFN_vkVoidFunction), nullptr),
              "Linux Vulkan function-pointer exchange must be lock-free");
#endif

namespace srpss_core {

namespace {

// The next `left` calls of one kind fail, and how many have so far. Any thread.
struct ForcedFailures
{
    QAtomicInt left { 0 };
    QAtomicInteger<qint64> forced { 0 };

    void set(int count) { left.storeRelease(count > 0 ? count : 0); }
    bool take()
    {
        int now = left.loadAcquire();
        while (now > 0 && !left.testAndSetOrdered(now, now - 1))
            now = left.loadAcquire();
        if (now <= 0)
            return false;
        forced.fetchAndAddRelaxed(1);
        return true;
    }
    QJsonObject toJson() const
    {
        QJsonObject o;
        o.insert(QStringLiteral("remaining"), left.loadAcquire());
        o.insert(QStringLiteral("forced"), double(forced.loadRelaxed()));
        return o;
    }
};
// N3.6, checkpoint audit 11 M2: creations that fail as vkCreateDevice failing (setDeviceCreateFailures).
ForcedFailures g_createFailures;
// ABI 90: lists of extensions that fail, and answers of one that say it grew (setExtensionListFailures).
ForcedFailures g_listFailures;
ForcedFailures g_listsIncomplete;

// QVulkanDeviceFunctions keeps its table in its one private member (d_ptr). An explicit instantiation may name a
// private member ([temp.spec.general]/6): the standard's way to reach it, with no guess at the class's layout.
struct DeviceFunctionsTable
{
    using type = QScopedPointer<QVulkanDeviceFunctionsPrivate> QVulkanDeviceFunctions::*;
    friend type deviceFunctionsTable(DeviceFunctionsTable);
};
template <typename Tag, typename Tag::type Member>
struct PrivateMember
{
    friend typename Tag::type deviceFunctionsTable(Tag) { return Member; }
};
template struct PrivateMember<DeviceFunctionsTable, &QVulkanDeviceFunctions::d_ptr>;

// M1: the armed loss. Written under g_lossMutex before the table's entry is exchanged (a full barrier), read by the
// replacement entry on any thread that submits through the device's table (Qt's render thread, the job thread).
QMutex &g_lossMutex = *new QMutex;
quint64 g_lossDevice = 0;                    // under g_lossMutex
PFN_vkVoidFunction *g_lossSlot = nullptr;    // the table's vkQueueSubmit entry (under g_lossMutex)
PFN_vkQueueSubmit g_lossOriginal = nullptr;  // the driver's (the entry's value before it was exchanged)
PFN_vkQueueWaitIdle g_lossWaitIdle = nullptr; // the driver's, for the queue the loss answers
QAtomicInteger<quintptr> g_lossQueue { 0 };   // Qt's queue (VkQueue)
QAtomicInt g_lossArmed { 0 };                // 0 off, 1 the next submit, 2 every submit (sticky)
QAtomicInt g_lossSticky { 0 };
QAtomicInteger<qint64> g_lossInjected { 0 };
QAtomicInteger<qint64> g_lossForwarded { 0 };

VKAPI_ATTR VkResult VKAPI_CALL lossQueueSubmit(VkQueue queue, uint32_t submitCount, const VkSubmitInfo *submits,
                                               VkFence fence)
{
    if (reinterpret_cast<quintptr>(queue) == g_lossQueue.loadAcquire()) {
        const int armed = g_lossArmed.loadAcquire();
        if (armed == 2 || (armed == 1 && g_lossArmed.testAndSetOrdered(1, 0))) {
            g_lossInjected.fetchAndAddRelaxed(1);
            // A lost device has no work left; this one is alive, and QRhi skips its waits after a loss, so the queue's
            // earlier frames are let finish here (the submitting thread holds the queue) before Qt tears them down.
            if (g_lossWaitIdle)
                g_lossWaitIdle(queue);
            return VK_ERROR_DEVICE_LOST; // nothing submitted, as the driver does for a lost device
        }
    }
    g_lossForwarded.fetchAndAddRelaxed(1);
    return g_lossOriginal(queue, submitCount, submits, fence);
}

// Under g_lossMutex: the table's entry back to the driver's (the device is going, or another is armed).
void restoreLossSlotLocked()
{
    if (g_lossSlot && g_lossOriginal) {
#ifdef Q_OS_LINUX
        __atomic_exchange_n(g_lossSlot, reinterpret_cast<PFN_vkVoidFunction>(g_lossOriginal), __ATOMIC_SEQ_CST);
#else
        InterlockedExchangePointer(reinterpret_cast<PVOID volatile *>(g_lossSlot),
                                   reinterpret_cast<PVOID>(g_lossOriginal));
#endif
    }
    g_lossArmed.storeRelease(0);
    g_lossQueue.storeRelease(0);
    g_lossSlot = nullptr;
    g_lossDevice = 0;
}

} // namespace

void disarmSubmitLoss(quint64 device)
{
    QMutexLocker lock(&g_lossMutex);
    if (g_lossDevice == device)
        restoreLossSlotLocked();
}

bool injectSubmitLoss(quint64 device, quint32 family, bool sticky, QString *error)
{
    QVulkanInstance *instance = processVulkanInstance();
    if (!instance || !device) {
        *error = QStringLiteral("no Vulkan device of the module's");
        return false;
    }
    QMutexLocker lock(&g_lossMutex);
    if (g_lossDevice && g_lossDevice != device) {
        *error = QStringLiteral("another device's loss is armed");
        return false;
    }
    const VkDevice dev = reinterpret_cast<VkDevice>(quintptr(device));
    QVulkanDeviceFunctions *df = instance->deviceFunctions(dev); // the one Qt's QRhi holds (cached per device)
    QVulkanFunctions *f = instance->functions();
    if (!df || !f) {
        *error = QStringLiteral("the instance has no function table for the device");
        return false;
    }
    if (!g_lossSlot) {
        // The entry QVulkanDeviceFunctionsPrivate resolved for vkQueueSubmit (it resolves every entry through the
        // instance's vkGetDeviceProcAddr), found by value: exactly one entry must hold it.
        const PFN_vkVoidFunction real = f->vkGetDeviceProcAddr(dev, "vkQueueSubmit");
        QVulkanDeviceFunctionsPrivate *table = (df->*deviceFunctionsTable(DeviceFunctionsTable())).data();
        if (!real || !table) {
            *error = QStringLiteral("vkQueueSubmit did not resolve");
            return false;
        }
        const int entries = int(sizeof(table->m_funcs) / sizeof(table->m_funcs[0]));
        PFN_vkVoidFunction *slot = nullptr;
        int matches = 0;
        for (int i = 0; i < entries; ++i) {
            if (table->m_funcs[i] == real) {
                slot = &table->m_funcs[i];
                ++matches;
            }
        }
        if (matches != 1) {
            *error = QStringLiteral("vkQueueSubmit is %1 of the table's %2 entries, not one").arg(matches).arg(entries);
            return false;
        }
        VkQueue queue = VK_NULL_HANDLE;
        df->vkGetDeviceQueue(dev, family, 0, &queue);
#ifdef Q_OS_LINUX
        auto waitIdle = reinterpret_cast<PFN_vkQueueWaitIdle>(f->vkGetDeviceProcAddr(dev, "vkQueueWaitIdle"));
        if (reinterpret_cast<quintptr>(slot) % alignof(PFN_vkVoidFunction) || !queue || !waitIdle) {
            *error = QStringLiteral("Linux loss injection needs an aligned table slot, actual queue and vkQueueWaitIdle");
            return false;
        }
#endif
        g_lossOriginal = reinterpret_cast<PFN_vkQueueSubmit>(real);
#ifdef Q_OS_LINUX
        g_lossWaitIdle = waitIdle;
#else
        g_lossWaitIdle = reinterpret_cast<PFN_vkQueueWaitIdle>(f->vkGetDeviceProcAddr(dev, "vkQueueWaitIdle"));
#endif
        g_lossQueue.storeRelease(reinterpret_cast<quintptr>(queue));
        g_lossSlot = slot;
        g_lossDevice = device;
#ifdef Q_OS_LINUX
        __atomic_exchange_n(slot, reinterpret_cast<PFN_vkVoidFunction>(&lossQueueSubmit), __ATOMIC_SEQ_CST);
#else
        InterlockedExchangePointer(reinterpret_cast<PVOID volatile *>(slot), reinterpret_cast<PVOID>(&lossQueueSubmit));
#endif
    }
    g_lossSticky.storeRelease(sticky ? 1 : 0);
    g_lossArmed.storeRelease(sticky ? 2 : 1);
    return true;
}

QJsonObject submitLossJson()
{
    QJsonObject o;
    {
        QMutexLocker lock(&g_lossMutex);
        o.insert(QStringLiteral("device"), QString::number(g_lossDevice));
        o.insert(QStringLiteral("table_entry_replaced"), g_lossSlot != nullptr);
    }
    o.insert(QStringLiteral("armed"), g_lossArmed.loadAcquire() != 0);
    o.insert(QStringLiteral("sticky"), g_lossSticky.loadAcquire() != 0);
    o.insert(QStringLiteral("injected"), double(g_lossInjected.loadRelaxed()));
    o.insert(QStringLiteral("forwarded"), double(g_lossForwarded.loadRelaxed()));
    return o;
}

void setDeviceCreateFailures(int count)
{
    g_createFailures.set(count);
}

QJsonObject deviceCreateFailuresJson()
{
    return g_createFailures.toJson();
}

void setExtensionListFailures(int failures, int incomplete)
{
    if (failures >= 0)
        g_listFailures.set(failures);
    if (incomplete >= 0)
        g_listsIncomplete.set(incomplete);
}

QJsonObject extensionListFailuresJson()
{
    QJsonObject o;
    o.insert(QStringLiteral("failures"), g_listFailures.toJson());
    o.insert(QStringLiteral("incomplete"), g_listsIncomplete.toJson());
    return o;
}

bool submitValidationMessage(const QByteArray &id, const QByteArray &text)
{
    QVulkanInstance *instance = processVulkanInstance();
    if (!instance)
        return false;
    const auto submit = reinterpret_cast<PFN_vkSubmitDebugUtilsMessageEXT>(
        instance->getInstanceProcAddr("vkSubmitDebugUtilsMessageEXT"));
    if (!submit)
        return false;
    VkDebugUtilsMessengerCallbackDataEXT data = {};
    data.sType = VK_STRUCTURE_TYPE_DEBUG_UTILS_MESSENGER_CALLBACK_DATA_EXT;
    data.pMessageIdName = id.constData();
    data.pMessage = text.constData();
    submit(instance->vkInstance(), VK_DEBUG_UTILS_MESSAGE_SEVERITY_ERROR_BIT_EXT,
           VK_DEBUG_UTILS_MESSAGE_TYPE_VALIDATION_BIT_EXT, &data);
    return true;
}

bool takeDeviceCreateFailure()
{
    return g_createFailures.take();
}

bool takeExtensionListFailure()
{
    return g_listFailures.take();
}

bool takeExtensionListIncomplete()
{
    return g_listsIncomplete.take();
}

} // namespace srpss_core
