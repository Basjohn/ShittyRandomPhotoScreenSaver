// What the core records in a frame, counted where it records it (ABI 94; Docs/Audits/Code_Audit_Native_Core_2026-12-24.md
// finding 6): the proof that an addition costs the other modes nothing, readable on every system and in the product.
//
// - One thread-local pointer says whose work this is. The frame driver sets it for the length of its frame edge
//   (FrameWorkScope); a job's or a harness's own command buffer finds none and is not counted. The functions below do
//   what QRhi's or Vulkan's own do and add to the numbers it points at: a few additions, always on, no lock.
// - They are the only place that records a pass, a draw, a dispatch, a copy, a barrier or an upload (a test over the
//   source holds it), so a new pass is counted without a thought.
// - A tally (FrameWorkTally) keeps the last frame with work, the totals and the number of such frames; one thread writes
//   it at the end of its frame, any thread reads all of it as of one frame. The window has one (WindowSurfaces), and
//   each surface and backdrop has its share: the difference around its record.
// - Work is what the device draws, computes, copies, reads back or is sent. A record that only readied its target (a
//   barrier) and handed back an empty batch did none (FrameWork::isWork): a content that waits, warms or keeps its
//   picture records so at every tick, and how many ticks that takes is the machine's. Such a record is counted nowhere:
//   it is no frame, stands in no total, and its barriers and batches are not kept for the next frame with work, whose
//   figure they would change. The window leaves out what the share left out (frame_driver.cpp's shareWork), so its
//   totals are the sum of its shares'.
//
// These are the core's own. Qt Quick's cards, texts and shadows are Qt's and stand in none of them; nor do the OpenGL
// warmer's links, which draw through OpenGL itself.
#pragma once

#include <rhi/qrhi.h>

#include <QtCore/QAtomicInteger>

#include <utility>

namespace srpss_core {

struct FrameWork
{
    // The order is rendering/native/frame_work.py's NAMES (part of the ABI; a test holds the two equal).
    enum Count : int {
        RenderPasses = 0,
        ComputePasses,
        Draws,         // direct ones, indexed or not
        IndirectDraws, // commands: each may hold many draws, which only the device counts
        MeshDraws,
        Dispatches,
        UpdateBatches, // resource update batches handed to a pass, or recorded on their own
        UploadBytes,   // into buffers and textures: what the batches and the frame's own buffer writes carry
        Copies,        // texture copies and blits
        MipChains,     // generateMips (a box kernel's chain is its dispatches)
        Readbacks,
        Barriers,      // the core's own (Vulkan); QRhi's are its own
        Upscales,      // the upscaler ran over a scene
        Lifts,         // the scene shown without it
        Counts
    };

    qint64 n[Counts] = {};

    // Whether it holds work, or at most the barriers and batches of a record that had none (above).
    bool isWork() const
    {
        for (int k = 0; k < Counts; ++k) {
            if (n[k] != 0 && k != UpdateBatches && k != Barriers)
                return true;
        }
        return false;
    }
    FrameWork since(const FrameWork &before) const
    {
        FrameWork out;
        for (int k = 0; k < Counts; ++k)
            out.n[k] = n[k] - before.n[k];
        return out;
    }
};

// The numbers this thread's work is added to; null outside a frame edge.
FrameWork *currentFrameWork();
inline void countWork(FrameWork::Count what, qint64 amount = 1)
{
    if (FrameWork *const work = currentFrameWork())
        work->n[what] += amount;
}

// This thread's work is `work`'s while it stands (null: nobody's).
class FrameWorkScope
{
public:
    explicit FrameWorkScope(FrameWork *work);
    ~FrameWorkScope();
    FrameWorkScope(const FrameWorkScope &) = delete;
    FrameWorkScope &operator=(const FrameWorkScope &) = delete;

private:
    FrameWork *const m_outer;
};

// The last frame with work, the totals and how many such frames there were. One thread adds; any thread reads.
class FrameWorkTally
{
public:
    struct Reading
    {
        qint64 frames = 0;
        FrameWork last;
        FrameWork total;
    };

