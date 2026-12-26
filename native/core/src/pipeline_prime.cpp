#include "pipeline_prime.h"

#include "gl_sampler_state.h"
#include "job_service.h"
#include "mesh_shader_pass.h"
#include "pipeline_door.h"
#include "rhi_owned.h"

#include <QtCore/QJsonArray>

#include <algorithm>
#include <utility>

#include <vulkan/vulkan.h>

namespace srpss_core {

namespace {

// VkFormat (the serialized render pass's) to the texture format Qt maps to it; false for one the twin does not make.
bool textureFormat(quint32 vk, QRhiTexture::Format *format, bool *srgb)
{
    *srgb = false;
    switch (vk) {
    case VK_FORMAT_R8G8B8A8_SRGB: *srgb = true; Q_FALLTHROUGH();
    case VK_FORMAT_R8G8B8A8_UNORM: *format = QRhiTexture::RGBA8; return true;
    case VK_FORMAT_B8G8R8A8_SRGB: *srgb = true; Q_FALLTHROUGH();
    case VK_FORMAT_B8G8R8A8_UNORM: *format = QRhiTexture::BGRA8; return true;
    case VK_FORMAT_R8_SRGB: *srgb = true; Q_FALLTHROUGH();
    case VK_FORMAT_R8_UNORM: *format = QRhiTexture::R8; return true;
    case VK_FORMAT_R8G8_SRGB: *srgb = true; Q_FALLTHROUGH();
    case VK_FORMAT_R8G8_UNORM: *format = QRhiTexture::RG8; return true;
    case VK_FORMAT_R16_UNORM: *format = QRhiTexture::R16; return true;
    case VK_FORMAT_R16G16_UNORM: *format = QRhiTexture::RG16; return true;
    case VK_FORMAT_R16G16B16A16_SFLOAT: *format = QRhiTexture::RGBA16F; return true;
    case VK_FORMAT_R32G32B32A32_SFLOAT: *format = QRhiTexture::RGBA32F; return true;
    case VK_FORMAT_R16_SFLOAT: *format = QRhiTexture::R16F; return true;
    case VK_FORMAT_R32_SFLOAT: *format = QRhiTexture::R32F; return true;
    case VK_FORMAT_A2B10G10R10_UNORM_PACK32: *format = QRhiTexture::RGB10A2; return true;
    case VK_FORMAT_R8_SINT: *format = QRhiTexture::R8SI; return true;
    case VK_FORMAT_R32_SINT: *format = QRhiTexture::R32SI; return true;
    case VK_FORMAT_R32G32_SINT: *format = QRhiTexture::RG32SI; return true;
    case VK_FORMAT_R32G32B32A32_SINT: *format = QRhiTexture::RGBA32SI; return true;
    case VK_FORMAT_R8_UINT: *format = QRhiTexture::R8UI; return true;
    case VK_FORMAT_R32_UINT: *format = QRhiTexture::R32UI; return true;
    case VK_FORMAT_R32G32_UINT: *format = QRhiTexture::RG32UI; return true;
    case VK_FORMAT_R32G32B32A32_UINT: *format = QRhiTexture::RGBA32UI; return true;
    case VK_FORMAT_D16_UNORM: *format = QRhiTexture::D16; return true;
    case VK_FORMAT_X8_D24_UNORM_PACK32: *format = QRhiTexture::D24; return true;
    case VK_FORMAT_D24_UNORM_S8_UINT: *format = QRhiTexture::D24S8; return true;
    case VK_FORMAT_D32_SFLOAT: *format = QRhiTexture::D32F; return true;
    case VK_FORMAT_D32_SFLOAT_S8_UINT: *format = QRhiTexture::D32FS8; return true;
    default: return false;
    }
}

QByteArray wordsKey(const QList<quint32> &words)
{
    return QByteArray(reinterpret_cast<const char *>(words.constData()), words.size() * qsizetype(sizeof(quint32)));
}

constexpr int kMaxTwins = 64;            // render pass twins and binding sets kept; past it the cache starts again
constexpr quint32 kStandInUniformBytes = 65536;
constexpr quint32 kStandInStorageBytes = 256;

} // namespace

PrimeBatch::PrimeBatch(QList<PipelineRecipe> recipes, std::shared_ptr<JobNotifier> notifier,
                       std::shared_ptr<PrimeProgress> progress)
    : m_recipes(std::move(recipes)),
      m_states(new QAtomicInteger<int>[size_t(qMax<qsizetype>(1, m_recipes.size()))]),
      m_ns(new qint64[size_t(qMax<qsizetype>(1, m_recipes.size()))]()),
      m_notifier(std::move(notifier)),
      m_progress(std::move(progress))
{
    for (qsizetype i = 0; i < m_recipes.size(); ++i) {
        const bool usable = m_recipes.at(i).usable;
        m_usable += usable ? 1 : 0;
        m_states[i].storeRelaxed(int(usable ? PrimeState::Pending : PrimeState::Skipped));
    }
    if (m_progress)
        m_progress->unfinished.fetchAndAddOrdered(int(m_usable));
}

PrimeBatch::~PrimeBatch()
{
    abandonRest();                            // a batch never submitted, or one whose owner did not release it
}

qsizetype PrimeBatch::takeNext(const QList<size_t> &compiling)
{
    if (released())
        return -1;
    while (m_next < m_recipes.size() && state(m_next) != PrimeState::Pending)
        ++m_next;                             // a unit never becomes Pending again
    for (qsizetype unit = m_next; unit < m_recipes.size(); ++unit) {
        const size_t key = m_recipes.at(unit).key;
        if (key != 0 && compiling.contains(key))
            continue;                         // its shaders compile elsewhere now: taken once that ended
        if (m_states[unit].testAndSetOrdered(int(PrimeState::Pending), int(PrimeState::Running))) {
            if (m_progress)
                m_progress->edges.fetchAndAddOrdered(1);
            return unit;
        }
    }
    return -1;
}

bool PrimeBatch::hasPending() const
{
    if (released())
        return false;
    for (qsizetype unit = m_next; unit < m_recipes.size(); ++unit) {
        if (state(unit) == PrimeState::Pending)
            return true;
    }
    return false;
}

void PrimeBatch::finish(qsizetype unit, PrimeState state, qint64 ns)
{
    m_ns[unit] = ns;                          // before the state's edge (the render thread reads it after)
    m_states[unit].fetchAndStoreOrdered(int(state));
    if (m_progress) {
        m_progress->edges.fetchAndAddOrdered(1);
        m_progress->unfinished.fetchAndAddOrdered(-1);
    }
    // The render thread named this unit before its last look at the state: it asks for no frame of its own while it
    // waits, so this end asks for its next record (the item's queued update; nothing once the item is gone).
    if (m_awaited.testAndSetOrdered(int(unit), -1) && m_notifier && !released())
        m_notifier->jobFinished();
}

void PrimeBatch::abandonRest()
{
    for (qsizetype unit = 0; unit < m_recipes.size(); ++unit)
        claim(unit);
}

bool PrimeBatch::claim(qsizetype unit)
{
    if (!m_states[unit].testAndSetOrdered(int(PrimeState::Pending), int(PrimeState::Abandoned)))
        return false;
    if (m_progress)
        m_progress->unfinished.fetchAndAddOrdered(-1);
    return true;
}

void PrimeBatch::release()
{
    m_released.storeRelease(1);
    abandonRest();
}

const char *primeStateName(PrimeState state)
{
    static const char *const names[] = { "waiting", "running", "made", "skipped", "failed", "dropped" };
    return names[int(state)];
}

bool readListed(const ListedRecipe &listed, PipelineRecipe *out, QString *why)
{
    if (recipeKey(listed.recipe) != listed.key) {
        *why = QStringLiteral("its bytes are not the ones its key was made of");
        return false;
    }
    return readRecipe(listed.recipe, out, why);
}

RecipeList::RecipeList(const QList<ListedRecipe> &recipes)
{
    for (const ListedRecipe &listed : recipes) {
        Unit unit;
        if (readListed(listed, &unit.recipe, &unit.why))
            unit.packs = listed.packs;
        else
            unit = over(PrimeState::Skipped, unit.why);
        m_units.append(unit);
    }
}

RecipeList::Unit RecipeList::over(PrimeState state, const QString &why, qint64 ns)
{
    Unit unit;
    unit.state = state;
    unit.why = why;
    unit.ms = double(ns) / 1e6;
    return unit;
}

qsizetype RecipeList::pending() const
{
    QMutexLocker lock(&m_mutex);
    qsizetype count = 0;
    for (const Unit &unit : m_units)
        count += unit.state == PrimeState::Pending ? 1 : 0;
    return count;
}

ListedUnit RecipeList::takeNext(const QList<size_t> &compiling)
{
    QMutexLocker lock(&m_mutex);
    ListedUnit out;
    for (qsizetype i = 0; i < m_units.size(); ++i) {
        Unit &unit = m_units[i];
        if (unit.state != PrimeState::Pending || (unit.recipe.key && compiling.contains(unit.recipe.key)))
            continue;
        out.index = i;
        out.recipe = std::exchange(unit.recipe, {});
        out.packs = std::exchange(unit.packs, {});
        unit.state = PrimeState::Running;
        break;
    }
    return out;
}

void RecipeList::putBack(const ListedUnit &taken)
{
    Unit unit = over(PrimeState::Abandoned);
    QMutexLocker lock(&m_mutex);
    if (!m_dropped) {
        unit.state = PrimeState::Pending;
        unit.recipe = taken.recipe;
    }
    m_units[taken.index] = unit;
}

void RecipeList::finish(const ListedUnit &taken, PrimeState state, qint64 ns, const QString &why)
{
    const Unit unit = over(state, why, ns);
    QMutexLocker lock(&m_mutex);
    m_units[taken.index] = unit;
}

void RecipeList::drop()
{
    QMutexLocker lock(&m_mutex);
    m_dropped = true;
    for (Unit &unit : m_units) {
        if (unit.state == PrimeState::Pending)
            unit = over(PrimeState::Abandoned);
    }
}

qsizetype RecipeList::packsHeld() const
{
    QMutexLocker lock(&m_mutex);
    qsizetype held = 0;
    for (const Unit &unit : m_units)
        held += unit.packs.size();
    return held;
}

QJsonObject RecipeList::toJson() const
{
    QMutexLocker lock(&m_mutex);
    QJsonArray recipes;
    int left = 0;
    for (const Unit &unit : m_units) {
        left += primeTerminal(unit.state) ? 0 : 1;
        recipes.append(QJsonObject { { QStringLiteral("state"), QLatin1String(primeStateName(unit.state)) },
                                     { QStringLiteral("ms"), unit.ms },
                                     { QStringLiteral("why"), unit.why } });
    }
    return { { QStringLiteral("left"), left }, { QStringLiteral("recipes"), recipes } };
}

PrimeWorkshop::~PrimeWorkshop()
{
    clearSets();
    clearPasses();
    while (!m_standIns.isEmpty())
        delete m_standIns.takeLast();
}

void PrimeWorkshop::clearPasses()
{
    for (auto it = m_passes.begin(); it != m_passes.end(); ++it) {
        while (!it->owned.isEmpty())
            delete it->owned.takeLast();
    }
    m_passes.clear();
}

void PrimeWorkshop::clearSets()
{
    for (auto it = m_sets.begin(); it != m_sets.end(); ++it)
        delete it.value();
    m_sets.clear();
}

bool PrimeWorkshop::standIns(QString *error)
{
    if (m_sampler)
        return true;
    auto own = [this](auto *resource) {
        m_standIns.append(resource);
        return resource;
    };
    m_uniform = own(m_rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, kStandInUniformBytes));
    m_storage = own(m_rhi->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::StorageBuffer, kStandInStorageBytes));
    m_sampled = own(m_rhi->newTexture(QRhiTexture::RGBA8, QSize(1, 1)));
    m_image = own(m_rhi->newTexture(QRhiTexture::RGBA8, QSize(1, 1), 1, QRhiTexture::UsedWithLoadStore));
    QRhiSampler *sampler = own(m_rhi->newSampler(QRhiSampler::Linear, QRhiSampler::Linear, QRhiSampler::None,
                                                 QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
    m_uniform->setName(QByteArrayLiteral("srpss core prime stand-in uniform"));
    m_storage->setName(QByteArrayLiteral("srpss core prime stand-in storage"));
    m_sampled->setName(QByteArrayLiteral("srpss core prime stand-in texture"));
    m_image->setName(QByteArrayLiteral("srpss core prime stand-in image"));
    if (!m_uniform->create() || !m_storage->create() || !m_sampled->create() || !m_image->create()
        || !sampler->create()) {
        while (!m_standIns.isEmpty())
            delete m_standIns.takeLast();
        m_uniform = m_storage = nullptr;
        m_sampled = m_image = nullptr;
        *error = QStringLiteral("the prime's stand-ins could not be created");
        return false;
    }
    m_sampler = sampler;
    return true;
}

QRhiRenderPassDescriptor *PrimeWorkshop::renderPass(const QList<quint32> &format, QString *error)
{
    const QByteArray key = wordsKey(format);
    const auto found = m_passes.constFind(key);
    if (found != m_passes.cend())
        return found->renderPass;
    const auto refused = m_refusedPasses.constFind(key);
    if (refused != m_refusedPasses.cend()) {
        *error = refused.value();
        return nullptr;
    }
    const auto refuse = [this, &key, error](const QString &why) -> QRhiRenderPassDescriptor * {
        if (m_refusedPasses.size() >= kMaxTwins)
            m_refusedPasses.clear();
        m_refusedPasses.insert(key, why);
        *error = why;
        return nullptr;
    };
    // Qt's serialized form (QVkRenderPassDescriptor::updateSerializedFormat): seven counts and flags, then per colour
    // attachment its index and eight words (format, samples, load, store, stencil load, stencil store, initial and
    // final layout), the depth-stencil's likewise, then the resolves' (an unused one's index VK_ATTACHMENT_UNUSED).
    if (format.size() < 7)
        return refuse(QStringLiteral("the render pass's serialized form is short"));
    const quint32 colours = format[1], resolves = format[2];
    const bool depth = format[3] != 0;
    if (format[4] || format[5] || format[6])
        return refuse(QStringLiteral("a depth resolve, shading-rate map or multiview render pass"));
    if (colours > 8 || resolves != colours
        || format.size() != 7 + 9 * qsizetype(colours + resolves + (depth ? 1 : 0)))
        return refuse(QStringLiteral("the render pass's serialized form does not read"));
    const auto entry = [&format](qsizetype index, int word) { return format[7 + 9 * index + 1 + word]; };
    const auto index = [&format](qsizetype index) { return format[7 + 9 * index]; };
    const auto flagsOf = [](bool srgb) {
        return srgb ? QRhiTexture::Flags(QRhiTexture::RenderTarget | QRhiTexture::sRGB)
                    : QRhiTexture::Flags(QRhiTexture::RenderTarget);
    };
    Pass pass;
    auto own = [&pass](auto *resource) {
        pass.owned.append(resource);
        return resource;
    };
    const QSize size(16, 16);
    QString why;
    QList<QRhiColorAttachment> attachments;
    QRhiTextureRenderTargetDescription description;
    QRhiTextureRenderTarget::Flags targetFlags;
    for (quint32 c = 0; c < colours && why.isEmpty(); ++c) {
        QRhiTexture::Format f;
        bool srgb = false;
        if (!textureFormat(entry(c, 0), &f, &srgb)) {
            why = QStringLiteral("colour attachment %1: VkFormat %2").arg(c).arg(entry(c, 0));
            break;
        }
        if (entry(c, 2) == VK_ATTACHMENT_LOAD_OP_LOAD)
            targetFlags |= QRhiTextureRenderTarget::PreserveColorContents;
        QRhiTexture *colour = own(m_rhi->newTexture(f, size, int(entry(c, 1)), flagsOf(srgb)));
        if (!createTexture(colour)) {         // a multisampled one without sampler state (gl_sampler_state.h)
            why = QStringLiteral("colour attachment %1 could not be created").arg(c);
            break;
        }
        QRhiColorAttachment attachment(colour);
        const qsizetype resolve = qsizetype(colours) + (depth ? 1 : 0) + c;
        if (index(resolve) != VK_ATTACHMENT_UNUSED) {
            if (!textureFormat(entry(resolve, 0), &f, &srgb)) {
                why = QStringLiteral("resolve attachment %1: VkFormat %2").arg(c).arg(entry(resolve, 0));
                break;
            }
            QRhiTexture *resolved = own(m_rhi->newTexture(f, size, 1, flagsOf(srgb)));
            if (!createTexture(resolved)) {
                why = QStringLiteral("resolve attachment %1 could not be created").arg(c);
                break;
            }
            attachment.setResolveTexture(resolved);
        }
        attachments.append(attachment);
    }
    if (why.isEmpty() && depth) {
        QRhiTexture::Format f;
        bool srgb = false;
        if (!textureFormat(entry(colours, 0), &f, &srgb)) {
            why = QStringLiteral("the depth attachment's VkFormat %1").arg(entry(colours, 0));
        } else {
            QRhiTexture *depthTexture = own(m_rhi->newTexture(f, size, int(entry(colours, 1)),
                                                              QRhiTexture::RenderTarget));
            if (!createTexture(depthTexture))
                why = QStringLiteral("the depth attachment could not be created");
            description.setDepthTexture(depthTexture);
            if (entry(colours, 2) == VK_ATTACHMENT_LOAD_OP_LOAD)
                targetFlags |= QRhiTextureRenderTarget::PreserveDepthStencilContents;
            if (entry(colours, 3) != VK_ATTACHMENT_STORE_OP_STORE)
                targetFlags |= QRhiTextureRenderTarget::DoNotStoreDepthStencilContents;
        }
    }
    bool made = why.isEmpty();                // every attachment created where it was made
    if (made) {
        description.setColorAttachments(attachments.cbegin(), attachments.cend());
        QRhiTextureRenderTarget *target = own(m_rhi->newTextureRenderTarget(description, targetFlags));
        pass.renderPass = own(target->newCompatibleRenderPassDescriptor());
        target->setRenderPassDescriptor(pass.renderPass);
        made = target->create();
        const QVector<quint32> twin = pass.renderPass->serializedFormat();
        if (made && !(twin.size() == format.size() && std::equal(twin.cbegin(), twin.cend(), format.cbegin()))) {
            why = QStringLiteral("the render pass twin's serialized form differs");
            made = false;
        }
    }
    if (!made) {
        while (!pass.owned.isEmpty())
            delete pass.owned.takeLast();
        return refuse(why.isEmpty() ? QStringLiteral("the render pass twin's attachments could not be created") : why);
    }
    if (m_passes.size() >= kMaxTwins)
        clearPasses();                        // no twin pipeline outlives its prime: nothing names them
    return m_passes.insert(key, pass)->renderPass;
}

QRhiShaderResourceBindings *PrimeWorkshop::bindingSet(const QList<RecipeBinding> &bindings, QString *error)
{
    QList<quint32> words;
    for (const RecipeBinding &b : bindings)
        words << quint32(b.binding) << b.stages << quint32(b.type) << quint32(b.count) << quint32(b.dynamicOffset);
    const QByteArray key = wordsKey(words);
    if (QRhiShaderResourceBindings *found = m_sets.value(key))
        return found;
    using B = QRhiShaderResourceBinding;
    QList<B> list;
    // An array's entries, kept while the set is made (the binding copies them).
    QList<QList<B::TextureAndSampler>> arrays;
    QList<QList<QRhiTexture *>> textureArrays;
    for (const RecipeBinding &b : bindings) {
        const B::StageFlags stages = B::StageFlags::fromInt(int(b.stages));
        const quint32 bytes = 256;            // what a block binds is nothing to its layout
        switch (B::Type(b.type)) {
        case B::UniformBuffer:
            list.append(b.dynamicOffset ? B::uniformBufferWithDynamicOffset(b.binding, stages, m_uniform, bytes)
                                        : B::uniformBuffer(b.binding, stages, m_uniform, 0, bytes));
            break;
        case B::SampledTexture:
            if (b.count == 1) {
                list.append(B::sampledTexture(b.binding, stages, m_sampled, m_sampler));
            } else {
                arrays.append(QList<B::TextureAndSampler>(b.count, B::TextureAndSampler{ m_sampled, m_sampler }));
                list.append(B::sampledTextures(b.binding, stages, b.count, arrays.last().constData()));
            }
            break;
        case B::Texture:
            if (b.count == 1) {
                list.append(B::texture(b.binding, stages, m_sampled));
            } else {
                textureArrays.append(QList<QRhiTexture *>(b.count, m_sampled));
                list.append(B::textures(b.binding, stages, b.count, textureArrays.last().data()));
            }
            break;
        case B::Sampler: list.append(B::sampler(b.binding, stages, m_sampler)); break;
        case B::ImageLoad: list.append(B::imageLoad(b.binding, stages, m_image, 0)); break;
        case B::ImageStore: list.append(B::imageStore(b.binding, stages, m_image, 0)); break;
        case B::ImageLoadStore: list.append(B::imageLoadStore(b.binding, stages, m_image, 0)); break;
        case B::BufferLoad: list.append(B::bufferLoad(b.binding, stages, m_storage)); break;
        case B::BufferStore: list.append(B::bufferStore(b.binding, stages, m_storage)); break;
        case B::BufferLoadStore: list.append(B::bufferLoadStore(b.binding, stages, m_storage)); break;
        default:
            *error = QStringLiteral("binding %1: type %2 has no stand-in").arg(b.binding).arg(b.type);
            return nullptr;
        }
    }
    RhiOwned<QRhiShaderResourceBindings> set(m_rhi->newShaderResourceBindings());
    set->setBindings(list.cbegin(), list.cend());
    if (!set->create()) {
        *error = QStringLiteral("the binding set twin could not be created");
        return nullptr;
    }
    if (m_sets.size() >= kMaxTwins)
        clearSets();
    return *m_sets.insert(key, set.release());
}

bool PrimeWorkshop::supply(PipelineRecipe *recipe, const QList<QByteArray> &packs, QString *why) const
{
    return supplyRecipe(recipe, packs, why) && recipeFits(m_rhi, *recipe, why);
}

bool PrimeWorkshop::prime(const PipelineRecipe &recipe, bool *skipped, QString *error)
{
    *skipped = true;                          // until the driver is asked
    if (!recipe.usable) {
        *error = recipe.why;
        return false;
    }
    const PipelineScope asked(recipe.foreign ? PipelineAsker::List : PipelineAsker::Twin);
    // Every twin is released here: the driver's store keeps the compile.
    QRhiRenderPassDescriptor *pass = nullptr;
    if (recipe.kind != PipelineKind::Compute) {
        pass = renderPass(recipe.renderPass, error);
        if (!pass)
            return false;
    }
    if (recipe.kind == PipelineKind::Mesh) {
        MeshPipelineLayout layout;
        *skipped = !makeMeshPipelineLayout(m_rhi, m_functions, recipe, &layout, error);
        const quint64 pipeline = *skipped ? 0 : createMeshPipeline(recipe, layout, pass, nullptr, error);
        destroyMeshTwin(layout, pipeline);
        return pipeline != 0;
    }
    QRhiShaderResourceBindings *set = standIns(error) ? bindingSet(recipe.bindings, error) : nullptr;
    if (!set)
        return false;
    *skipped = false;
    if (recipe.kind == PipelineKind::Compute) {
        RhiOwned<QRhiComputePipeline> pipeline { doorComputePipeline(m_rhi) };
        configurePipeline(recipe, pipeline.get());
        pipeline->setShaderResourceBindings(set);
        if (createPipeline(pipeline.get()))
            return true;
        *error = QStringLiteral("the compute twin's create failed");
        return false;
    }
    RhiOwned<QRhiGraphicsPipeline> pipeline { doorGraphicsPipeline(m_rhi) };
    configurePipeline(recipe, pipeline.get());
    pipeline->setShaderResourceBindings(set);
    pipeline->setRenderPassDescriptor(pass);
    if (createPipeline(pipeline.get()))
        return true;
    *error = QStringLiteral("the graphics twin's create failed");
    return false;
}

} // namespace srpss_core
