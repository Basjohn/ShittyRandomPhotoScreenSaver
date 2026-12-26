// The scene probe's prefilter (ABI 42): cube_prefilter.h has the contract.
#include "cube_prefilter.h"
#include "frame_work.h"
#include "gl_sampler_state.h"

#include "conventions.h"
#include "core_shader_files.h" // shaders/cube_prefilter.vert and shaders/cube_prefilter.frag
#include "pipeline_door.h"

#include <QtCore/QRect>
#include <QtGui/QColor>
#include <rhi/qshader.h>

#include <cmath>
#include <cstring>

namespace srpss_core {

namespace {

// probe.py's _FACES: (forward, up) per face in OpenGL's cube-map order and convention.
constexpr double kFaces[kCubeFaces][2][3] = {
    { { 1.0, 0.0, 0.0 }, { 0.0, -1.0, 0.0 } },
    { { -1.0, 0.0, 0.0 }, { 0.0, -1.0, 0.0 } },
    { { 0.0, 1.0, 0.0 }, { 0.0, 0.0, 1.0 } },
    { { 0.0, -1.0, 0.0 }, { 0.0, 0.0, -1.0 } },
    { { 0.0, 0.0, 1.0 }, { 0.0, -1.0, 0.0 } },
    { { 0.0, 0.0, -1.0 }, { 0.0, -1.0, 0.0 } },
};

// The block (std140): mat4 uWorldToFace[6] (each the rotation's 3 x 3 in its columns), uCone, uSourceLod, uFace, uSide.
constexpr quint32 kRotations = 6 * 16 * sizeof(float);
constexpr quint32 kBlockBytes = kRotations + 4 * sizeof(float);
constexpr quint32 kConventionsBytes = sizeof(ConventionsBlock);
constexpr int kSlots = kMaxCubeLevels * kCubeFaces;

quint32 aligned(quint32 bytes, int alignment)
{
    const quint32 a = quint32(qMax(1, alignment));
    return (bytes + a - 1) / a * a;
}

} // namespace

double cubePrefilterCone(int side, int level)
{
    constexpr double kPi = 3.14159265358979323846;   // probe.py's math.pi (MSVC has no M_PI without a define)
    const int levelSide = qMax(1, side >> level);
    return qMin(2.2 * (kPi / 2.0) / double(levelSide), kPi / 2.0);
}

void cubeFaceRotation(int face, double out[9])
{
    const double *forward = kFaces[qBound(0, face, kCubeFaces - 1)][0];
    const double *up = kFaces[qBound(0, face, kCubeFaces - 1)][1];
    const double right[3] = { forward[1] * up[2] - forward[2] * up[1], forward[2] * up[0] - forward[0] * up[2],
                              forward[0] * up[1] - forward[1] * up[0] };
    for (int i = 0; i < 3; ++i) {
        out[i] = right[i];
        out[3 + i] = up[i];
        out[6 + i] = -forward[i];
    }
}

CubePrefilter::~CubePrefilter()
{
    release();
}

int CubePrefilter::liveObjects() const
{
    return (m_pipeline ? 1 : 0) + (m_bindings ? 1 : 0) + (m_block ? 1 : 0) + (m_sampler ? 1 : 0);
}

void CubePrefilter::release()
{
    m_pipeline.reset();
    m_bindings.reset();
    m_block.reset();
    m_sampler.reset();
    m_rhi = nullptr;
    m_pass = nullptr;
    m_cube = nullptr;
    m_generation = 0;
    m_written = false;
    m_whole = 0;
}

bool CubePrefilter::ensure(QRhi *rhi, SceneTargets::Target &t, QString *error)
{
    if (m_rhi && m_rhi != rhi)
        release();
    m_rhi = rhi;
    m_slot = aligned(kBlockBytes, rhi->ubufAlignment());
    const quint32 conventionsOffset = m_slot * kSlots;
    if (!m_block) {
        m_block.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, conventionsOffset + kConventionsBytes));
        m_block->setName(QByteArrayLiteral("srpss core cube prefilter"));
        if (!m_block->create()) {
            *error = QStringLiteral("the cube prefilter's block could not be created");
            return false;
        }
        m_written = false;
    }
    if (!m_sampler) {
        // Trilinear over the level read (textureLod), clamped: a cube is sampled across its faces' edges, never wrapped.
        m_sampler.reset(rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::Linear,
                                        QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge,
                                        QRhiSampler::ClampToEdge));
        m_sampler->setName(QByteArrayLiteral("srpss core cube prefilter"));
        if (!m_sampler->create()) {
            *error = QStringLiteral("the cube prefilter's sampler could not be created");
            return false;
        }
    }
    QRhiTexture *cube = t.colour[0].get();
    if (!m_bindings || m_cube != cube) {
        const QRhiShaderResourceBinding::StageFlags fs = QRhiShaderResourceBinding::FragmentStage;
        m_bindings.reset(rhi->newShaderResourceBindings());
        m_bindings->setName(QByteArrayLiteral("srpss core cube prefilter"));
        m_bindings->setBindings({ QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(0, fs, m_block.get(),
                                                                                            kBlockBytes),
                                  QRhiShaderResourceBinding::sampledTexture(1, fs, cube, m_sampler.get()),
                                  QRhiShaderResourceBinding::uniformBuffer(kConventionsBinding, fs, m_block.get(),
                                                                           conventionsOffset, kConventionsBytes) });
        if (!m_bindings->create()) {
            *error = QStringLiteral("the cube prefilter's bindings could not be created");
            m_bindings.reset();
            return false;
        }
        m_cube = cube;
        m_pipeline.reset();                   // its layout was the old bindings'
    }
    QRhiRenderPassDescriptor *pass = t.stagePass[1].get();
    if (!m_pipeline || m_pass != pass) {
        const QShader vertex = shaderFrom(cube_prefilter_vert_qsb, cube_prefilter_vert_qsb_size);
        const QShader fragment = shaderFrom(cube_prefilter_frag_qsb, cube_prefilter_frag_qsb_size);
        if (!vertex.isValid() || !fragment.isValid()) {
            *error = QStringLiteral("the cube prefilter's shaders (shaders/cube_prefilter.vert, .frag) did not load");
            return false;
        }
        m_pipeline.reset(doorGraphicsPipeline(rhi));
        m_pipeline->setName(QByteArrayLiteral("srpss core cube prefilter"));
        m_pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vertex }, { QRhiShaderStage::Fragment, fragment } });
        m_pipeline->setVertexInputLayout(QRhiVertexInputLayout());
        m_pipeline->setShaderResourceBindings(m_bindings.get());
        m_pipeline->setRenderPassDescriptor(pass);
        m_pipeline->setFlags(QRhiGraphicsPipeline::UsesScissor);
        if (!createPipeline(m_pipeline.get())) {
            *error = QStringLiteral("the cube prefilter's pipeline could not be created");
            m_pipeline.reset();
            return false;
        }
        m_pass = pass;
    }
    return true;
}