    // A frame without work (isWork) changes nothing: at rest, and while a content waits, the last frame stands.
    void add(const FrameWork &frame);
    Reading read() const;

private:
    // Odd while add writes: a reader that saw it odd, or changed, reads again. Each number is released after the odd
    // one and read before the sequence is read again, so whoever read a number of a frame also sees that it began.
    QAtomicInteger<quint32> m_sequence;
    QAtomicInteger<qint64> m_frames;
    QAtomicInteger<qint64> m_last[FrameWork::Counts];
    QAtomicInteger<qint64> m_total[FrameWork::Counts];
};

// --- QRhi's commands ------------------------------------------------------------------------------------------------

inline void countBatch(const QRhiResourceUpdateBatch *updates)
{
    if (updates)
        countWork(FrameWork::UpdateBatches);
}

inline void beginPassCounted(QRhiCommandBuffer *cb, QRhiRenderTarget *target, const QColor &colour,
                             const QRhiDepthStencilClearValue &depthStencil, QRhiResourceUpdateBatch *updates = nullptr,
                             QRhiCommandBuffer::BeginPassFlags flags = {})
{
    countWork(FrameWork::RenderPasses);
    countBatch(updates);
    cb->beginPass(target, colour, depthStencil, updates, flags);
}

inline void endPassCounted(QRhiCommandBuffer *cb, QRhiResourceUpdateBatch *updates = nullptr)
{
    countBatch(updates);
    cb->endPass(updates);
}

inline void beginComputePassCounted(QRhiCommandBuffer *cb, QRhiResourceUpdateBatch *updates = nullptr)
{
    countWork(FrameWork::ComputePasses);
    countBatch(updates);
    cb->beginComputePass(updates);
}

inline void endComputePassCounted(QRhiCommandBuffer *cb, QRhiResourceUpdateBatch *updates = nullptr)
{
    countBatch(updates);
    cb->endComputePass(updates);
}

inline void drawCounted(QRhiCommandBuffer *cb, quint32 vertices, quint32 instances = 1, quint32 firstVertex = 0,
                        quint32 firstInstance = 0)
{
    countWork(FrameWork::Draws);
    cb->draw(vertices, instances, firstVertex, firstInstance);
}

inline void drawIndexedCounted(QRhiCommandBuffer *cb, quint32 indices, quint32 instances = 1, quint32 firstIndex = 0,
                               qint32 vertexOffset = 0, quint32 firstInstance = 0)
{
    countWork(FrameWork::Draws);
    cb->drawIndexed(indices, instances, firstIndex, vertexOffset, firstInstance);
}

inline void drawIndirectCounted(QRhiCommandBuffer *cb, QRhiBuffer *commands, quint32 offset, quint32 draws,
                                quint32 stride)
{
    countWork(FrameWork::IndirectDraws);
    cb->drawIndirect(commands, offset, draws, stride);
}

inline void dispatchCounted(QRhiCommandBuffer *cb, int x, int y, int z)
{
    countWork(FrameWork::Dispatches);
    cb->dispatch(x, y, z);
}

inline void resourceUpdateCounted(QRhiCommandBuffer *cb, QRhiResourceUpdateBatch *updates)
{
    countBatch(updates);
    cb->resourceUpdate(updates);
}

// --- what a batch, or the frame itself, carries -----------------------------------------------------------------------

inline void updateDynamicBufferCounted(QRhiResourceUpdateBatch *updates, QRhiBuffer *buffer, quint32 offset,
                                       quint32 size, const void *data)
{
    countWork(FrameWork::UploadBytes, size);
    updates->updateDynamicBuffer(buffer, offset, size, data);
}

inline void uploadStaticBufferCounted(QRhiResourceUpdateBatch *updates, QRhiBuffer *buffer, quint32 offset,
                                      quint32 size, const void *data)
{
    countWork(FrameWork::UploadBytes, size);
    updates->uploadStaticBuffer(buffer, offset, size, data);
}

// The whole buffer.
inline void uploadStaticBufferCounted(QRhiResourceUpdateBatch *updates, QRhiBuffer *buffer, const void *data)
{
    countWork(FrameWork::UploadBytes, buffer->size());
    updates->uploadStaticBuffer(buffer, data);
}

// The QByteArray forms share the bytes with the batch: nothing is copied here or there.
inline void uploadStaticBufferCounted(QRhiResourceUpdateBatch *updates, QRhiBuffer *buffer, quint32 offset,
                                      QByteArray data)
{
    countWork(FrameWork::UploadBytes, data.size());
    updates->uploadStaticBuffer(buffer, offset, std::move(data));
}

inline void uploadStaticBufferCounted(QRhiResourceUpdateBatch *updates, QRhiBuffer *buffer, QByteArray data)
{
    countWork(FrameWork::UploadBytes, data.size());
    updates->uploadStaticBuffer(buffer, std::move(data));
}

// Every upload of the core gives its levels' bytes, never a QImage.
inline void uploadTextureCounted(QRhiResourceUpdateBatch *updates, QRhiTexture *texture,
                                 const QRhiTextureUploadDescription &description)
{
    for (auto entry = description.cbeginEntries(); entry != description.cendEntries(); ++entry)
        countWork(FrameWork::UploadBytes, entry->description().data().size());
    updates->uploadTexture(texture, description);
}

// A dynamic buffer's bytes for this frame, written in place: `bytes` is what the caller writes. Null as QRhi's own.
inline char *beginBufferWriteCounted(QRhiBuffer *buffer, qint64 bytes)
{
    char *const at = buffer->beginFullDynamicBufferUpdateForCurrentFrame();
    if (at)
        countWork(FrameWork::UploadBytes, bytes);
    return at;
}

inline void copyTextureCounted(QRhiResourceUpdateBatch *updates, QRhiTexture *to, QRhiTexture *from,
                               const QRhiTextureCopyDescription &description)
{
    countWork(FrameWork::Copies);
    updates->copyTexture(to, from, description);
}

inline void generateMipsCounted(QRhiResourceUpdateBatch *updates, QRhiTexture *texture)
{
    countWork(FrameWork::MipChains);
    updates->generateMips(texture);
}

inline void readBackTextureCounted(QRhiResourceUpdateBatch *updates, const QRhiReadbackDescription &description,
                                   QRhiReadbackResult *result)
{
    countWork(FrameWork::Readbacks);
    updates->readBackTexture(description, result);
}

inline void readBackBufferCounted(QRhiResourceUpdateBatch *updates, QRhiBuffer *buffer, quint32 offset, quint32 size,
                                  QRhiReadbackResult *result)
{
    countWork(FrameWork::Readbacks);
    updates->readBackBuffer(buffer, offset, size, result);
}

// --- the core's own Vulkan commands -------------------------------------------------------------------------------------
// `functions` is QVulkanDeviceFunctions, a template so that only a file that knows Vulkan needs its headers.

template <typename Functions, typename... Arguments>
void pipelineBarrierCounted(Functions *functions, Arguments... arguments)
{
    countWork(FrameWork::Barriers);
    functions->vkCmdPipelineBarrier(arguments...);
}

template <typename Functions, typename... Arguments>
void blitImageCounted(Functions *functions, Arguments... arguments)
{
    countWork(FrameWork::Copies);
    functions->vkCmdBlitImage(arguments...);
}

template <typename Functions, typename... Arguments>
void copyImageCounted(Functions *functions, Arguments... arguments)
{
    countWork(FrameWork::Copies);
    functions->vkCmdCopyImage(arguments...);
}

} // namespace srpss_core
