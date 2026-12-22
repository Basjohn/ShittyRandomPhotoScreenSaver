#include "rhi_owned.h"

#include <QtCore/QHash>
#include <QtCore/QList>
#include <QtCore/QMutex>

namespace srpss_core {

namespace {

QMutex &g_ownedMutex = *new QMutex;
QHash<const QRhi *, int> &g_ownedLive = *new QHash<const QRhi *, int>; // under g_ownedMutex; an entry goes when its count reaches zero
int g_ownedTotal = 0;                 // under g_ownedMutex

} // namespace

void rhiOwnedAdopted(const QRhi *rhi)
{
    QMutexLocker lock(&g_ownedMutex);
    ++g_ownedLive[rhi];
    ++g_ownedTotal;
}

void rhiOwnedRetired(const QRhi *rhi)
{
    QMutexLocker lock(&g_ownedMutex);
    const auto it = g_ownedLive.find(rhi);
    if (it != g_ownedLive.end() && --it.value() <= 0)
        g_ownedLive.erase(it);
    --g_ownedTotal;
}

int rhiOwnedLive(const QRhi *rhi)
{
    QMutexLocker lock(&g_ownedMutex);
    return g_ownedLive.value(rhi, 0);
}

int rhiOwnedLiveTotal()
{
    QMutexLocker lock(&g_ownedMutex);
    return g_ownedTotal;
}

namespace {
struct KeptReadback
{
    std::shared_ptr<void> owner;
    ReadbackDone done = nullptr;
};
QMutex &g_keptMutex = *new QMutex;
QList<KeptReadback> &g_kept = *new QList<KeptReadback>; // under g_keptMutex
} // namespace

void keepReadbackUntilDone(std::shared_ptr<void> owner, ReadbackDone done)
{
    QMutexLocker lock(&g_keptMutex);
    for (qsizetype i = g_kept.size() - 1; i >= 0; --i) {
        if (g_kept.at(i).done(g_kept.at(i).owner.get()))
            g_kept.removeAt(i);
    }
    if (owner && done)
        g_kept.append(KeptReadback { std::move(owner), done });
}

int readbacksKept()
{
    QMutexLocker lock(&g_keptMutex);
    return int(g_kept.size());
}

} // namespace srpss_core
