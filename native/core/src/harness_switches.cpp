// The switches of the checks and tools: harness_switches.h says what each does.
#include "harness_switches.h"

#include <QtCore/QAtomicInteger>
#include <QtCore/QMutex>

namespace srpss_core {

namespace {

struct Switch
{
    QAtomicInteger<int> on { 0 };
    void set(bool value) { on.storeRelease(value ? 1 : 0); }
    bool get() const { return on.loadAcquire() != 0; }
};

QAtomicInteger<quint64> g_stageGeneration { 1 };

// A switch of the stages: a content decides its gate again after it moved.
struct StageSwitch : Switch
{
    void set(bool value)
    {
        Switch::set(value);
        g_stageGeneration.fetchAndAddOrdered(1);
    }
};

StageSwitch g_skipBlendGate;
StageSwitch g_blendFormatsMissing;
StageSwitch g_sampleShadingMissing;
StageSwitch g_transparencyFirstSample;
StageSwitch g_skipBloomPrime;
StageSwitch g_bloomSameTexture;
StageSwitch g_bloomAtTargetOrigin;
StageSwitch g_sceneFrameSurface;
StageSwitch g_cardTriangle;
StageSwitch g_surfaceClearDraw;
StageSwitch g_sceneClearDraw;
StageSwitch g_skipStageRelease;
StageSwitch g_skipReadChain;
QAtomicInteger<int> g_stageAllocationFailure { 0 };
QAtomicInteger<int> g_stageBuildFailure { 0 };
QAtomicInteger<int> g_defocusDraws { 0 };
Switch g_skipDefocusSprites;
Switch g_defocusSpritesUncull;
Switch g_defocusGatherWhole;

Switch g_contentAtTop;
Switch g_onePixelBucket;
QAtomicInteger<int> g_allocationStepLimit { 0 };
Switch g_skipScissor;
Switch g_oversizeViewport;
QMutex &g_removedMutex = *new QMutex;
QList<int> &g_removedCounts = *new QList<int>;
QAtomicInteger<quint64> g_removedGeneration { 0 };
Switch g_skipDepthPrime;
Switch g_skipResolvePrime;
Switch g_nearestFirstSample;
Switch g_resolveEveryRun;

Switch g_hideDrawParameters;
Switch g_hideDrawIndirect;
QAtomicInteger<quint32> g_directFirstInstance { 0 };
Switch g_recreateStreams;
Switch g_skipMeshRelease;
Switch g_instancesPastUsed;
Switch g_skipMeshReadsReady;

Switch g_computeWriteAsRead;
Switch g_computeSinglePass;
Switch g_computeTriggerEveryRecord;
Switch g_skipStorageRelease;
Switch g_computeNoFloat32Linear;

Switch g_timeScenePasses;
Switch g_timeSceneRunParts;
Switch g_countScenePasses;
Switch g_splitSceneRuns;
QMutex &g_skippedMutex = *new QMutex;
QList<QByteArray> &g_skippedPasses = *new QList<QByteArray>;
QAtomicInteger<quint64> g_skippedGeneration { 0 };

Switch g_upscaleWaitReady;
Switch g_upscaleLiftOnly;
Switch g_upscaleRefuseFeature;

Switch g_deviceWithoutIndependentBlend;
Switch g_deviceWithoutMeshShader;
Switch g_deviceWithoutUpscalerExtensions;
Switch g_deviceWithOneGraphicsQueue;

void setStageNumber(QAtomicInteger<int> &number, int value)
{
    number.storeRelease(value);
    g_stageGeneration.fetchAndAddOrdered(1);
}

void setDefocusDrawBits(int bits, bool on)
{
    if (on)
        g_defocusDraws.fetchAndOrOrdered(bits);
    else
        g_defocusDraws.fetchAndAndOrdered(~bits);
    g_stageGeneration.fetchAndAddOrdered(1);
}

} // namespace

// ------------------------------------------------------------------------- transparency, bloom, defocus

void setSkipBlendGate(bool skip) { g_skipBlendGate.set(skip); }
bool skipBlendGate() { return g_skipBlendGate.get(); }
void setBlendFormatsMissing(bool missing) { g_blendFormatsMissing.set(missing); }
bool blendFormatsMissing() { return g_blendFormatsMissing.get(); }
void setSampleShadingMissing(bool missing) { g_sampleShadingMissing.set(missing); }
bool sampleShadingMissing() { return g_sampleShadingMissing.get(); }
void setTransparencyFirstSample(bool first) { g_transparencyFirstSample.set(first); }
bool transparencyFirstSample() { return g_transparencyFirstSample.get(); }
void setSkipBloomPrime(bool skip) { g_skipBloomPrime.set(skip); }
bool skipBloomPrime() { return g_skipBloomPrime.get(); }
void setBloomSameTexture(bool same) { g_bloomSameTexture.set(same); }
bool bloomSameTexture() { return g_bloomSameTexture.get(); }
void setBloomAtTargetOrigin(bool atOrigin) { g_bloomAtTargetOrigin.set(atOrigin); }
bool bloomAtTargetOrigin() { return g_bloomAtTargetOrigin.get(); }
void setSceneFrameSurface(bool surface) { g_sceneFrameSurface.set(surface); }
bool sceneFrameSurface() { return g_sceneFrameSurface.get(); }
void setCardTriangle(bool triangle) { g_cardTriangle.set(triangle); }
bool cardTriangle() { return g_cardTriangle.get(); }
void setSurfaceClearDraw(bool draw) { g_surfaceClearDraw.set(draw); }
bool surfaceClearDraw() { return g_surfaceClearDraw.get(); }
void setSceneClearDraw(bool draw) { g_sceneClearDraw.set(draw); }
bool sceneClearDraw() { return g_sceneClearDraw.get(); }
void setSkipStageRelease(bool skip) { g_skipStageRelease.set(skip); }
bool skipStageRelease() { return g_skipStageRelease.get(); }
void setSkipReadChain(bool skip) { g_skipReadChain.set(skip); }
bool skipReadChain() { return g_skipReadChain.get(); }
void setStageAllocationFailure(int attempt) { setStageNumber(g_stageAllocationFailure, attempt); }
int stageAllocationFailure() { return g_stageAllocationFailure.loadAcquire(); }
void setStageBuildFailure(int attempt) { setStageNumber(g_stageBuildFailure, attempt); }
int stageBuildFailure() { return g_stageBuildFailure.loadAcquire(); }
void setTimeDefocusDraws(bool on) { setDefocusDrawBits(1, on); }
void setFlushDefocusDraws(bool on) { setDefocusDrawBits(14, on); }
void setFlushDefocusBoundary(int mark, bool on)
{
    if (mark >= 0 && mark < 3)
        setDefocusDrawBits(2 << mark, on);
}
void setDeclareDefocusExternal(bool on) { setDefocusDrawBits(16, on); }
void setDisableDefocusComputeTracking(bool on) { setDefocusDrawBits(32, on); }
int defocusDrawControl() { return g_defocusDraws.loadAcquire(); }
void setSkipDefocusSprites(bool on) { g_skipDefocusSprites.set(on); }
bool skipDefocusSprites() { return g_skipDefocusSprites.get(); }
void setDefocusSpritesUncull(bool on) { g_defocusSpritesUncull.set(on); }
bool defocusSpritesUncull() { return g_defocusSpritesUncull.get(); }
void setDefocusGatherWhole(bool on) { g_defocusGatherWhole.set(on); }
bool defocusGatherWhole() { return g_defocusGatherWhole.get(); }
quint64 stageControlGeneration() { return g_stageGeneration.loadAcquire(); }

// ------------------------------------------------------------------------- scene targets

bool setSceneTargetControl(const QByteArray &name, int value)
{
    const bool flag = value == 0 || value == 1;
    if (name == "content_at_top" && flag)
        g_contentAtTop.set(value != 0);
    else if (name == "one_pixel_bucket" && flag)
        g_onePixelBucket.set(value != 0);
    else if (name == "allocation_steps" && value >= 0 && value <= 32)
        g_allocationStepLimit.storeRelease(value);
    else if (name == "skip_scissor" && flag)
        g_skipScissor.set(value != 0);
    else if (name == "oversize_viewport" && flag)
        g_oversizeViewport.set(value != 0);
    else
        return false;
    return true;
}
bool sceneContentAtTop() { return g_contentAtTop.get(); }
bool sceneOnePixelBucket() { return g_onePixelBucket.get(); }
int sceneAllocationStepLimit() { return g_allocationStepLimit.loadAcquire(); }
bool sceneScissorEnabled() { return !g_skipScissor.get(); }
bool sceneOversizeViewport() { return g_oversizeViewport.get(); }

void setRemovedSampleCounts(const QList<int> &removed)
{
    QMutexLocker lock(&g_removedMutex);
    g_removedCounts = removed;
    g_removedGeneration.fetchAndAddOrdered(1);
}
QList<int> removedSampleCounts()
{
    QMutexLocker lock(&g_removedMutex);
    return g_removedCounts;
}
quint64 removedSampleCountsGeneration() { return g_removedGeneration.loadAcquire(); }
void setSkipDepthPrime(bool skip) { g_skipDepthPrime.set(skip); }
bool skipDepthPrime() { return g_skipDepthPrime.get(); }
void setSkipResolvePrime(bool skip) { g_skipResolvePrime.set(skip); }
bool skipResolvePrime() { return g_skipResolvePrime.get(); }
void setNearestFirstSample(bool firstOnly) { g_nearestFirstSample.set(firstOnly); }
bool nearestFirstSample() { return g_nearestFirstSample.get(); }
void setResolveEveryRun(bool every) { g_resolveEveryRun.set(every); }
bool resolveEveryRun() { return g_resolveEveryRun.get(); }

// ------------------------------------------------------------------------- meshes and mesh shaders

void setHideDrawParameters(bool hide) { g_hideDrawParameters.set(hide); }
bool hideDrawParameters() { return g_hideDrawParameters.get(); }
void setDirectFirstInstance(quint32 first) { g_directFirstInstance.storeRelaxed(first); }
quint32 directFirstInstance() { return g_directFirstInstance.loadRelaxed(); }
void setRecreateStreams(bool recreate) { g_recreateStreams.set(recreate); }
bool recreateStreams() { return g_recreateStreams.get(); }
void setSkipMeshRelease(bool skip) { g_skipMeshRelease.set(skip); }
bool skipMeshRelease() { return g_skipMeshRelease.get(); }
void setInstancesPastUsed(bool past) { g_instancesPastUsed.set(past); }
bool instancesPastUsed() { return g_instancesPastUsed.get(); }
void setHideDrawIndirect(bool hide) { g_hideDrawIndirect.set(hide); }
bool hideDrawIndirect() { return g_hideDrawIndirect.get(); }
void setSkipMeshReadsReady(bool skip) { g_skipMeshReadsReady.set(skip); }
bool skipMeshReadsReady() { return g_skipMeshReadsReady.get(); }

// ------------------------------------------------------------------------- compute

void setComputeWriteAsRead(bool on) { g_computeWriteAsRead.set(on); }
bool computeWriteAsRead() { return g_computeWriteAsRead.get(); }
void setComputeSinglePass(bool on) { g_computeSinglePass.set(on); }
bool computeSinglePass() { return g_computeSinglePass.get(); }
void setComputeTriggerEveryRecord(bool on) { g_computeTriggerEveryRecord.set(on); }
bool computeTriggerEveryRecord() { return g_computeTriggerEveryRecord.get(); }
void setSkipStorageRelease(bool on) { g_skipStorageRelease.set(on); }
bool skipStorageRelease() { return g_skipStorageRelease.get(); }
void setComputeNoFloat32Linear(bool on) { g_computeNoFloat32Linear.set(on); }
bool computeNoFloat32Linear() { return g_computeNoFloat32Linear.get(); }

// ------------------------------------------------------------------------- what is timed and drawn

void setTimeScenePasses(bool on) { g_timeScenePasses.set(on); }
bool timeScenePasses() { return g_timeScenePasses.get(); }
void setTimeSceneRunParts(bool on) { g_timeSceneRunParts.set(on); }
bool timeSceneRunParts() { return g_timeSceneRunParts.get(); }
void setCountScenePasses(bool on) { g_countScenePasses.set(on); }
bool countScenePasses() { return g_countScenePasses.get(); }
void setSplitSceneRuns(bool on) { g_splitSceneRuns.set(on); }
bool splitSceneRuns() { return g_splitSceneRuns.get(); }
void setSkippedScenePasses(const QList<QByteArray> &names)
{
    QMutexLocker lock(&g_skippedMutex);
    if (names == g_skippedPasses)
        return;
    g_skippedPasses = names;
    g_skippedGeneration.fetchAndAddRelease(1);
}
QList<QByteArray> skippedScenePasses(quint64 *generation)
{
    QMutexLocker lock(&g_skippedMutex);
    *generation = g_skippedGeneration.loadRelaxed();
    return g_skippedPasses;
}
quint64 skippedScenePassesGeneration() { return g_skippedGeneration.loadAcquire(); }

// ------------------------------------------------------------------------- the upscale step and devices

void setUpscaleWaitReady(bool wait) { g_upscaleWaitReady.set(wait); }
bool upscaleWaitReady() { return g_upscaleWaitReady.get(); }
void setUpscaleLiftOnly(bool lift) { g_upscaleLiftOnly.set(lift); }
bool upscaleLiftOnly() { return g_upscaleLiftOnly.get(); }
void setUpscaleRefuseFeature(bool refuse) { g_upscaleRefuseFeature.set(refuse); }
bool upscaleRefuseFeature() { return g_upscaleRefuseFeature.get(); }
void setDeviceWithoutIndependentBlend(bool without) { g_deviceWithoutIndependentBlend.set(without); }
bool deviceWithoutIndependentBlend() { return g_deviceWithoutIndependentBlend.get(); }
void setDeviceWithoutMeshShader(bool without) { g_deviceWithoutMeshShader.set(without); }
bool deviceWithoutMeshShader() { return g_deviceWithoutMeshShader.get(); }
void setDeviceWithoutUpscalerExtensions(bool without) { g_deviceWithoutUpscalerExtensions.set(without); }
bool deviceWithoutUpscalerExtensions() { return g_deviceWithoutUpscalerExtensions.get(); }
void setDeviceWithOneGraphicsQueue(bool one) { g_deviceWithOneGraphicsQueue.set(one); }
bool deviceWithOneGraphicsQueue() { return g_deviceWithOneGraphicsQueue.get(); }

} // namespace srpss_core
