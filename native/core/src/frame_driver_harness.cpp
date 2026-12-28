// The probe pass and the known-cost pass on a host, for the checks: these members of Host (host_adapter.h) and of its
// FrameDriver (frame_driver.h) put them on and take them off, and read the probe back. The passes: probe_pass_harness.h,
// load_pass_harness.h.
#include "frame_driver.h"
#include "host_adapter.h"

namespace srpss_core {

// ------------------------------------------------------------------------- the host's side (GUI thread)

bool Host::setProbe(const ProbeConfig *config, QString *error)
{
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    m_driver->setProbe(config);
    return true;
}

bool Host::requestReadback(QString *error)
{
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    m_driver->requestReadback();
    return true;
}

bool Host::takeProbeResult(QJsonObject *facts, QByteArray *rgba, int *width, int *height, qint64 *frame)
{
    return m_driver && m_driver->takeProbeResult(facts, rgba, width, height, frame);
}

bool Host::setLoad(const LoadConfig *config, QString *error)
{
    if (!m_driver) {
        *error = QStringLiteral("the host is not attached");
        return false;
    }
    m_driver->setLoad(config);
    return true;
}

// ------------------------------------------------------------------------- the driver's

void FrameDriver::setProbe(const ProbeConfig *config)
{
    {
        QMutexLocker lock(&m_mutex);
        m_wantProbe = config != nullptr;
        if (config)
            m_probeConfig = *config;
    }
    m_probeGeneration.fetchAndAddOrdered(1);
}

void FrameDriver::requestReadback()
{
    m_readbackRequested.storeRelease(1);
}

bool FrameDriver::takeProbeResult(QJsonObject *facts, QByteArray *rgba, int *width, int *height, qint64 *frame)
{
    std::shared_ptr<ProbePass> pass;
    {
        QMutexLocker lock(&m_mutex);
        pass = m_pass;
    }
    return pass && pass->takeResult(facts, rgba, width, height, frame);
}

bool FrameDriver::readbackPending() const
{
    std::shared_ptr<ProbePass> pass;
    {
        QMutexLocker lock(&m_mutex);
        pass = m_pass;
    }
    return pass && pass->readbackPending();
}

void FrameDriver::applyProbeChange(QRhi *rhi, bool outsideFrame)
{
    const int generation = m_probeGeneration.loadAcquire();
    std::shared_ptr<ProbePass> old;
    bool want = false;
    ProbeConfig config;
    {
        QMutexLocker lock(&m_mutex);
        old = m_pass;
        want = m_wantProbe;
        config = m_probeConfig;
    }
    if (old && !old->release(rhi, outsideFrame))
        return; // its readback is in flight: the change is applied at a later edge
    std::shared_ptr<ProbePass> next = want ? std::make_shared<ProbePass>(config) : nullptr;
    {
        QMutexLocker lock(&m_mutex);
        m_pass = next; // its resources are created by its first recording, on this thread
    }
    m_appliedGeneration = generation;
}

void FrameDriver::setLoad(const LoadConfig *config)
{
    {
        QMutexLocker lock(&m_mutex);
        m_wantLoad = config != nullptr;
        if (config)
            m_loadConfig = *config;
    }
    m_passGeneration.fetchAndAddOrdered(1);
}

} // namespace srpss_core