bool CubePrefilter::record(QRhi *rhi, QRhiCommandBuffer *cb, SceneTargets::Target &t, int deepest,
                           QRhiResourceUpdateBatch **pending, QString *error)
{
    if (!t.decl.cube || !t.colour[0] || t.cubeLevels <= 1)
        return true;                          // a 1 x 1 cube has no level to make
    if (!ensure(rhi, t, error))
        return false;
    const int side = t.allocation.width();
    QRhiResourceUpdateBatch *updates = *pending ? *pending : rhi->nextResourceUpdateBatch();
    *pending = nullptr;
    if (!m_written || m_generation != t.generation) {
        // Every (level, face)'s values once per allocation: the face's rotations, the level's cone and source.
        float rotations[6 * 16] = {};
        for (int f = 0; f < kCubeFaces; ++f) {
            double r[9];
            cubeFaceRotation(f, r);
            // probe.py's _FACE_COLUMNS: GLSL's mat3 is the row-major rotation (column j holds r[3 * row + j]).
            for (int column = 0; column < 3; ++column) {
                for (int row = 0; row < 3; ++row)
                    rotations[f * 16 + column * 4 + row] = float(r[3 * row + column]);
            }
        }
        for (int level = 1; level < t.cubeLevels; ++level) {
            for (int f = 0; f < kCubeFaces; ++f) {
                char block[kBlockBytes];
                std::memcpy(block, rotations, kRotations);
                const float cone = float(cubePrefilterCone(side, level));
                const float sourceLod = float(level - 1);
                const qint32 face = f;
                const float levelSide = float(qMax(1, side >> level));
                std::memcpy(block + kRotations, &cone, 4);
                std::memcpy(block + kRotations + 4, &sourceLod, 4);
                std::memcpy(block + kRotations + 8, &face, 4);
                std::memcpy(block + kRotations + 12, &levelSide, 4);
                updateDynamicBufferCounted(updates, m_block.get(), quint32((level * kCubeFaces + f)) * m_slot,
                                           kBlockBytes, block);
            }
        }
        const ConventionsBlock conventions = targetConventions(rhi);
        updateDynamicBufferCounted(updates, m_block.get(), m_slot * kSlots, kConventionsBytes, &conventions);
        m_written = true;
        m_generation = t.generation;
    }
    int copies = 0;
    const int levels = m_whole == t.generation ? qBound(1, deepest + 1, t.cubeLevels) : t.cubeLevels;
    m_whole = t.generation;
    for (int level = 1; level < levels; ++level) {
        const int levelSide = qMax(1, side >> level);
        const QRect whole(0, 0, levelSide, levelSide);
        for (int f = 0; f < kCubeFaces; ++f) {
            beginPassCounted(cb, t.stageTarget[level][f].get(), QColor(0, 0, 0, 255), { 1.0f, 0 }, updates);
            updates = nullptr;
            setGraphicsPipelineAdopting(cb, m_pipeline.get());
            setViewportAndScissor(cb, whole);
            const QRhiCommandBuffer::DynamicOffset offset { 0, quint32((level * kCubeFaces + f)) * m_slot };
            adoptMultisampleSamplerState(m_bindings.get());
            cb->setShaderResources(m_bindings.get(), 1, &offset);
            drawCounted(cb, 3);
            endPassCounted(cb);
        }
        // The level's six faces into the cube (its level L - 1 was copied before this level's passes read it).
        QRhiResourceUpdateBatch *copy = rhi->nextResourceUpdateBatch();
        for (int f = 0; f < kCubeFaces; ++f) {
            QRhiTextureCopyDescription description;
            description.setSourceLayer(f);
            description.setDestinationLayer(f);
            description.setDestinationLevel(level);
            copyTextureCounted(copy, t.colour[0].get(), t.stage[level].get(), description);
            ++copies;
        }
        resourceUpdateCounted(cb, copy);
    }
    if (updates)
        resourceUpdateCounted(cb, updates);   // nothing was drawn (no level to make): the uploads still go
    countCubePrefilter(copies);
    return true;
}

} // namespace srpss_core
