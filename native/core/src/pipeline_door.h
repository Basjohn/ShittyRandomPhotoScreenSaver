// The one door every pipeline of the core goes through (ABI 92; Docs/Architecture/Shader_Preparation.md, "What the core
// gives"): the only file that makes a QRhi pipeline or calls vkCreateGraphicsPipelines, and the only one that creates
// one (a test over the source holds it). So whatever the core asks a driver for is known here, once: as a recipe with
// its key (pipeline_recipe.h), how long it took, and who asked.
//
// - Who asked is the scope on the thread's stack (PipelineScope), without one the window: a frame waited for it.
//   `Job`: a field's pipeline on the job thread; `Twin`: a content's pipeline made ahead (pipeline_prime.h); `List`: a
//   recipe out of a list, or a program the OpenGL warmer links. A content's scope carries its item's label (a mode, a
//   preset, a transition: StreamSource::setLabel) and itself.
// - Notes: the first pipeline of a key each asker made, kept until takePipelineNotes. A key already noted costs a
//   look-up. A pipeline that failed, or that has no recipe (pipeline_recipe.cpp says which), is counted only.
// - Uses: which labels need which keys. A content tells a new label for every pipeline it holds once what it draws stands
//   (pipelinesUsedBy): another preset may draw with the program of the one before and make none. The door knows which
//   pipelines are held, and by whom, because RhiOwned and a mesh pass tell it when one goes. A field's belong to its
//   recorder, the job thread's often: its keys go with the field's pictures, and are told by them (pipelinesUsed).
// - In flight: how many creates run now in the process, on any thread, the drawing one's included.
// - The salt (a harness entry; 0: none): a number written into every SPIR-V module on its way to the driver, after the
//   recipe and its key were taken. The keys and the pictures stay, and no driver has seen the code.
// Nothing here runs in a frame that makes no pipeline. Any thread, but for a pipeline itself, which is its QRhi's.
#pragma once

#include "pipeline_recipe.h"

#include <rhi/qrhi.h>

#include <QtCore/QByteArray>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QString>

namespace srpss_core {

struct MeshPipelineLayout; // mesh_shader_pass.h

enum class PipelineAsker : int { Window = 0, Job = 1, Twin = 2, List = 3 };
constexpr int kPipelineAskers = 4;
const char *pipelineAskerName(PipelineAsker asker);

// Who asks for the pipelines this thread makes while it stands. `user`: whose they are (pipelinesUsedBy).
class PipelineScope
{
public:
    explicit PipelineScope(PipelineAsker asker, const QByteArray &label = QByteArray(), const void *user = nullptr);
    ~PipelineScope();
    PipelineScope(const PipelineScope &) = delete;
    PipelineScope &operator=(const PipelineScope &) = delete;

    const PipelineAsker asker;
    const QByteArray label;
    const void *const user;

private:
    const PipelineScope *const m_outer;
};

QRhiGraphicsPipeline *doorGraphicsPipeline(QRhi *rhi);
QRhiComputePipeline *doorComputePipeline(QRhi *rhi);
// The configured pipeline's create().
bool createPipeline(QRhiGraphicsPipeline *pipeline);
bool createPipeline(QRhiComputePipeline *pipeline);
// A mesh recipe's VkPipeline over its two layouts and `renderPass`; 0 with the reason. It is `owner`'s until
// pipelineGone(owner).
quint64 createMeshPipeline(const PipelineRecipe &recipe, const MeshPipelineLayout &layout,
                           QRhiRenderPassDescriptor *renderPass, const void *owner, QString *why);

// The key of a pipeline that is held; empty: it is not, or no recipe holds it.
QByteArray pipelineKey(const void *pipeline);
// `label` uses the pipelines of these keys, whoever holds them and whether they still stand.
void pipelinesUsed(const QList<QByteArray> &keys, const QByteArray &label);
// `label` uses every pipeline that `user` holds.
void pipelinesUsedBy(const void *user, const QByteArray &label);
void pipelineGone(const void *pipeline) noexcept;

struct PipelineNote
{
    QByteArray key;
    QByteArray recipe;
    PipelineAsker asker = PipelineAsker::Window;
    double ms = 0.0;
};
struct PipelineUse
{
    QByteArray label;
    QByteArray key;
};
struct PipelineNotes
{
    QList<PipelineNote> pipelines;
    QList<PipelineUse> uses;
};
// What came since the last call; the door holds it no more, and tells none of it twice.
PipelineNotes takePipelineNotes();
int pipelinesInFlight();
// The counts by asker, "long" those over kLongCompileMs, with what is known, held and left out, and why.
constexpr double kLongCompileMs = 100.0;
QJsonObject pipelineDoorJson();

void setPipelineSalt(quint32 salt);
quint32 pipelineSalt();
QRhiShaderStage saltedStage(const QRhiShaderStage &stage, quint32 salt);
// For the self test alone (pipeline_door_harness.cpp): `make` in a create's place, counted in flight and noted as one.
bool throughTheDoor(const PipelineRecipe &recipe, const void *pipeline, bool (*make)(void *context),
                    void *context = nullptr);

} // namespace srpss_core
