// Generic mode content (N2.9): mode_content.h has the contract.
#include "mode_content.h"

#include "conventions.h"
#include "core_shader_files.h" // shaders/mode.vert (the full-target triangle, v_uv) and clear.frag
#include "frame_work.h"
#include "gl_sampler_state.h" // N5.2h: Qt 6.12.0 sets no sampler state on a multisampled texture
#include "gpu_timer.h"    // N5.2h: a record's unit brackets (GpuUnitScope; null unless time_scene_passes)
#include "item_notifier.h"
#include "pipeline_prime.h" // ABI 59
#include "job_service.h"
#include "pipeline_door.h"
#include "rhi_owned.h"

#include <rhi/qrhi_platform.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QElapsedTimer>
#include <QtCore/QHash>
#include <QtCore/QJsonArray>
#include <QtCore/QScopeGuard>
#include <QtGui/QColor>
#include <QtGui/QVector3D>

#include <cmath>
#include <cstring>
#include <optional>
#include <type_traits>

namespace srpss_core {

namespace fa = frame_abi;

namespace {

// ABI 70: the radical inverse of `index` in `base` (Halton (2, 3)): the upscale step's jitter.
double haltonPoint(int index, int base)
{
    double f = 1.0;
    double r = 0.0;
    while (index > 0) {
        f /= double(base);
        r += f * double(index % base);
        index /= base;
    }
    return r;
}

QAtomicInteger<int> g_liveSources { 0 };
QAtomicInteger<int> g_liveContentObjects { 0 };
// N4.a: the textures (modeTextureCounts).
QAtomicInteger<int> g_liveTextures { 0 };
QAtomicInteger<qint64> g_textureBytes { 0 };
QAtomicInteger<int> g_liveImages { 0 };
QAtomicInteger<qint64> g_imageBytes { 0 };
QAtomicInteger<qint64> g_textureUploads { 0 };
QAtomicInteger<qint64> g_textureChains { 0 };   // ABI 35
QAtomicInteger<qint64> g_surfacePassClears { 0 }; // N5.2h
QAtomicInteger<qint64> g_surfaceDrawClears { 0 };
QAtomicInteger<qint64> g_scenePassClears { 0 };   // N5.2h: scene targets' first runs cleared by the pass / the draw
QAtomicInteger<qint64> g_sceneDrawClears { 0 };
QAtomicInteger<quint64> g_textureGenerations { 0 };
QAtomicInteger<quint64> g_settingsShapes { 0 }; // ABI 94: the names and shapes of settings any source holds

// N5.7a: a still's schema (mode_content.h, "Stills"): no field, no record. Its program is checked against it exactly as
// a stream's (a member the core and the settings do not fill is unfilled), and its frame is packed from it with an
// empty record (the core's members and the settings alone).
const fa::Schema &stillSchema()
{
    static const fa::Schema schema = { "still", 0u, 0u, 0u, 0u, "", nullptr, 0u, nullptr, 0u };
    return schema;
}

// The core's triangle over the whole target, in clip space (as N2.9 drew it).
constexpr float kFullTriangle[6] = { -1.0f, -1.0f, 3.0f, -1.0f, -1.0f, 3.0f };
// Each vertex of the triangle: its clip position, the Visualizer quad's uv (v_uv: y down from the target's top row) and
// the item quad's (vUv: y up), so a pass reads the one it names (mode_program.h) through its own vertex input layout.
constexpr int kVertexFloats = 6;
constexpr int kTriangleFloats = 3 * kVertexFloats;
// The card's, a target's own, the scene's card's (ABI 28: sceneAnchor), each bloom step's first downsample's.
constexpr int kSceneTriangle = 2;
constexpr int kFirstBloomTriangle = 3;
// ABI 42 (N5.6): a cube target's own triangle drawn rows up (cubeTriangle): its two uv flipped in y, so a pass into a
// cube face sees OpenGL's cube-map rows (the face's bottom row at memory row 0, as probe.py's faces hold them).
constexpr int kCubeTriangle = kFirstBloomTriangle + kMaxBloomStages;
constexpr int kScaledSceneTriangle = kCubeTriangle + 1; // ABI 69: the scaled scene's card (scaledSceneCard)
constexpr int kTriangles = kScaledSceneTriangle + 1;
// ABI 32: after the triangles, the card's own quad (cardQuad): six vertices, the two triangles of Python's strip.
constexpr int kCardQuadVertices = 6;
constexpr int kCardQuadFirstFloat = kTriangles * kTriangleFloats;
constexpr int kVertexBufferFloats = kCardQuadFirstFloat + kCardQuadVertices * kVertexFloats;
constexpr quint32 kUvDownOffset = 2 * sizeof(float);
constexpr quint32 kUvUpOffset = 4 * sizeof(float);

// ABI 42: a target's own triangle (`own`, fullTriangle with no card) with both uv flipped in y (a cube face's rows up:
// v_uv's 0 and vUv's 1 at the face's memory row H - 1 instead of 0). The map stays affine over the whole triangle.
void cubeTriangle(const float *own, float *out)
{
    for (int v = 0; v < 3; ++v) {
        const float *in = own + v * kVertexFloats;
        float *o = out + v * kVertexFloats;
        o[0] = in[0];
        o[1] = in[1];
        o[2] = in[2];
        o[3] = 1.0f - in[3];                  // v_uv.y (y down) from the face's bottom row
        o[4] = in[4];
        o[5] = 1.0f - in[5];                  // vUv.y (y up) from the face's bottom row
    }
}

// The triangle's vertices on this backend. The target's top row (texel row 0: conventions.h, F1) lies at the clip y the
// target correction maps the OpenGL-form top (y = +1) to (-1 on OpenGL and Vulkan, +1 on D3D and Metal). Each vertex
// carries two uv:
// - vUv (the item quad's, y up: N4.a's transitions) is the target's own: x = 0.5 x + 0.5, y = 1 - its row from the top;
// - v_uv (the Visualizer quad's, y down: the product 2D shaders' fc = v_uv * u_resolution) is the ITEM's (audit N29
//   round 2, M6): the vertex's target pixel (top-left origin, the content's orientation) through the card's
//   window_from_target and item_from_window rows (the Python renderer's own float32 item_from_fragment), over the item's
//   oriented logical size, composed in double. The map is affine, so the one triangle interpolates it exactly; the
//   target's outward snapping to whole device pixels and the backend's clip orientation do not reach it. With no card
//   it is the target's uv (the harness's probes that set none).
void fullTriangle(QRhi *rhi, const ModeCard &card, const QSize &target, float *out)
{
    const float topClipY = targetCorrection(rhi).map(QVector3D(0.0f, 1.0f, 0.0f)).y();
    const bool fromCard = card.valid && card.orientedSize[0] > 0.0 && card.orientedSize[1] > 0.0 && target.width() > 0
        && target.height() > 0;
    const double *w = card.windowFromTarget;
    const double *m = card.itemFromWindow;
    for (int i = 0; i < 3; ++i) {
        const float x = kFullTriangle[2 * i];
        const float y = kFullTriangle[2 * i + 1];
        const float u = 0.5f * x + 0.5f;
        const float down = topClipY > 0.0f ? 0.5f - 0.5f * y : 0.5f + 0.5f * y;
        float *v = out + i * kVertexFloats;
        v[0] = x;
        v[1] = y;
        v[2] = u;
        v[3] = down;
        if (fromCard) {
            const double px = double(u) * target.width();
            const double py = double(down) * target.height();
            const double wx = w[0] * px + w[1] * py + w[2];
            const double wy = w[3] * px + w[4] * py + w[5];
            v[2] = float((m[0] * wx + m[1] * wy + m[2]) / card.orientedSize[0]);
            v[3] = float((m[3] * wx + m[4] * wy + m[5]) / card.orientedSize[1]);
        }
        v[4] = u;
        v[5] = 1.0f - down;
    }
}

// ABI 32 (the lead's decision, 21 Nov: Spline Curve's long-take residuals fixed at the source): the card's own quad, the
// Python renderer's item quad in the core's target. The full triangle above interpolates v_uv over a primitive three
// times the target's size; float32 attribute interpolation then lands every pixel up to 1e-4 logical pixel away from
// where the Python quad's does, enough to tip pixels on a rounding boundary one level (and, under the composite's own
// rounding on the translucent mask, two): rule (a)'s 11-12 ties and touching pairs on the four 60 s takes
// (.artifacts/evidence/native_core/longclip_recheck/20261121_devcurve_residual_causes/). This quad is Python's:
// - its corners are the item's own (render_contract.quick_visualizer_vertex_source: aPosition 0..1 times the item's
//   size through Qt's item matrix): the oriented item's corner through item_from_window inverted (the Python renderer's
//   float32 rows, as fullTriangle reads them) and window_from_target inverted, composed in double;
// - its v_uv is exact: the physical corner (0 or 1 each way) turned by the card's quarter turns as Python's vertex stage
//   turns it (logicalUvFromPhysicalUv); vUv is the corner's target uv, as fullTriangle's;
// - its two triangles are Python's strip (corners top-left, top-right, bottom-left, bottom-right; GL_TRIANGLE_STRIP draws
//   (0, 1, 2) and (2, 1, 3)), uploaded as that list, so the diagonal splits the item where Python's does.
// The derivative pairs stay the window's: fine derivatives pair the pixels of the target's 2x2 grid, and the surface
// lies on the window's own 2x2 quads (native_route.py, composite_geometry(quad_aligned=True)), so each pair is the one
// Python's draw in the window takes; the diagonal adds the helper lanes Python's has, on the same pixels. False (the
// caller keeps the full triangle) without a usable card: no card, an empty size or a singular map.
bool cardQuad(QRhi *rhi, const ModeCard &card, const QSize &target, float *out)
{
    if (!card.valid || card.orientedSize[0] <= 0.0 || card.orientedSize[1] <= 0.0 || target.width() <= 0
        || target.height() <= 0)
        return false;
    const double *w = card.windowFromTarget;
    const double *m = card.itemFromWindow;
    const double wDet = w[0] * w[4] - w[1] * w[3];
    const double mDet = m[0] * m[4] - m[1] * m[3];
    if (!(std::abs(wDet) > 0.0) || !(std::abs(mDet) > 0.0))
        return false;
    const float topClipY = targetCorrection(rhi).map(QVector3D(0.0f, 1.0f, 0.0f)).y();
    static const double corners[4][2] = { { 0.0, 0.0 }, { 1.0, 0.0 }, { 0.0, 1.0 }, { 1.0, 1.0 } };
    static const int strip[kCardQuadVertices] = { 0, 1, 2, 2, 1, 3 };
    for (int k = 0; k < kCardQuadVertices; ++k) {
        const double pu = corners[strip[k]][0];
        const double pv = corners[strip[k]][1];
        double lu = pu;
        double lv = pv;
        switch (card.quarters & 3) {
        case 1:
            lu = pv;
            lv = 1.0 - pu;
            break;
        case 2:
            lu = 1.0 - pu;
            lv = 1.0 - pv;
            break;
        case 3:
            lu = 1.0 - pv;
            lv = pu;
            break;
        default:
            break;
        }
        const double ix = lu * card.orientedSize[0] - m[2];
        const double iy = lv * card.orientedSize[1] - m[5];
        const double wx = (m[4] * ix - m[1] * iy) / mDet - w[2];
        const double wy = (-m[3] * ix + m[0] * iy) / mDet - w[5];
        const double tx = (w[4] * wx - w[1] * wy) / wDet;
        const double ty = (-w[3] * wx + w[0] * wy) / wDet;
        const double across = tx / target.width();
        const double down = ty / target.height();
        float *v = out + k * kVertexFloats;
        v[0] = float(2.0 * across - 1.0);
        v[1] = float(topClipY > 0.0f ? 1.0 - 2.0 * down : 2.0 * down - 1.0);
        v[2] = float(lu);
        v[3] = float(lv);
        v[4] = float(across);
        v[5] = float(1.0 - down);
    }
    return true;
}

} // namespace

bool parseModeTextureFormat(const QString &text, ModeTextureFormat *out)
{
    if (text == QLatin1String("rgba8"))
        *out = ModeTextureFormat::RGBA8;
    else if (text == QLatin1String("rgba16f"))
        *out = ModeTextureFormat::RGBA16F;
    else if (text == QLatin1String("rgba32f"))
        *out = ModeTextureFormat::RGBA32F;    // ABI 37
    else if (text == QLatin1String("r32f"))
        *out = ModeTextureFormat::R32F;       // ABI 43
    else
        return false;
    return true;
}

QString modeTextureFormatName(ModeTextureFormat format)
{
    switch (format) {
    case ModeTextureFormat::RGBA16F:
        return QStringLiteral("rgba16f");
    case ModeTextureFormat::RGBA32F:
        return QStringLiteral("rgba32f");     // ABI 37
    case ModeTextureFormat::R32F:
        return QStringLiteral("r32f");        // ABI 43
    case ModeTextureFormat::RGBA8:
        break;
    }
    return QStringLiteral("rgba8");
}

QRhiTexture::Format modeTextureRhiFormat(ModeTextureFormat format)
{
    switch (format) {
    case ModeTextureFormat::RGBA16F:
        return QRhiTexture::RGBA16F;
    case ModeTextureFormat::RGBA32F:
        return QRhiTexture::RGBA32F;          // ABI 37
    case ModeTextureFormat::R32F:
        return QRhiTexture::R32F;             // ABI 43
    case ModeTextureFormat::RGBA8:
        break;
    }
    return QRhiTexture::RGBA8;
}

int modeTextureTexelBytes(ModeTextureFormat format)
{
    switch (format) {
    case ModeTextureFormat::RGBA16F:
        return 8;
    case ModeTextureFormat::RGBA32F:
        return 16;                            // ABI 37
    case ModeTextureFormat::R32F:
        return 4;                             // ABI 43
    case ModeTextureFormat::RGBA8:
        break;
    }
    return 4;
}

qint64 modeTextureBytes(const QSize &size, bool mips, ModeTextureFormat format)
{
    qint64 bytes = 0;
    int w = size.width();
    int h = size.height();
    if (w < 1 || h < 1)
        return 0;
    const qint64 texel = modeTextureTexelBytes(format);
    for (;;) {
        bytes += qint64(w) * qint64(h) * texel;
        if (!mips || (w == 1 && h == 1))
            break;
        w = qMax(1, w / 2);
        h = qMax(1, h / 2);
    }
    return bytes;
}

qint64 rgba8TextureBytes(const QSize &size, bool mips)
{
    return modeTextureBytes(size, mips, ModeTextureFormat::RGBA8);
}

TextureImage::TextureImage(const PixelBytes &pixelsIn, const QSize &sizeIn, bool mipsIn, ModeTextureFormat formatIn)
    : owner(pixelsIn.owner), pixels(pixelsIn.bytes), size(sizeIn), mips(mipsIn), format(formatIn)
{
    g_liveImages.fetchAndAddRelaxed(1);
    g_imageBytes.fetchAndAddRelaxed(qint64(pixels.size()));
}

TextureImage::~TextureImage()
{
    g_liveImages.fetchAndAddRelaxed(-1);
    g_imageBytes.fetchAndAddRelaxed(-qint64(pixels.size()));
}

ModeTextureCounts modeTextureCounts()
{
    ModeTextureCounts c;
    c.textures = g_liveTextures.loadRelaxed();
    c.textureBytes = g_textureBytes.loadRelaxed();
    c.images = g_liveImages.loadRelaxed();
    c.imageBytes = g_imageBytes.loadRelaxed();
    c.uploads = g_textureUploads.loadRelaxed();
    c.chains = g_textureChains.loadRelaxed();  // ABI 35
    c.surfacePassClears = g_surfacePassClears.loadRelaxed(); // N5.2h
    c.surfaceDrawClears = g_surfaceDrawClears.loadRelaxed();
    c.scenePassClears = g_scenePassClears.loadRelaxed();
    c.sceneDrawClears = g_sceneDrawClears.loadRelaxed();
    return c;
}

// ------------------------------------------------------------------------------------------------- the program

int modeContentObjects()
{
    return g_liveContentObjects.loadRelaxed();
}

// ------------------------------------------------------------------------------------------------- the source

ModeSource::ModeSource() : m_notifier(std::make_shared<ItemNotifier>())
{
    g_liveSources.fetchAndAddRelaxed(1);
}

ModeSource::~ModeSource()
{
    releaseRetired();
    g_liveSources.fetchAndAddRelaxed(-1);
}

int ModeSource::liveSources()
{
    return g_liveSources.loadRelaxed();
}

bool ModeSource::admit(const ModeProgram &program, const QSharedPointer<const RuntimeSchema> &schema,
                       const SettingValues *settings, PackedSettings *packed, bool *ready, QString *error) const
{
    *ready = false;
    *packed = PackedSettings();
    if (!program.valid())
        return true;                          // nothing to check against yet
    // A still (N5.7a) is checked against its empty schema: no record, so every member is the core's or a setting.
    const fa::Schema *checked = schema ? &schema->schema() : (m_still ? &stillSchema() : nullptr);
    if (!schema && m_still && program.hasCompute() && !program.computeOnDrawOnly()) {
        // ABI 37 (N4.i): a still's compute entry derives from what the record draws ("trigger": "draw") or is refused.
        *error = QStringLiteral("a still draws no compute but entries triggered by \"draw\" (N3.3: a compute entry's "
                                "work comes with the record; ABI 37: or with what the record draws)");
        return false;
    }
    if (!program.check(checked, settings, ready, error))
        return false;
    // Packed now (the settings given, or none when the core and the record fill every member: audit L5).
    if (settings || *ready)
        return program.packSettings(settings ? *settings : SettingValues(), packed, error);
    return true;
}

bool ModeSource::acceptStream(const PacketReaderConfig &config, QString *error)
{
    if (m_still) {
        *error = QStringLiteral("a still draws no stream (N5.7a): its frame is its textures, settings and card");
        return false;
    }
    if (!config.runtimeSchema) {
        *error = QStringLiteral("a mode's stream is bound with its schema");
        return false;
    }
    if (config.pauseInCopy) {
        *error = QStringLiteral("pause_in_copy is the reader harness's and the Spectrum item's hook, not a mode's");
        return false;
    }
    PackedSettings packed;
    bool ready = false;
    if (!admit(m_program, config.runtimeSchema, m_hasSettings ? &m_settings : nullptr, &packed, &ready, error))
        return false;
    m_schema = config.runtimeSchema;
    m_packed = packed;
    m_ready = ready;
    ++m_generation;
    ++m_buildGeneration;
    return true;
}

void ModeSource::streamUnbound()
{
    // Under m_mutex. With no stream there is no schema for a program to meet: a program (another transition's, say)
    // given before the next bind is checked against that bind's schema, not the stream that went (N4.a).
    m_schema.reset();
    m_ready = false;
    ++m_generation;
    ++m_buildGeneration;
}

void ModeSource::holdSettings(const SettingValues &settings)
{
    if (!m_hasSettings || !settings.sameShape(m_settings))
        m_settingsShape = g_settingsShapes.fetchAndAddRelaxed(1) + 1;
    m_settings = settings;
    m_hasSettings = true;
}

bool ModeSource::setProgram(const ModeProgram &program, const SettingValues *settings, QString *error)
{
    QMutexLocker lock(&m_mutex);
    for (const ModeTexture &texture : m_textures) {
        const QString fits = program.textureFits(texture.name, texture.mips);
        if (!fits.isEmpty()) {
            *error = QStringLiteral("the program does not take the item's textures: %1").arg(fits);
            return false;
        }
    }
    const SettingValues *kept = settings ? settings : (m_hasSettings ? &m_settings : nullptr);
    PackedSettings packed;
    bool ready = false;
    if (!admit(program, m_schema, kept, &packed, &ready, error)) {
        *error = QStringLiteral("the program does not take %1: %2")
                     .arg(settings ? QStringLiteral("the given settings") : QStringLiteral("the current settings"),
                          *error);
        return false;
    }
    if (settings)
        holdSettings(*settings);
    m_program = program;
    m_program.drawSettings = packed.drawn;    // N3.2
    m_packed = packed;
    m_ready = ready;
    // N3.1 audit 2, M3: the new program's declarations size its targets; a size set through setTargetSize before it
    // was the old program's.
    m_targetSizes.clear();
    m_imageSizes.clear();                     // N3.3: likewise its storage images
    ++m_generation;
    ++m_buildGeneration;
    return true;
}

bool ModeSource::setStill(bool still, QString *error)
{
    QMutexLocker lock(&m_mutex);
    if (still == m_still)
        return true;
    if (still && (m_schema || m_current)) {
        *error = QStringLiteral("a still draws no stream: the mode's stream is unbound first");
        return false;
    }
    // The program as it stands is checked against what the item now draws from (the still's empty schema, or nothing
    // until a stream is bound): refused, the item stays as it was.
    m_still = still;
    PackedSettings packed;
    bool ready = false;
    if (!admit(m_program, m_schema, m_hasSettings ? &m_settings : nullptr, &packed, &ready, error)) {
        m_still = !still;
        *error = QStringLiteral("the program cannot be drawn as a still: %1").arg(*error);
        return false;
    }
    m_packed = packed;
    m_ready = ready;
    ++m_generation;
    ++m_buildGeneration;
    return true;
}

bool ModeSource::setSettings(const SettingValues &settings, QString *error)
{
    QMutexLocker lock(&m_mutex);
    if (!m_program.valid()) {
        *error = QStringLiteral("a mode's settings come after its program");
        return false;
    }
    const bool sameShape = m_hasSettings && settings.sameShape(m_settings);
    if (sameShape && m_ready)
        return takeNumbers(settings.numbers.constData(), error);
    if (sameShape && m_settings.holds(settings.numbers.constData()))
        return true;                          // unchanged: nothing is checked or recorded (admitted when they came)
    PackedSettings packed;
    bool ready = false;
    if (!admit(m_program, m_schema, &settings, &packed, &ready, error))
        return false;
    holdSettings(settings);
    m_program.drawSettings = packed.drawn;    // N3.2
    m_packed = packed;
    m_ready = ready;
    ++m_generation;
    ++m_buildGeneration;
    return true;
}

quint64 ModeSource::settingsShape() const
{
    QMutexLocker lock(&m_mutex);
    return m_settingsShape;
}

bool ModeSource::setNumbers(quint64 shape, const double *numbers, qsizetype count, bool *taken, QString *error)
{
    QMutexLocker lock(&m_mutex);
    // `m_ready`: the program, the schema (or the still) and these names were admitted together, and nothing since took
    // one of them away (every change of one admits all again; an unbound stream leaves nothing ready).
    *taken = m_ready && m_hasSettings && shape == m_settingsShape && count == m_settings.numbers.size();
    return !*taken || takeNumbers(numbers, error);
}

bool ModeSource::takeNumbers(const double *numbers, QString *error)
{
    if (m_settings.holds(numbers))
        return true;                          // unchanged: nothing is recorded
    PackedSettings packed = m_packed;         // shared until written: a refused number leaves what is held as it was
    bool build = false;
    if (!packed.put(numbers, m_settings.numbers.constData(), &build, error))
        return false;
    std::memcpy(m_settings.numbers.data(), numbers, size_t(m_settings.numbers.size()) * sizeof(double));
    m_program.drawSettings = packed.drawn;
    m_packed = packed;
    ++m_generation;
    if (build)
        ++m_buildGeneration;
    return true;
}

void ModeSource::setCard(const ModeCard &card)
{
    QMutexLocker lock(&m_mutex);
    if (card == m_card)
        return;
    m_card = card;
    ++m_generation;                           // not the build's (L4): no pipeline reads the card
}

bool ModeSource::setTexture(const QByteArray &name, const PixelBytes &pixels, const QSize &size, bool mips,
                            QString *error, bool inFrame, ModeTextureFormat format)
{
    if (!passName(name)) {
        *error = QStringLiteral("a texture's name is an identifier (a-z, 0-9, _; at most 64)");
        return false;
    }
    if (size.width() < 1 || size.height() < 1 || size.width() > kMaxTextureSide || size.height() > kMaxTextureSide) {
        *error = QStringLiteral("texture '%1': its size is 1 to %2 pixels a side").arg(QString::fromLatin1(name))
                     .arg(kMaxTextureSide);
        return false;
    }
    if (qint64(pixels.bytes.size()) != qint64(size.width()) * qint64(size.height()) * modeTextureTexelBytes(format)) {
        *error = QStringLiteral("texture '%1': %2 bytes are not %3 x %4 %5 pixels, rows top first and tight")
                     .arg(QString::fromLatin1(name)).arg(pixels.bytes.size()).arg(size.width()).arg(size.height())
                     .arg(modeTextureFormatName(format).toUpper());
        return false;
    }
    if (mips && format == ModeTextureFormat::RGBA32F) {
        // ABI 37: the box kernel makes RGBA8 and RGBA16F chains only (mip_chain.h); a float table has no levels.
        *error = QStringLiteral("texture '%1': an rgba32f texture has no mips").arg(QString::fromLatin1(name));
        return false;
    }
    if (mips && format == ModeTextureFormat::R32F) {
        // ABI 43: likewise a field's r32f output.
        *error = QStringLiteral("texture '%1': an r32f texture has no mips").arg(QString::fromLatin1(name));
        return false;
    }
    QMutexLocker lock(&m_mutex);
    const QString fits = m_program.textureFits(name, mips);
    if (!fits.isEmpty()) {
        *error = fits;
        return false;
    }
    ModeTexture *slot = nullptr;
    for (ModeTexture &texture : m_textures) {
        if (texture.name == name)
            slot = &texture;
    }
    if (!slot) {
        if (m_textures.size() >= kMaxModeTextures) {
            *error = QStringLiteral("an item holds at most %1 textures").arg(kMaxModeTextures);
            return false;
        }
        m_textures.append(ModeTexture());
        slot = &m_textures.last();
        slot->name = name;
    }
    slot->generation = g_textureGenerations.fetchAndAddRelaxed(1) + 1;
    slot->size = size;
    slot->mips = mips;
    slot->format = format;                    // ABI 33
    slot->inFrame = inFrame;
    slot->image = QSharedPointer<TextureImage>::create(pixels, size, mips, format); // the one it replaces (if not taken) goes
    slot->field.reset();                      // ABI 43: pixels now, no longer a field's output
    slot->fieldOutput = -1;
    slot->fieldDeadlineMs = 0;
    ++m_generation;
    ++m_buildGeneration;
    return true;
}

bool ModeSource::setField(const std::shared_ptr<const FieldRecipe> &recipe, const PixelBytes &pixels, const QSize &size,
                          bool inFrame, int deadlineMs, QString *error)
{
    if (!recipe || recipe->outputs.isEmpty() || recipe->dispatches.isEmpty()) {
        *error = QStringLiteral("a field needs an admitted recipe with outputs");
        return false;
    }
    if (deadlineMs < 0 || deadlineMs > kMaxFieldDeadlineMs) {
        *error = QStringLiteral("a field's deadline is 0 to %1 ms").arg(kMaxFieldDeadlineMs);
        return false;
    }
    QSharedPointer<TextureImage> image;
    if (!pixels.bytes.isEmpty()) {
        if (recipe->input.isEmpty()) {
            *error = QStringLiteral("the field's recipe samples no input: it takes no pixels");
            return false;
        }
        if (size.width() < 1 || size.height() < 1 || size.width() > kMaxTextureSide || size.height() > kMaxTextureSide
            || qint64(pixels.bytes.size()) != qint64(size.width()) * qint64(size.height()) * 4) {
            *error = QStringLiteral("the field's input pixels are not %1 x %2 RGBA8, rows top first and tight")
                         .arg(size.width()).arg(size.height());
            return false;
        }
        image = QSharedPointer<TextureImage>::create(pixels, size, false, ModeTextureFormat::RGBA8);
    }
    QMutexLocker lock(&m_mutex);
    int added = 0;
    for (const FieldOutput &output : recipe->outputs) {
        const QString fits = m_program.textureFits(output.texture, false);
        if (!fits.isEmpty()) {
            *error = fits;
            return false;
        }
        bool held = false;
        for (const ModeTexture &texture : m_textures)
            held = held || texture.name == output.texture;
        added += held ? 0 : 1;
    }
    if (m_textures.size() + added > kMaxModeTextures) {
        *error = QStringLiteral("an item holds at most %1 textures").arg(kMaxModeTextures);
        return false;
    }
    const quint64 generation = g_textureGenerations.fetchAndAddRelaxed(1) + 1; // one for every output
    for (int i = 0; i < int(recipe->outputs.size()); ++i) {
        const QByteArray &name = recipe->outputs.at(i).texture;
        ModeTexture *slot = nullptr;
        for (ModeTexture &texture : m_textures) {
            if (texture.name == name)
                slot = &texture;
        }
        if (!slot) {
            m_textures.append(ModeTexture());
            slot = &m_textures.last();
            slot->name = name;
        }
        slot->generation = generation;
        slot->size = recipe->outputSize(i);
        slot->mips = false;
        slot->format = recipe->outputFormat(i);
        slot->inFrame = inFrame;
        slot->image = i == 0 ? image : QSharedPointer<TextureImage>();
        slot->field = recipe;
        slot->fieldOutput = i;
        slot->fieldDeadlineMs = deadlineMs;
    }
    ++m_generation;
    ++m_buildGeneration;
    return true;
}

bool ModeSource::removeTexture(const QByteArray &name, QString *error)
{
    QMutexLocker lock(&m_mutex);
    for (int i = 0; i < m_textures.size(); ++i) {
        if (m_textures.at(i).name == name) {
            m_textures.removeAt(i);           // its image (if not taken) goes; its QRhiTexture at the next record
            ++m_generation;
            ++m_buildGeneration;
            return true;
        }
    }
    *error = QStringLiteral("the item holds no texture '%1'").arg(QString::fromLatin1(name));
    return false;
}

bool ModeSource::setMesh(const QByteArray &name, const QByteArray &declaration, const QByteArray &vertices,
                         const QByteArray &instances, QString *error)
{
    ModeMesh mesh;
    if (!makeModeMesh(name, declaration, vertices, instances, &mesh, error))
        return false;
    QMutexLocker lock(&m_mutex);
    for (ModeMesh &held : m_meshes) {
        if (held.name == name) {
            held = mesh;                          // the one it replaces (if not taken) goes
            ++m_generation;
            ++m_buildGeneration;
            return true;
        }
    }
    if (m_meshes.size() >= kMaxModeMeshes) {
        *error = QStringLiteral("an item holds at most %1 meshes").arg(kMaxModeMeshes);
        return false;
    }
    m_meshes.append(mesh);
    ++m_generation;
    ++m_buildGeneration;
    return true;
}

bool ModeSource::removeMesh(const QByteArray &name, QString *error)
{
    QMutexLocker lock(&m_mutex);
    for (int i = 0; i < m_meshes.size(); ++i) {
        if (m_meshes.at(i).name == name) {
            m_meshes.removeAt(i);                 // its bytes (if not taken) go; its buffers at the next record
            ++m_generation;
            ++m_buildGeneration;
            return true;
        }
    }
    *error = QStringLiteral("the item holds no mesh '%1'").arg(QString::fromLatin1(name));
    return false;
}

QSharedPointer<MeshImage> ModeSource::takeMeshImage(const QByteArray &name)
{
    for (ModeMesh &mesh : m_drawnMeshes) {
        if (mesh.name == name) {
            QSharedPointer<MeshImage> image = mesh.image;
            mesh.image.reset();
            return image;
        }
    }
    return QSharedPointer<MeshImage>();
}

void ModeSource::noteMeshBuffers(const QJsonObject &state)
{
    QMutexLocker lock(&m_textureReportMutex);
    m_meshBuffersState = state;
}

QSharedPointer<TextureImage> ModeSource::takeTextureImage(const QByteArray &name)
{
    for (ModeTexture &texture : m_drawnTextures) {
        if (texture.name == name) {
            QSharedPointer<TextureImage> image = texture.image;
            texture.image.reset();
            return image;
        }
    }
    return QSharedPointer<TextureImage>();
}

void ModeSource::noteTextures(const TextureReport &report)
{
    QMutexLocker lock(&m_textureReportMutex);
    m_textureReport = report;
}

void ModeSource::noteImageChange(const ImageChangeRecord &record)
{
    QMutexLocker lock(&m_textureReportMutex);
    m_imageChanges.append(record);
    while (m_imageChanges.size() > kImageChangeRecords)
        m_imageChanges.removeFirst();
}

void ModeSource::setGeometryArena(const QByteArray &name)
{
    {
        QMutexLocker lock(&m_textureReportMutex);
        if (m_geometryArenaName == name)
            return;
        m_geometryArenaName = name;
    }
    m_geometryArenaSerial.fetchAndAddRelease(1);
}

QByteArray ModeSource::geometryArenaName() const
{
    QMutexLocker lock(&m_textureReportMutex);
    return m_geometryArenaName;
}

void ModeSource::texturesLost(const QStringList &names)
{
    m_notifier->texturesLost(names); // queued to the GUI thread (item_notifier.h)
}

void ModeSource::texturesReady(const QStringList &names)
{
    m_notifier->texturesReady(names); // ABI 43: queued to the GUI thread (item_notifier.h)
}

void ModeSource::askWarmRecord()
{
    m_warmRecordAsked = true;
    m_notifier->requestFrame(); // the coalesced item update() (item_notifier.h)
}

bool ModeSource::setTargetSize(const QByteArray &name, const QSize &size, QString *error)
{
    if (size.width() < 1 || size.height() < 1 || size.width() > 16384 || size.height() > 16384) {
        *error = QStringLiteral("target '%1': a size is 1 to 16384 pixels a side").arg(QString::fromLatin1(name));
        return false;
    }
    QMutexLocker lock(&m_mutex);
    bool explicitTarget = false;
    for (const TargetDeclaration &target : m_program.targets)
        explicitTarget = explicitTarget || (target.name == name && !target.surfaceSized());
    if (!explicitTarget) {
        *error = QStringLiteral("the program declares no explicit-size target '%1' (a surface-sized target follows the "
                                "surface)").arg(QString::fromLatin1(name));
        return false;
    }
    for (TargetDeclaration &set : m_targetSizes) {
        if (set.name == name) {
            if (set.size == size)
                return true;                  // unchanged: nothing is recorded
            set.size = size;
            ++m_generation;
            ++m_buildGeneration;              // the content's latch tries a failed allocation again
            return true;
        }
    }
    TargetDeclaration set;
    set.name = name;
    set.size = size;
    m_targetSizes.append(set);
    ++m_generation;
    ++m_buildGeneration;
    return true;
}

bool ModeSource::setImageSize(const QByteArray &name, const int *size, QString *error)
{
    QMutexLocker lock(&m_mutex);
    const StorageImageDeclaration *declared = m_program.storageImage(name);
    if (!declared) {
        *error = QStringLiteral("the program declares no storage image '%1'").arg(QString::fromLatin1(name));
        return false;
    }
    if (!storageImageSizeFits(*declared, size, error))
        return false;
    for (StorageImageDeclaration &set : m_imageSizes) {
        if (set.name == name) {
            if (std::memcmp(set.size, size, sizeof(set.size)) == 0)
                return true;                  // unchanged: nothing is recorded
            std::memcpy(set.size, size, sizeof(set.size));
            ++m_generation;
            ++m_buildGeneration;
            return true;
        }
    }
    StorageImageDeclaration set;
    set.name = name;
    std::memcpy(set.size, size, sizeof(set.size));
    m_imageSizes.append(set);
    ++m_generation;
    ++m_buildGeneration;
    return true;
}

void ModeSource::requestStorageRead()
{
    QMutexLocker lock(&m_mutex);
    m_storageReads.fetchAndAddOrdered(1);
    ++m_generation;                           // the next sync records (a readback rides on a record; no new work)
}

void ModeSource::setStorageReadback(const std::shared_ptr<StorageReadback> &readback)
{
    QMutexLocker lock(&m_textureReportMutex);
    m_storageReadback = readback;
}

bool ModeSource::takeStoragePixels(QList<StoragePixels> *out)
{
    QMutexLocker lock(&m_textureReportMutex);
    if (!m_storageReadback || !m_storageReadback->done())
        return false;
    *out = m_storageReadback->take();
    m_storageReadback.reset();
    return true;
}

void ModeSource::requestStorageCapture()
{
    {
        QMutexLocker lock(&m_textureReportMutex);
        m_storageCapture.reset();             // a capture is of the record after this request, never an older one
    }
    QMutexLocker lock(&m_mutex);
    m_storageCaptures.fetchAndAddOrdered(1);
    ++m_generation;                           // the next sync records (the capture rides on a record)
}

QString ModeSource::storageCaptureState() const
{
    if (m_storageCaptures.loadAcquire() == 0)
        return QStringLiteral("none");
    if (m_storageCapturesServed.loadAcquire() != m_storageCaptures.loadAcquire())
        return QStringLiteral("pending");
    QMutexLocker lock(&m_textureReportMutex);
    if (!m_storageCapture)
        return QStringLiteral("none");        // carried away, or served by a record holding no storage
    return m_storageCapture->done() ? QStringLiteral("landed") : QStringLiteral("pending");
}

void ModeSource::setStorageCapture(const std::shared_ptr<StorageReadback> &capture, quint64 served)
{
    {
        QMutexLocker lock(&m_textureReportMutex);
        m_storageCapture = capture && capture->count > 0 ? capture : nullptr;
    }
    m_storageCapturesServed.storeRelease(served);
}

int ModeSource::carryStorageTo(ModeSource *target)
{
    if (!target)
        return 0;
    std::shared_ptr<StorageReadback> capture;
    {
        QMutexLocker lock(&m_textureReportMutex);
        if (m_storageCapture && m_storageCapture->done())
            capture = m_storageCapture;
        m_storageCapture.reset();             // carried once, never again
    }
    const int buffers = capture ? int(capture->items.size()) : 0;
    {
        QMutexLocker lock(&target->m_textureReportMutex);
        target->m_storageSeed = buffers > 0 ? capture : nullptr;
        target->m_storageSeedPending.storeRelease(buffers > 0 ? 1 : 0);
    }
    if (buffers > 0) {
        target->m_storageCarries.fetchAndAddOrdered(1);
        QMutexLocker lock(&target->m_mutex);
        ++target->m_generation;               // the target's next sync records and puts it over its buffers
    }
    return buffers;
}

void ModeSource::withdrawStorageSeed()
{
    QMutexLocker lock(&m_textureReportMutex);
    m_storageSeed.reset();
    m_storageSeedPending.storeRelease(0);
}

std::shared_ptr<StorageReadback> ModeSource::takeStorageSeedFor(const QList<StorageBufferDeclaration> &declared)
{
    QMutexLocker lock(&m_textureReportMutex);
    if (!m_storageSeed)
        return nullptr;
    bool any = false;
    for (const StoragePixels &p : m_storageSeed->items) {
        for (const StorageBufferDeclaration &decl : declared)
            any = any || (!decl.geometry && p.name == QLatin1String(decl.name));
    }
    if (!any)
        return nullptr;                       // the program that declares its buffers is not drawn yet: it waits
    std::shared_ptr<StorageReadback> seed = std::move(m_storageSeed);
    m_storageSeed.reset();
    m_storageSeedPending.storeRelease(0);
    return seed;
}

void ModeSource::noteStorageSeeded(int buffers)
{
    m_storageSeedsApplied.fetchAndAddOrdered(1);
    m_storageSeedBuffers.fetchAndAddOrdered(quint64(qMax(0, buffers)));
}

void ModeSource::noteCheck(const QJsonObject &report)
{
    QMutexLocker lock(&m_textureReportMutex);
    m_checkState = report;
}

void ModeSource::noteStorage(const QJsonObject &state)
{
    QMutexLocker lock(&m_textureReportMutex);
    m_storageState = state;
}

void ModeSource::requestTargetRead()
{
    QMutexLocker lock(&m_mutex);
    m_targetReads.fetchAndAddOrdered(1);
    ++m_generation;                           // the next sync records (a readback rides on a record)
}

void ModeSource::setTargetReadback(const std::shared_ptr<SceneReadback> &readback)
{
    QMutexLocker lock(&m_textureReportMutex);
    m_targetReadback = readback;
}

bool ModeSource::takeTargetPixels(QList<SceneTargetPixels> *out)
{
    QMutexLocker lock(&m_textureReportMutex);
    if (!m_targetReadback || !m_targetReadback->done())
        return false;
    out->clear();
    for (int i = 0; i < m_targetReadback->count; ++i) {
        SceneTargetPixels p = m_targetReadback->pixels.at(i);
        p.data = m_targetReadback->results[i].data;
        if (m_targetReadback->results[i].pixelSize.isValid())
            p.size = m_targetReadback->results[i].pixelSize;
        out->append(p);
    }
    m_targetReadback.reset();
    return true;
}

void ModeSource::noteTargets(const SceneTargetsState &state)
{
    QMutexLocker lock(&m_textureReportMutex);
    m_targetsState = state;
}

bool ModeSource::sync()
{
    bool changed = false;
    {
        QMutexLocker lock(&m_mutex);
        if (m_generation != m_takenGeneration) {
            m_takenGeneration = m_generation;
            m_drawnBuildGeneration = m_buildGeneration;
            m_drawnProgram = m_program;
            m_drawnSettings = m_packed.blocks;
            m_drawnSchema = m_schema;
            m_drawnStill = m_still;
            m_drawnCard = m_card;
            m_drawnReady = m_ready;
            // N3.1: the program's targets with the explicit sizes set since.
            m_drawnTargets = m_program.targets;
            for (TargetDeclaration &target : m_drawnTargets) {
                for (const TargetDeclaration &set : m_targetSizes) {
                    if (set.name == target.name && !target.surfaceSized())
                        target.size = set.size;
                }
            }
            // N3.3: the program's storage images with the sizes set since.
            m_drawnImages = m_program.images;
            for (StorageImageDeclaration &image : m_drawnImages) {
                for (const StorageImageDeclaration &set : m_imageSizes) {
                    if (set.name == image.name)
                        std::memcpy(image.size, set.size, sizeof(image.size));
                }
            }
            // The textures (N4.a): each image moves to the render thread once (the GUI side keeps none); an image of
            // the same generation taken at an earlier sync and not uploaded yet stays.
            QList<ModeTexture> drawn;
            for (ModeTexture &texture : m_textures) {
                ModeTexture taken = texture;
                if (!taken.image) {
                    for (const ModeTexture &before : m_drawnTextures) {
                        if (before.name == texture.name && before.generation == texture.generation)
                            taken.image = before.image;
                    }
                }
                texture.image.reset();
                drawn.append(taken);
            }
            m_drawnTextures = drawn;
            // N3.2: the meshes, the same way (each mesh's bytes move to the render thread once).
            QList<ModeMesh> drawnMeshes;
            for (ModeMesh &mesh : m_meshes) {
                ModeMesh taken = mesh;
                if (!taken.image) {
                    for (const ModeMesh &before : m_drawnMeshes) {
                        if (before.name == mesh.name && before.generation == mesh.generation)
                            taken.image = before.image;
                    }
                }
                mesh.image.reset();
                drawnMeshes.append(taken);
            }
            m_drawnMeshes = drawnMeshes;
            QString missing;
            for (const QByteArray &name : m_program.sampledTextures()) {
                bool held = false;
                for (const ModeTexture &texture : m_textures)
                    held = held || texture.name == name;
                if (!held && missing.isEmpty())
                    missing = QStringLiteral("no texture '%1'").arg(QString::fromLatin1(name));
            }
            m_drawnWaiting = !m_program.valid()     ? QStringLiteral("no program")
                : (!m_schema && !m_still)           ? QStringLiteral("no stream")
                : !m_ready                          ? QStringLiteral("no settings for this program")
                : (m_program.needsCard() && !m_card.valid) ? QStringLiteral("no card")
                                                           : missing;
            changed = true;  // a stream, a program, settings, the card or a texture: recorded once, nothing at rest
        }
    }
    // N3.8: a job of the content finished (published or failed) since the last sync: the next record commits.
    const quint64 finished = m_notifier->jobsFinished();
    if (finished != m_takenJobsFinished) {
        m_takenJobsFinished = finished;
        changed = true;
    }
    // ABI 43: a field job with a deadline is in flight: each frame the item renders records, so the deadline is seen at
    // the first frame past it (the owner asks a frame per tick while it waits; at rest nothing is in flight).
    if (m_fieldsWaiting.loadRelaxed())
        changed = true;
    // ABI 53 (H1): a warming record asked for the next one (askWarmRecord): it records, once per ask.
    if (m_warmRecordAsked) {
        m_warmRecordAsked = false;
        changed = true;
    }
    if (syncStream())
        changed = true;
    return changed;
}

void ModeSource::noteRecorded(bool drawn, const QString &reason, const QJsonObject &facts)
{
    QMutexLocker lock(&m_reportMutex);
    StreamSource::noteRecorded(drawn, reason);
    if (drawn)
        m_drawnGeneration = m_drawnProgram.generation; // ABI 98: this render thread took the program at the sync
    m_recordedFacts = facts;
}

bool ModeSource::programDrawn() const
{
    QMutexLocker lock(&m_mutex);              // stateJson's order: the stream's lock, then the report's
    QMutexLocker reportLock(&m_reportMutex);
    return m_drawnGeneration != 0 && m_drawnGeneration == m_program.generation;
}

void ModeSource::stateInto(QJsonObject &o) const
{
    o.insert(QStringLiteral("schema"), m_schema ? QJsonValue(m_schema->toJson()) : QJsonValue());
    o.insert(QStringLiteral("still"), m_still);
    o.insert(QStringLiteral("program"), m_program.toJson());
    QJsonObject targetSizes;                  // N3.1: the explicit sizes set since the program (audit 2, M3)
    for (const TargetDeclaration &set : m_targetSizes)
        targetSizes.insert(QString::fromLatin1(set.name), QJsonArray { set.size.width(), set.size.height() });
    o.insert(QStringLiteral("target_sizes"), targetSizes);
    o.insert(QStringLiteral("settings"), m_hasSettings ? QJsonValue(m_settings.toJson()) : QJsonValue());
    o.insert(QStringLiteral("ready"), m_ready);
    o.insert(QStringLiteral("card"), m_card.toJson());
    QJsonArray textures;
    for (const ModeTexture &texture : m_textures) {
        QJsonObject t;
        t.insert(QStringLiteral("name"), QString::fromLatin1(texture.name));
        t.insert(QStringLiteral("generation"), double(texture.generation));
        t.insert(QStringLiteral("size"), QJsonArray { texture.size.width(), texture.size.height() });
        t.insert(QStringLiteral("mips"), texture.mips);
        t.insert(QStringLiteral("format"), modeTextureFormatName(texture.format)); // ABI 33
        t.insert(QStringLiteral("in_frame"), texture.inFrame);
        t.insert(QStringLiteral("image_held"), !texture.image.isNull()); // not yet taken by the render thread
        if (texture.field) {                  // ABI 43: a field's output
            t.insert(QStringLiteral("field_output"), texture.fieldOutput);
            t.insert(QStringLiteral("field_input"), QString::fromLatin1(texture.field->input));
            t.insert(QStringLiteral("field_dispatches"), int(texture.field->dispatches.size()));
            t.insert(QStringLiteral("field_deadline_ms"), texture.fieldDeadlineMs);
        }
        textures.append(t);
    }
    o.insert(QStringLiteral("textures"), textures);
    QJsonArray meshes; // N3.2
    for (const ModeMesh &mesh : m_meshes)
        meshes.append(mesh.toJson());
    o.insert(QStringLiteral("meshes"), meshes);
    o.insert(QStringLiteral("textures_lost_edges"), double(m_notifier->lostEdges()));
    o.insert(QStringLiteral("textures_lost_delivered"), double(m_notifier->lostDelivered()));
    o.insert(QStringLiteral("textures_lost_listener"), m_notifier->hasListener());
    o.insert(QStringLiteral("job_frame_requests"), double(m_notifier->frameRequests()));
    o.insert(QStringLiteral("jobs_finished"), double(m_notifier->jobsFinished()));
    QMutexLocker lock(&m_textureReportMutex);
    const TextureReport &r = m_textureReport;
    o.insert(QStringLiteral("texture_uploads"), double(r.uploads));
    o.insert(QStringLiteral("textures_resident"), r.resident);
    o.insert(QStringLiteral("textures_lost"), QJsonArray::fromStringList(r.lost));
    QJsonObject jobs;
    jobs.insert(QStringLiteral("route"), r.route);
    jobs.insert(QStringLiteral("in_frame_uploads"), double(r.inFrameUploads));
    jobs.insert(QStringLiteral("submitted"), double(r.jobsSubmitted));
    jobs.insert(QStringLiteral("committed"), double(r.jobsCommitted));
    jobs.insert(QStringLiteral("fell_back"), double(r.jobsFellBack));
    jobs.insert(QStringLiteral("cancelled"), double(r.jobsCancelled));
    jobs.insert(QStringLiteral("import_failures"), double(r.importFailures));
    jobs.insert(QStringLiteral("pending"), r.jobsPending);
    jobs.insert(QStringLiteral("retired"), double(r.retired));
    jobs.insert(QStringLiteral("rebinds"), double(r.rebinds));
    jobs.insert(QStringLiteral("builds"), double(r.builds)); // ABI 48 (N5.5)
    o.insert(QStringLiteral("texture_jobs"), jobs);
    o.insert(QStringLiteral("still_kept"), double(r.stillKept));
    o.insert(QStringLiteral("waiting_kept"), double(r.waitingKept)); // black flicker: the held frame while waiting
    o.insert(QStringLiteral("warming_kept"), double(r.warmingKept)); // ABI 53: the held frame while the pipelines warm
    QJsonObject fields;                       // ABI 43 (N5.2g)
    fields.insert(QStringLiteral("submitted"), double(r.fieldsSubmitted));
    fields.insert(QStringLiteral("committed"), double(r.fieldsCommitted));
    fields.insert(QStringLiteral("in_frame"), double(r.fieldsInFrame));
    fields.insert(QStringLiteral("past_deadline"), double(r.fieldsPastDeadline));
    fields.insert(QStringLiteral("failures"), double(r.fieldFailures));
    o.insert(QStringLiteral("fields"), fields);
    o.insert(QStringLiteral("textures_ready_edges"), double(m_notifier->readyEdges()));
    o.insert(QStringLiteral("textures_ready_delivered"), double(m_notifier->readyDelivered()));
    o.insert(QStringLiteral("scene_targets"), sceneTargetsStateJson(m_targetsState)); // N3.1 (made here: M5)
    o.insert(QStringLiteral("mesh_buffers"), m_meshBuffersState);                    // N3.2 (noted on object change)
    o.insert(QStringLiteral("storage"), m_storageState);                             // N3.3 (noted at an edge)
    if (!m_checkState.isEmpty())
        o.insert(QStringLiteral("check"), m_checkState);                             // ABI 42 (N5.6), once
    o.insert(QStringLiteral("storage_reads_requested"), double(m_storageReads.loadAcquire()));
    o.insert(QStringLiteral("storage_readback_pending"), m_storageReadback && !m_storageReadback->done());
    QJsonObject carry;                        // N3.9 (ABI 58): a display move's GPU-held history
    carry.insert(QStringLiteral("captures_requested"), double(m_storageCaptures.loadAcquire()));
    carry.insert(QStringLiteral("captures_served"), double(m_storageCapturesServed.loadAcquire()));
    carry.insert(QStringLiteral("capture_landed"), bool(m_storageCapture && m_storageCapture->done()));
    carry.insert(QStringLiteral("carries_in"), double(m_storageCarries.loadAcquire()));
    carry.insert(QStringLiteral("seed_pending"), storageSeedPending());
    carry.insert(QStringLiteral("seeds_applied"), double(m_storageSeedsApplied.loadAcquire()));
    carry.insert(QStringLiteral("seed_buffers"), double(m_storageSeedBuffers.loadAcquire()));
    o.insert(QStringLiteral("storage_carry"), carry);
    o.insert(QStringLiteral("storage_held"), storageHeld());
    o.insert(QStringLiteral("target_reads_requested"), double(m_targetReads.loadAcquire()));
    o.insert(QStringLiteral("target_readback_pending"), m_targetReadback && !m_targetReadback->done());
    o.insert(QStringLiteral("diagnostic_warm_all"), diagnosticWarmAll());
    QJsonArray changes;
    for (const ImageChangeRecord &c : m_imageChanges) {
        QJsonObject e;
        e.insert(QStringLiteral("kind"), c.kind);
        e.insert(QStringLiteral("record_ms"), double(c.recordNs) / 1e6);
        e.insert(QStringLiteral("bytes"), double(c.bytes));
        e.insert(QStringLiteral("edge"), double(c.edge));
        changes.append(e);
    }
    o.insert(QStringLiteral("image_changes"), changes);
}

// ------------------------------------------------------------------------------------------------- the content

struct ModeContent::Resources
{
    struct Pass
    {
        RhiOwned<QRhiBuffer> block;    // unused since N3.2 (the block arena holds every block)
        RhiOwned<QRhiSampler> samplers[kMaxPassSamplers];
        int samplerCount = 0;
        RhiOwned<QRhiShaderResourceBindings> bindings;
        RhiOwned<QRhiGraphicsPipeline> pipeline;
        // N3.2 (D15): the arena's offset of its block (a batched pass: its first batch's), a batch's stride and its
        // batches; the clockwise twin of a pass whose front face is chosen per record; its vertex input bindings; a
        // batched pass recorded as one multi-draw (form 3).
        quint32 blockOffset = 0;
        quint32 blockStride = 0;
        int copies = 0;
        RhiOwned<QRhiGraphicsPipeline> pipelineCw;
        bool meshBinding = false;
        bool instanceBinding = false;
        bool drawParameters = false;
        bool shadingRate = false; // ABI 66: its coarse rate admitted (its pipelines declare UsesShadingRate)
        RhiOwned<QRhiComputePipeline> computePipeline; // N3.3: a compute entry's
        std::unique_ptr<MeshShaderPass> mesh; // ABI 86: its mesh form, where the device draws it
        std::unique_ptr<MeshShaderPass> meshDepth; // ABI 95: that form's depth alone, drawn before it ("depth_first")
        QList<MeshValue> meshValues;          // what each reads at this record (takeMeshReads)
        QList<MeshValue> meshDepthValues;
        // Audit 4 (H2, M1): the last refusal of its draw (a count its buffers do not hold), its reason made once at the
        // refusal's edge (nothing allocated by the records that repeat it).
        int refusal = 0;
        QString refusalReason;
    };

    // N3.1: a scene target's clearing draw (its clear values, its pipeline over the target's render pass).
    struct TargetClear
    {
        RhiOwned<QRhiBuffer> block;    // unused since N3.2 (the arena)
        RhiOwned<QRhiShaderResourceBindings> bindings;
        RhiOwned<QRhiGraphicsPipeline> pipeline;
        quint32 offset = 0;                   // N3.2: its clear values' offset in the arena
    };

    QRhi *rhi = nullptr;
    QRhiRenderPassDescriptor *pass = nullptr; // the surface target's (not owned)
    RhiOwned<QRhiBuffer> vertices;
    RhiOwned<QRhiBuffer> conventions;
    RhiOwned<QRhiShaderResourceBindings> clearBindings;
    RhiOwned<QRhiGraphicsPipeline> clearPipeline;
    Pass passes[kMaxModePasses];
    int passCount = 0;
    TargetClear targetClears[kMaxSceneTargets]; // N3.1
    int targetClearCount = 0;
    // D14 point 10: a target's nearest resolves (per slot: its block, sampler, bindings over the multisampled source,
    // pipeline over the slot's render pass); null where the slot is not in use.
    struct NearestResolve
    {
        RhiOwned<QRhiBuffer> block;    // unused since N3.2 (the arena)
        RhiOwned<QRhiSampler> sampler;
        RhiOwned<QRhiShaderResourceBindings> bindings;
        RhiOwned<QRhiGraphicsPipeline> pipeline;
        quint32 offset = 0;                   // N3.2: its block's offset in the arena
    };
    NearestResolve nearest[kMaxSceneTargets][kNearestSlots];
    // The vertices uploaded: the card's triangle (fullTriangle for the drawn card and the surface), then (N3.1) the
    // triangle of an explicit-size target (its own uv, no card), then (ABI 27) each bloom step's first downsample's
    // (its own uv moved to the item's own pixel: bloomTriangle); ABI 32: then the card's own quad (cardQuad).
    float triangle[kVertexBufferFloats] = {};
    bool triangleUploaded = false;
    bool staticUploaded = false;
    bool targetsUploaded = false; // N3.1: the clears' values and the captures' blocks
    int objects = 0;
    quint64 generation = 0;     // the program the pipelines were built from
    bool passesBuilt = false;   // false: the clear only (a sampled texture was not uploaded yet)
    quint64 textureObjects = 0; // the texture objects the passes' bindings name
    quint64 sceneLayout = 0;    // N3.1: the scene targets' render-pass descriptors the pipelines were built over
    bool scissorEnabled = true; // harness control: a changed flag rebuilds pipelines before recording
    quint32 conventionsOffset = 0; // N3.2: the conventions block's offset in the arena
    quint64 meshObjects = 0;    // N3.2: the meshes the vertex input layouts were built over
    // ABI 60 (8.W): what each persistent target holds since its last drawn run in this build: its allocation's
    // generation (0: nothing drawn yet; nextTargetGeneration starts at 1), its content size and the key it was drawn
    // at. A new build (a device rebuild, a new program, new texture objects) holds nothing, so its first record draws
    // the run whole.
    struct Held
    {
        quint64 generation = 0;
        QSize content;
        quint32 key = 0;
    };
    Held held[kMaxSceneTargets];
};

namespace {

QRhiSampler::Filter rhiFilter(SamplerFilter filter)
{
    return filter == SamplerFilter::Nearest ? QRhiSampler::Nearest : QRhiSampler::Linear;
}

QRhiSampler::Filter rhiMipFilter(SamplerMips mips)
{
    return mips == SamplerMips::None ? QRhiSampler::None
        : mips == SamplerMips::Nearest ? QRhiSampler::Nearest
                                       : QRhiSampler::Linear;
}

QRhiSampler::AddressMode rhiWrap(SamplerWrap wrap)
{
    return wrap == SamplerWrap::Repeat ? QRhiSampler::Repeat
        : wrap == SamplerWrap::Mirror  ? QRhiSampler::Mirror
                                       : QRhiSampler::ClampToEdge;
}

} // namespace

namespace {
// N3.1: the clear values of a target's attachments (std140 vec4 uClear[4]) and a capture's block (int uHasDepth).
constexpr quint32 kClearBlockBytes = 4 * 4 * sizeof(float);
constexpr quint32 kCaptureBlockBytes = 16;
// D14 point 10: a nearest resolve's block (int uSamples, int uFirstOnly).
constexpr quint32 kNearestBlockBytes = 16;
} // namespace

ModeContent::ModeContent(std::shared_ptr<ModeSource> source, std::shared_ptr<WindowSurfaces> registry)
    : m_source(std::move(source)), m_registry(std::move(registry))
{
}

ModeContent::~ModeContent()
{
    release();
}

int ModeContent::liveResources() const
{
    int textures = 0;
    for (const GpuTexture &texture : m_textures)
        textures += (texture.texture ? 1 : 0) + texture.chain.bindings; // ABI 35: a chain's bindings
    return (m_res ? m_res->objects : 0) + textures + m_targets.liveObjects() + m_meshes.live() + m_streams.live()
        + m_storage.live()                    // N3.3
        + m_post.live()                       // N3.4
        + m_cubePrefilter.liveObjects();      // ABI 42
}

void ModeContent::releasePipelines()
{
    // ABI 53: the queued creates name the pipelines going below (the stages' too): they go first.
    dropPrimes();                             // ABI 59: and their primes (a unit in flight ends alone)
    const bool warming = m_warmNext < m_warmUnits.size();
    m_warmUnits.clear();
    m_warmNext = 0;
    if (warming)
        noteWarm();                           // nothing pending any more (an edge, never per record)
    m_post.releasePipelines();                // N3.4: the stages' pipelines and bindings (made at the build)
    m_cubePrefilter.release();                // ABI 42: its bindings name a cube, its pipeline a stage's descriptor
    if (!m_res)
        return;
    g_liveContentObjects.fetchAndAddRelaxed(-m_res->objects);
    for (int i = m_res->targetClearCount - 1; i >= 0; --i) {
        for (int s = kNearestSlots - 1; s >= 0; --s) {
            Resources::NearestResolve &n = m_res->nearest[i][s];
            n.pipeline.reset();
            n.bindings.reset();
            n.sampler.reset();
            n.block.reset();
        }
        Resources::TargetClear &c = m_res->targetClears[i];
        c.pipeline.reset();
        c.bindings.reset();
        c.block.reset();
    }
    for (int i = m_res->passCount - 1; i >= 0; --i) {
        Resources::Pass &p = m_res->passes[i];
        p.computePipeline.reset();            // N3.3
        for (std::unique_ptr<MeshShaderPass> *form : { &p.meshDepth, &p.mesh }) {
            if (*form)
                (*form)->release(m_registry ? m_registry->edges() : 0); // ABI 86: after the frames in flight
            form->reset();
        }
        p.pipelineCw.reset();                 // N3.2
        p.pipeline.reset();
        p.bindings.reset();
        for (int s = p.samplerCount - 1; s >= 0; --s)
            p.samplers[s].reset();
        p.block.reset();
    }
    m_res->clearPipeline.reset();
    m_res->clearBindings.reset();
    m_res->conventions.reset();
    m_res->vertices.reset();
    m_res.reset();
    m_streams.release();                      // N3.2: the streams and the arena the bindings named (made at the build)
}

void ModeContent::release()
{
    m_drawnTexture = nullptr;                 // the target goes (or the content is replaced): nothing of ours is held
    m_stillSignature.clear();
    m_keptTarget = false;
    releasePipelines();                       // first: their bindings name the textures (and the targets' passes)
    m_post.release();                         // N3.4: the bloom chains and read levels (they read the targets)
    m_postObjectsSeen = 0;
    m_specsProgram = 0;
    m_bloomSpecs.clear();
    m_defocusSpecs.clear();
    m_gateRhi = nullptr;                      // the gate is decided again for the next QRhi
    m_dormant = 0;
    m_upscale.release(m_registry ? m_registry->edges() : 0); // ABI 70: its feature and views, after the frames in flight
    m_targets.release();                      // N3.1: every scene target (D14 point 3: with the content)
    m_targetObjectsSeen = 0;
    m_meshes.release();                       // N3.2 (D15 choice A: with the content)
    m_storage.release();                      // N3.3 (D16 choice B: with the content; a content made again finds it lost)
    m_storageObjectsSeen = 0;
    m_storageNoted = ~quint64(0);
    m_storageHeldHere = false;                // storage made after this is found lost (the source held it)
    m_computeProgram = 0;
    for (ComputeTrack &t : m_compute)
        t = ComputeTrack();
    m_arena.clear();
    m_meshesLost.clear();
    m_waitingValid = false;                   // the waiting reason is made again at the next wait
    for (GpuTexture &texture : m_textures) {
        dropCandidate(texture);               // N3.8: its job cancelled (nothing waits on this thread)
        releaseFront(texture);                // an imported one to the window's retire list
        texture.name.clear();
    }
    m_textureChains.release();                // ABI 35: the box kernel's pipelines (after the chains that bind them)
    m_fieldRecorder.release();                // ABI 43: the in-frame form's pipelines, with the content
    if (m_source)
        m_source->setFieldsWaiting(false);
    m_committed.clear();
    m_fieldFailed.clear();
    m_texturesLost.clear();
    m_textureFailures.clear();
    m_lostNames.clear();
    m_report.jobsPending = 0;
    m_report.resident = 0;
}

// ------------------------------------------------------------------------------------------------- the textures (N4.a, N3.8)

ModeContent::GpuTexture *ModeContent::slot(const QByteArray &name)
{
    for (GpuTexture &texture : m_textures) {
        if (!texture.name.isEmpty() && texture.name == name)
            return &texture;
    }
    return nullptr;
}

ModeContent::GpuTexture *ModeContent::front(const QByteArray &name)
{
    GpuTexture *texture = slot(name);
    return texture && texture->texture ? texture : nullptr;
}

const ModeContent::GpuTexture *ModeContent::front(const QByteArray &name) const
{
    for (const GpuTexture &texture : m_textures) {
        if (texture.texture && texture.name == name)
            return &texture;
    }
    return nullptr;
}

ModeContent::GpuTexture *ModeContent::freeSlot()
{
    for (GpuTexture &texture : m_textures) {
        if (texture.name.isEmpty())
            return &texture;
    }
    return nullptr;
}

const std::shared_ptr<JobService> &ModeContent::jobService(QRhi *rhi)
{
    // Looked up once per QRhi (never per frame): a Vulkan QRhi on a device of the module's that has a job queue.
    if (m_serviceRhi != rhi) {
        m_serviceRhi = rhi;
        m_service.reset();
        if (rhi && rhi->backend() == QRhi::Vulkan) {
            const auto *handles = static_cast<const QRhiVulkanNativeHandles *>(rhi->nativeHandles());
            if (handles && handles->dev)
                m_service = JobService::forDevice(quint64(reinterpret_cast<quintptr>(handles->dev)));
        }
    }
    if (m_service && (m_service->failed() || m_service->stopped()))
        m_service.reset();                    // fails closed: the in-frame form from now on
    return m_service;
}

void ModeContent::releaseFront(GpuTexture &texture)
{
    if (!texture.texture)
        return;
    g_liveTextures.fetchAndAddRelaxed(-1);
    g_textureBytes.fetchAndAddRelaxed(-texture.bytes);
    texture.chain.release();                  // ABI 35: its chain's bindings name it
    texture.chainPending = false;
    texture.texture.reset();                  // QRhi releases its native object (or its import's view) after the frames
    if (texture.frontService && texture.frontOutput) {
        // The job's output itself: released only once Qt's frames that sampled it completed (D9 as built point 6).
        if (m_registry)
            m_registry->retire(texture.frontService, texture.frontOutput);
        ++m_report.retired;
    }
    texture.frontService.reset();
    texture.frontOutput = 0;
    texture.fieldPipelines.clear();
    texture.generation = 0;
    texture.bytes = 0;
    ++m_textureObjects;
}

void ModeContent::dropCandidate(GpuTexture &texture)
{
    if (texture.job) {
        // Superseded, removed or released before the commit (D9 as built point 5).
        // ABI 43: a field job's outputs are released each by its own slot (a pending cancel drops them all).
        if (texture.job->cancel() == UploadJob::Cancelled::Published && texture.jobService)
            texture.jobService->release(texture.job->outputIdOf(qMax(0, texture.fieldOutput))); // never sampled
        ++m_report.jobsCancelled;
    }
    texture.job.reset();
    texture.jobService.reset();
    texture.pixels.reset();
    texture.candidate = 0;
    texture.field.reset();
    texture.fieldOutput = -1;
    texture.fieldDeadlineNs = 0;
    texture.fieldInFrame = false;
}

void ModeContent::clearSlotIfEmpty(GpuTexture &texture)
{
    if (!texture.texture && !texture.candidate)
        texture.name.clear();
}

void ModeContent::retireTextures()
{
    const QList<ModeTexture> &drawn = m_source->drawnTextures();
    // The retire path: a texture the item no longer holds goes now, on the render thread (its job cancelled).
    for (GpuTexture &texture : m_textures) {
        if (texture.name.isEmpty())
            continue;
        bool held = false;
        for (const ModeTexture &d : drawn)
            held = held || d.name == texture.name;
        if (!held) {
            dropCandidate(texture);
            releaseFront(texture);
            texture.name.clear();
        }
    }
    // Lost: a sampled texture whose drawn image this content has neither drawn, nor in flight, nor still to take (a
    // content made again after the upload, or a texture that could not be created). Its owner sends it again; nothing
    // is drawn meanwhile.
    QStringList lost;
    QStringList names;
    for (const QByteArray &name : m_source->drawnProgram().sampledTextures()) {
        for (const ModeTexture &d : drawn) {
            if (d.name != name)
                continue;
            const GpuTexture *s = nullptr;
            for (const GpuTexture &texture : m_textures) {
                if (!texture.name.isEmpty() && texture.name == name)
                    s = &texture;
            }
            const bool drawnNow = s && s->texture && s->generation == d.generation;
            const bool coming = s && s->candidate == d.generation;
            // ABI 43: a field's output is never lost: its recipe makes it again (in the frame, over its input).
            if (!drawnNow && !coming && !d.image && !d.field) {
                lost.append(QString::fromLatin1(name));
                names.append(QString::fromLatin1(name));
            }
        }
    }
    for (const QString &failure : m_textureFailures) {
        const QString name = failure.section(QLatin1Char(' '), 0, 0);
        if (!names.contains(name))
            names.append(name);
    }
    lost.append(m_textureFailures);           // a creation failure (with its reason) stays until a new image
    m_texturesLost = lost;
    // The owner's edge (N4.a's leftover): once per name newly lost, never a state read.
    QStringList newly;
    for (const QString &name : names) {
        if (!m_lostNames.contains(name))
            newly.append(name);
    }
    m_lostNames = names;
    if (!newly.isEmpty())
        m_source->texturesLost(newly);
}

bool ModeContent::uploadInFrame(QRhi *rhi, QRhiResourceUpdateBatch *updates, GpuTexture &gpu,
                                const QSharedPointer<TextureImage> &image, quint64 generation)
{
    const QString label = QString::fromLatin1(gpu.name);
    const QString failure = QStringLiteral("%1 could not be created at %2 x %3").arg(label)
                                .arg(image->size.width()).arg(image->size.height());
    // ABI 35: a chain is the core's box kernel's (image stores into each level), never generateMips.
    const QRhiTexture::Flags flags = image->mips ? (QRhiTexture::MipMapped | QRhiTexture::UsedWithLoadStore)
                                                 : QRhiTexture::Flags();
    const QRhiTexture::Format format = modeTextureRhiFormat(image->format); // ABI 33: RGBA8 or RGBA16F
    if (image->mips && !rhi->isFeatureSupported(QRhi::Compute)) {
        m_textureFailures.append(QStringLiteral("%1 has mips, which need QRhi::Compute (the core's box kernel)")
                                     .arg(label));
        return false;
    }
    if (gpu.texture && gpu.frontOutput)
        releaseFront(gpu);                    // an imported job output is never written in the frame: Qt's own instead
    if (!gpu.texture) {
        gpu.texture.reset(rhi->newTexture(format, image->size, 1, flags));
        gpu.texture->setName(QByteArrayLiteral("srpss core mode texture ") + gpu.name);
        if (!gpu.texture->create()) {
            gpu.texture.reset();
            m_textureFailures.append(failure);
            return false;
        }
        gpu.bytes = 0;
        g_liveTextures.fetchAndAddRelaxed(1);
        ++m_textureObjects;
    } else if (gpu.texture->pixelSize() != image->size || gpu.texture->flags() != flags
               || gpu.texture->format() != format) {
        // Another size, mips or format: the same object recreated, and the bindings that name it made again.
        gpu.texture->setPixelSize(image->size);
        gpu.texture->setFlags(flags);
        gpu.texture->setFormat(format);
        ++m_textureObjects;
        if (!gpu.texture->create()) {
            releaseFront(gpu);
            m_textureFailures.append(failure);
            return false;
        }
    }
    const qint64 bytes = modeTextureBytes(image->size, image->mips, image->format);
    g_textureBytes.fetchAndAddRelaxed(bytes - gpu.bytes);
    gpu.bytes = bytes;
    // The pixels are shared with the batch (no copy). On Vulkan they are read as the batch is sent, in this record, so
    // the image stays until then (ABI 98: they may be its owner's memory). Another backend may read them later.
    const bool lent = image->owner && rhi->backend() != QRhi::Vulkan;
    const QRhiTextureSubresourceUploadDescription level(
        lent ? QByteArray(image->pixels.constData(), image->pixels.size()) : image->pixels);
    m_uploading.append(image);
    uploadTextureCounted(updates, gpu.texture.get(), QRhiTextureUploadDescription(QRhiTextureUploadEntry(0, 0, level)));
    gpu.chain.release();                      // ABI 35: its bindings are made again over this object (the chain's record)
    gpu.chainPending = image->mips;
    gpu.generation = generation;
    ++m_report.uploads;
    ++m_report.inFrameUploads;
    g_textureUploads.fetchAndAddRelaxed(1);
    return true;
}

void ModeContent::recordTextureChains(QRhi *rhi, QRhiCommandBuffer *cb, QRhiResourceUpdateBatch **pending)
{
    for (GpuTexture &gpu : m_textures) {
        if (!gpu.chainPending || !gpu.texture)
            continue;
        gpu.chainPending = false;
        QString error;
        if (!m_textureChains.bind(rhi, gpu.texture.get(), gpu.texture->pixelSize(), &gpu.chain, &error)) {
            // Fail closed: the front goes (its levels would be undefined), named lost with its reason; a new image
            // re-arms it.
            m_textureFailures.append(QStringLiteral("%1 could not make its mip chain: %2")
                                         .arg(QString::fromLatin1(gpu.name), error));
            releaseFront(gpu);
            continue;
        }
        if (*pending) {
            resourceUpdateCounted(cb, *pending); // its level 0 (and the record's other uploads) before the chain
            *pending = nullptr;
        }
        m_textureChains.record(cb, gpu.chain);
        g_textureChains.fetchAndAddRelaxed(1);
    }
}

RhiOwned<QRhiTexture> ModeContent::importTexture(QRhi *rhi, GpuTexture &gpu, const UploadJob &job)
{
    if (job.recipe) {
        // ABI 43: a field job's output (its load-store image, in the layout the job left it), by the slot's index.
        const int o = qBound(0, gpu.fieldOutput, job.outputCount() - 1);
        const QSize size = job.recipe->outputSize(o);
        RhiOwned<QRhiTexture> field(rhi->newTexture(modeTextureRhiFormat(job.recipe->outputFormat(o)), size, 1,
                                                    QRhiTexture::UsedWithLoadStore));
        field->setName(QByteArrayLiteral("srpss core field texture ") + gpu.name + QByteArrayLiteral(" (job output)"));
        if (!field->createFrom({ job.fieldOutputs[o].nativeImage, job.fieldOutputs[o].nativeLayout })) {
            m_textureFailures.append(QStringLiteral("%1 could not be imported from its field job at %2 x %3")
                                         .arg(QString::fromLatin1(gpu.name)).arg(size.width()).arg(size.height()));
            ++m_report.importFailures;
            return nullptr;
        }
        return field;
    }
    // ABI 35: the job uploads level 0 only; the chain is the box kernel's here, after the import (recordTextureChains).
    const QRhiTexture::Flags flags = job.mips ? (QRhiTexture::MipMapped | QRhiTexture::UsedWithLoadStore)
                                              : QRhiTexture::Flags();
    RhiOwned<QRhiTexture> imported(rhi->newTexture(modeTextureRhiFormat(job.format), job.size, 1, flags)); // ABI 33
    imported->setName(QByteArrayLiteral("srpss core mode texture ") + gpu.name + QByteArrayLiteral(" (job output)"));
    // Same queue family as the job queue: an exclusive image needs no ownership transfer (facts C3); Qt's QRhi knows only
    // the layout the job left it in (facts C2) and tracks it from here.
    if (!imported->createFrom({ job.nativeImage, job.nativeLayout })) {
        // The caller releases the output (never sampled) with every other of the item's commit (audit N38 L5).
        m_textureFailures.append(QStringLiteral("%1 could not be imported from its job at %2 x %3")
                                     .arg(QString::fromLatin1(gpu.name)).arg(job.size.width()).arg(job.size.height()));
        ++m_report.importFailures;
        return nullptr;
    }
    return imported;
}

void ModeContent::adoptImport(GpuTexture &gpu, RhiOwned<QRhiTexture> imported, const UploadJob &job)
{
    releaseFront(gpu);                        // the picture it replaces: to the window's retire list, or Qt's own
    gpu.texture = std::move(imported);
    gpu.frontService = gpu.jobService;
    const int o = job.recipe ? qBound(0, gpu.fieldOutput, job.outputCount() - 1) : 0; // ABI 43: its own output
    gpu.frontOutput = job.outputIdOf(o);
    gpu.generation = job.generation;
    gpu.chainPending = job.mips;              // ABI 35: its levels by the box kernel in this record
    gpu.bytes = job.recipe ? job.fieldOutputs[o].bytes : job.outputBytes;
    gpu.fieldPipelines = job.pipelines;
    if (job.recipe) {
        ++m_report.fieldsCommitted;
        if (job.label != m_source->label())
            m_toldLabel.clear();              // it was told under the label it was asked for with: this one's too
    }
    g_liveTextures.fetchAndAddRelaxed(1);
    g_textureBytes.fetchAndAddRelaxed(gpu.bytes);
    ++m_textureObjects;
    ++m_report.uploads;
    ++m_report.jobsCommitted;
    g_textureUploads.fetchAndAddRelaxed(1);
}

QString ModeContent::advanceTextures(QRhi *rhi, QRhiResourceUpdateBatch *updates, qint64 *bytes)
{
    *bytes = 0;
    static const std::shared_ptr<JobService> none;
    const std::shared_ptr<JobService> &held = jobService(rhi);
    const std::shared_ptr<JobService> &service = held && held->uploads() ? held : none; // ABI 88: one that only compiles
    m_report.route = service ? QStringLiteral("job") : QStringLiteral("in_frame");
    bool submitted = false;
    // 1. Each drawn texture with a new image gets its candidate: a job (D9 as built point 2), or its pixels for the
    //    in-frame form (point 4). A newer image supersedes a candidate in flight (point 5).
    for (const ModeTexture &drawn : m_source->drawnTextures()) {
        GpuTexture *gpu = slot(drawn.name);
        if (gpu && gpu->texture && gpu->generation == drawn.generation) {
            if (gpu->candidate) {
                dropCandidate(*gpu);          // never: a candidate is for a newer image than the front
            }
            continue;                         // drawn: nothing again at rest
        }
        if (gpu && gpu->candidate == drawn.generation)
            continue;                         // in flight, or held for the commit
        if (drawn.field) {
            // ABI 43: a field's outputs, all of its recipe at once (one job, or the in-frame form at the commit); a
            // generation the frame could not make is not tried again.
            if (m_fieldFailed.value(drawn.name) != drawn.generation)
                submitted = startField(service, drawn, bytes) || submitted;
            continue;
        }
        const QSharedPointer<TextureImage> image = m_source->takeTextureImage(drawn.name);
        if (!image)
            continue;                         // lost (retireTextures named it)
        if (!gpu) {
            gpu = freeSlot();
            if (!gpu)
                continue;                     // never: an item holds at most kMaxModeTextures, removed ones go first
            gpu->name = drawn.name;
        }
        dropCandidate(*gpu);                  // superseded
        const QString label = QString::fromLatin1(drawn.name);
        for (int i = m_textureFailures.size() - 1; i >= 0; --i) {
            if (m_textureFailures.at(i).startsWith(label + QLatin1Char(' ')))
                m_textureFailures.removeAt(i); // a new image re-arms a failed one
        }
        gpu->candidate = drawn.generation;
        *bytes += qint64(image->pixels.size());
        // ABI 57: diagnostic preparation selects the same canonical in-frame upload at this new-image edge.
        // The source bytes/recorded flag stay intact; no job, wait, extra record or resting-path policy load.
        if (service && !drawn.inFrame && !m_source->diagnosticWarmAll()) {
            auto job = std::make_shared<UploadJob>(drawn.name, drawn.generation, image, m_source->notifier());
            if (service->submit(job)) {
                gpu->job = job;
                gpu->jobService = service;
                ++m_report.jobsSubmitted;
                submitted = true;
                continue;
            }
            // Refused (the service failed or stopped): the in-frame form.
        }
        gpu->pixels = image;
    }
    // 2. The item's textures commit together (point 3): only once every candidate is ready (its job done or failed, or
    //    its pixels held); until then the fronts it holds are drawn. ABI 43: a field job past its deadline gives way to
    //    the in-frame form first (D9 point 2: the transition's start does not wait longer).
    fieldDeadlines();
    bool fieldsWaiting = false;
    for (const GpuTexture &gpu : m_textures)
        fieldsWaiting = fieldsWaiting || (gpu.candidate && gpu.field && gpu.job && gpu.fieldDeadlineNs);
    m_source->setFieldsWaiting(fieldsWaiting);
    int pending = 0;
    bool any = false;
    for (const GpuTexture &gpu : m_textures) {
        if (!gpu.candidate)
            continue;
        any = true;
        if (gpu.job && !jobTerminal(gpu.job->state()))
            ++pending;
    }
    m_report.jobsPending = pending;
    QString kind = submitted ? QStringLiteral("submit") : QString();
    if (!any || pending)
        return kind;
    // 2a. Every published output imported first (audit N38 L5): the item's textures switch only when every import
    //     succeeded. When one fails none of them switches: every published output is released (never sampled), every
    //     candidate dropped, and the changed textures are reported lost together (the owner sends them again); the
    //     fronts drawn meanwhile are all the old pictures, so a new picture is never paired with an old one.
    RhiOwned<QRhiTexture> imported[kMaxModeTextures];
    bool importFailed = false;
    for (int i = 0; i < kMaxModeTextures; ++i) {
        GpuTexture &gpu = m_textures[i];
        if (!gpu.candidate || !gpu.job || gpu.job->state() != JobState::Done)
            continue;
        imported[i] = importTexture(rhi, gpu, *gpu.job);
        importFailed = importFailed || !imported[i];
    }
    if (importFailed) {
        for (int i = 0; i < kMaxModeTextures; ++i) {
            GpuTexture &gpu = m_textures[i];
            if (!gpu.candidate)
                continue;
            imported[i].reset();              // a wrapper only (createFrom owns nothing): nothing native goes with it
            if (gpu.job && gpu.job->state() == JobState::Done) {
                if (gpu.jobService)                             // never sampled (ABI 43: the slot's own output)
                    gpu.jobService->release(gpu.job->outputIdOf(qMax(0, gpu.fieldOutput)));
            }
            const QString label = QString::fromLatin1(gpu.name);
            bool named = false;
            for (const QString &failure : m_textureFailures)
                named = named || failure.startsWith(label + QLatin1Char(' '));
            if (!named) {
                m_textureFailures.append(QStringLiteral("%1 was not switched: another texture of the item could not be "
                                                        "imported (the item's textures switch together)").arg(label));
            }
            gpu.job.reset();
            gpu.jobService.reset();
            gpu.pixels.reset();
            gpu.candidate = 0;
            gpu.field.reset();                // ABI 43
            gpu.fieldOutput = -1;
            gpu.fieldDeadlineNs = 0;
            gpu.fieldInFrame = false;
            clearSlotIfEmpty(gpu);
        }
        m_report.jobsPending = 0;
        return kind;
    }
    // 2b. Every candidate switches.
    bool committedJob = false;
    bool committedInFrame = false;
    for (int i = 0; i < kMaxModeTextures; ++i) {
        GpuTexture &gpu = m_textures[i];
        if (!gpu.candidate)
            continue;
        const quint64 generation = gpu.candidate;
        if (gpu.field) {
            // ABI 43: a field's output: its job's, or the in-frame form, recorded after this (recordFieldsInFrame) over
            // its input's front, which this commit has switched already.
            if (gpu.job && gpu.job->state() == JobState::Done) {
                adoptImport(gpu, std::move(imported[i]), *gpu.job);
                committedJob = true;
                m_committed.append(QString::fromLatin1(gpu.name));
                gpu.candidate = 0;
                gpu.field.reset();
                gpu.fieldOutput = -1;
                gpu.fieldDeadlineNs = 0;
                gpu.fieldInFrame = false;
            } else {
                gpu.fieldInFrame = true;      // failed, abandoned, past its deadline, or never a job
            }
            gpu.job.reset();
            gpu.jobService.reset();
            continue;                         // an in-frame one keeps its candidate until it is recorded
        }
        if (gpu.job) {
            const std::shared_ptr<UploadJob> job = gpu.job;
            if (job->state() == JobState::Done) {
                adoptImport(gpu, std::move(imported[i]), *job);
                committedJob = true;
                m_committed.append(QString::fromLatin1(gpu.name)); // ABI 43: the ready edge's names
            } else {
                // Failed (or abandoned): the in-frame form from the pixels the job kept (fail closed).
                const QSharedPointer<TextureImage> pixels = job->takePixels();
                if (pixels && uploadInFrame(rhi, updates, gpu, pixels, generation)) {
                    ++m_report.jobsFellBack;
                    committedInFrame = true;
                    m_committed.append(QString::fromLatin1(gpu.name)); // ABI 43
                    *bytes += qint64(pixels->pixels.size());
                } else if (!pixels) {
                    // L5: an abandoned job (its service stopped) has its own reason, never an empty one.
                    const QString why = job->state() == JobState::Abandoned
                        ? QStringLiteral("its job was abandoned (the job service stopped)")
                        : (job->error.isEmpty() ? QStringLiteral("its job failed") : job->error);
                    m_textureFailures.append(QStringLiteral("%1 could not be uploaded: %2")
                                                 .arg(QString::fromLatin1(gpu.name), why));
                }
            }
            gpu.job.reset();
            gpu.jobService.reset();
        } else if (gpu.pixels) {
            if (uploadInFrame(rhi, updates, gpu, gpu.pixels, generation)) {
                committedInFrame = true;
                m_committed.append(QString::fromLatin1(gpu.name)); // ABI 43
            }
            gpu.pixels.reset();
        }
        gpu.candidate = 0;
        clearSlotIfEmpty(gpu);
    }
    m_report.jobsPending = 0;
    if (committedJob)
        kind += kind.isEmpty() ? QStringLiteral("commit_job") : QStringLiteral("+commit_job");
    if (committedInFrame)
        kind += kind.isEmpty() ? QStringLiteral("in_frame") : QStringLiteral("+in_frame");
    return kind;
}

bool ModeContent::startField(const std::shared_ptr<JobService> &service, const ModeTexture &first, qint64 *bytes)
{
    const std::shared_ptr<const FieldRecipe> recipe = first.field;
    const quint64 generation = first.generation;
    // The recipe's outputs as drawn (one generation), and its input's pixels (output 0's, when the item sent them).
    QList<const ModeTexture *> outputs;
    QSharedPointer<TextureImage> pixels;
    for (const ModeTexture &d : m_source->drawnTextures()) {
        if (d.field != recipe || d.generation != generation)
            continue;
        outputs.append(&d);
    }
    for (const ModeTexture *d : outputs) {
        if (d->fieldOutput == 0)
            pixels = m_source->takeTextureImage(d->name);
    }
    std::shared_ptr<UploadJob> job;
    // Diagnostic preparation uses the existing in-frame recipe recorder for this new generation, not a job wait.
    if (service && !first.inFrame && (recipe->input.isEmpty() || pixels) && !m_source->diagnosticWarmAll()) {
        job = std::make_shared<UploadJob>(recipe->outputs.first().texture, generation, pixels, recipe,
                                          m_source->notifier());
        job->label = m_source->label();
        if (service->submit(job)) {
            ++m_report.jobsSubmitted;
            ++m_report.fieldsSubmitted;
        } else {
            job.reset();                      // refused (the service failed or stopped): the in-frame form
        }
    }
    if (pixels)
        *bytes += qint64(pixels->pixels.size());
    const qint64 now = jobClockNs();
    for (const ModeTexture *d : outputs) {
        GpuTexture *gpu = slot(d->name);
        if (!gpu) {
            gpu = freeSlot();
            if (!gpu)
                continue;                     // never: an item holds at most kMaxModeTextures, removed ones go first
            gpu->name = d->name;
        }
        dropCandidate(*gpu);                  // superseded
        const QString label = QString::fromLatin1(d->name);
        for (int i = m_textureFailures.size() - 1; i >= 0; --i) {
            if (m_textureFailures.at(i).startsWith(label + QLatin1Char(' ')))
                m_textureFailures.removeAt(i); // a new recipe re-arms a failed one
        }
        gpu->candidate = generation;
        gpu->field = recipe;
        gpu->fieldOutput = d->fieldOutput;
        gpu->job = job;                       // one job for every output of the recipe
        gpu->jobService = job ? service : std::shared_ptr<JobService>();
        gpu->fieldDeadlineNs = job && d->fieldDeadlineMs > 0 ? now + qint64(d->fieldDeadlineMs) * 1000000 : 0;
        gpu->fieldInFrame = false;            // set by the commit only (the input it reads switches with it)
    }
    return bool(job);
}

void ModeContent::fieldDeadlines()
{
    const qint64 now = jobClockNs();
    for (GpuTexture &gpu : m_textures) {
        if (!gpu.candidate || !gpu.field || !gpu.job || !gpu.fieldDeadlineNs || now < gpu.fieldDeadlineNs
            || jobTerminal(gpu.job->state()))
            continue;
        const std::shared_ptr<UploadJob> job = gpu.job;
        // Published or failed meanwhile: committed as it stands. Pending: the job drops what it makes, and every output
        // of its recipe is recorded in the frame at this commit.
        if (job->cancel() != UploadJob::Cancelled::Pending)
            continue;
        ++m_report.fieldsPastDeadline;
        ++m_report.jobsCancelled;
        for (GpuTexture &sibling : m_textures) {
            if (sibling.job != job)
                continue;
            sibling.job.reset();              // ready for the commit, which records it in the frame
            sibling.jobService.reset();
            sibling.fieldDeadlineNs = 0;
        }
    }
}

void ModeContent::recordFieldsInFrame(QRhi *rhi, QRhiCommandBuffer *cb, QRhiResourceUpdateBatch **updates)
{
    for (int i = 0; i < kMaxModeTextures; ++i) {
        GpuTexture &first = m_textures[i];
        if (!first.candidate || !first.field || !first.fieldInFrame || first.job)
            continue;
        const std::shared_ptr<const FieldRecipe> recipe = first.field;
        const quint64 generation = first.candidate;
        const GpuTexture *input = recipe->input.isEmpty() ? nullptr : front(recipe->input);
        FieldOutputs outputs;
        QString why;
        bool ok = false;
        if (!recipe->input.isEmpty() && (!input || !input->texture)) {
            why = QStringLiteral("its input '%1' has no picture").arg(QString::fromLatin1(recipe->input));
        } else {
            ok = m_fieldRecorder.record(rhi, cb, *recipe, input ? input->texture.get() : nullptr, updates, &outputs,
                                        &why);
        }
        if (ok) {
            ++m_report.fieldsInFrame;
            pipelinesUsed(outputs.pipelines, m_source->label());
        } else {
            ++m_report.fieldFailures;
        }
        for (GpuTexture &gpu : m_textures) {
            if (gpu.field != recipe || gpu.candidate != generation || !gpu.fieldInFrame)
                continue;
            if (ok) {
                const int o = qBound(0, gpu.fieldOutput, int(recipe->outputs.size()) - 1);
                releaseFront(gpu);            // the field it replaces (the previous run's), at once or to the retire list
                gpu.texture = std::move(outputs.textures[o]);
                gpu.fieldPipelines = outputs.pipelines;
                gpu.generation = generation;
                gpu.bytes = recipe->outputBytes(o);
                gpu.chainPending = false;
                g_liveTextures.fetchAndAddRelaxed(1);
                g_textureBytes.fetchAndAddRelaxed(gpu.bytes);
                g_textureUploads.fetchAndAddRelaxed(1);
                ++m_textureObjects;
                ++m_report.uploads;
                m_committed.append(QString::fromLatin1(gpu.name));
            } else {
                // Fail closed: the previous field is not drawn under the new run, the output is named lost with its
                // reason, and this generation is not tried again (a new recipe is).
                releaseFront(gpu);
                m_textureFailures.append(QStringLiteral("%1 could not be made in the frame: %2")
                                             .arg(QString::fromLatin1(gpu.name), why));
                m_fieldFailed.insert(gpu.name, generation);
            }
            gpu.candidate = 0;
            gpu.field.reset();
            gpu.fieldOutput = -1;
            gpu.fieldDeadlineNs = 0;
            gpu.fieldInFrame = false;
            clearSlotIfEmpty(gpu);
        }
    }
}

QByteArray ModeContent::stillSignature(const ColorTarget &target, const float *triangle) const
{
    QByteArray s;
    const auto put = [&s](quint64 value) { s.append(reinterpret_cast<const char *>(&value), qsizetype(sizeof(value))); };
    put(m_source->drawnProgram().generation);
    put(target.generation);
    put(quint64(quintptr(target.texture.get())));
    put(m_textureObjects);
    for (const QByteArray &name : m_source->drawnProgram().sampledTextures()) {
        const GpuTexture *texture = front(name);
        put(texture ? texture->generation : 0);
    }
    for (const BlockValues &block : m_blocks)
        s.append(block.bytes());
    s.append(reinterpret_cast<const char *>(triangle), qsizetype(kVertexBufferFloats * sizeof(float)));
    put(quint64(cardTriangle() ? 1 : 0));    // ABI 32: the harness control changes which geometry draws
    put(m_targets.objectGeneration());       // N3.1: a scene target made again draws again
    put(m_meshes.objects());                 // N3.2: a mesh made or gone draws again
    return s;
}

void ModeContent::bloomTriangle(const BloomSpec &spec, const ModeCard &sceneCard, const float *own, float *out) const
{
    std::memcpy(out, own, size_t(kTriangleFloats) * sizeof(float));
    const SceneTargets::Target *source = m_targets.target(spec.source);
    if (!source || !source->decl.surfaceSized() || source->allocation.isEmpty() || bloomAtTargetOrigin())
        return;
    double item[4];
    sceneItemRect(sceneCard, item);
    if (item[2] <= 0.0 || item[3] <= 0.0)
        return;
    // The source's content lies at its allocation's left columns and bottom rows (D14 point 2); vUv runs up from the
    // allocation's bottom row, as Python's uv over its own allocation, which starts at the item's pixel.
    const double below = double(source->content.height()) - item[1] - item[3];
    const float du = float(item[0] / double(source->allocation.width()));
    const float dv = float(below / double(source->allocation.height()));
    for (int i = 0; i < 3; ++i) {
        out[i * kVertexFloats + 4] += du;
        out[i * kVertexFloats + 5] += dv;
    }
}

bool ModeContent::texturesReady() const
{
    // Every sampled texture has a front: the item's textures as last committed (an older picture while a newer one is
    // in flight: they change together, D9 as built point 3).
    for (const QByteArray &name : m_source->drawnProgram().sampledTextures()) {
        if (!front(name))
            return false;
    }
    return true;
}

void ModeContent::reportTextures()
{
    int resident = 0;
    for (const GpuTexture &texture : m_textures)
        resident += texture.texture ? 1 : 0;
    m_report.resident = resident;
    m_report.lost = m_texturesLost;
    m_source->noteTextures(m_report);
}

// ------------------------------------------------------------------------------------------------- the passes

void ModeContent::pack(QRhi *rhi, const ColorTarget &target)
{
    const ModeSource &source = *m_source;
    m_draw = false;
    m_refused = false;
    m_facts = QJsonObject();
    // A still (N5.7a) has no stream and no record: its frame is its textures, settings and card.
    const bool still = source.drawnStill();
    if (!still && !source.hasFrame()) {
        m_reason = QStringLiteral("no frame");
        return;
    }
    m_reason = source.drawnWaiting();
    if (!m_reason.isEmpty() || (!still && !source.drawnSchema()) || !target.texture)
        return;
    QElapsedTimer packTimer;                  // the render thread's time in this step (mesh_buffers.h packNs)
    packTimer.start();
    if (m_blocksGeneration != source.drawnGeneration()) {
        m_blocks = source.drawnSettings(); // the settings packed when they changed; overwritten per frame (L4)
        m_blocksGeneration = source.drawnGeneration();
    }
    const ModeProgram &program = source.drawnProgram();
    const fa::Schema &schema = still ? stillSchema() : source.drawnSchema()->schema();
    if (m_planProgram != program.generation || m_planSchema != &schema) {
        m_planProgram = 0;
        if (!program.planFrame(schema, &m_plan, &m_reason)) {
            m_refused = true;
            m_blocksGeneration = 0;
            return;
        }
        m_planProgram = program.generation;
        m_planSchema = &schema;
        m_planLayout = still ? QSharedPointer<const RuntimeSchema>() : source.drawnSchemaShared();
        QJsonArray passes;
        for (const ModePass &pass : program.passes) {
            QJsonObject p;
            p.insert(QStringLiteral("name"), QString::fromLatin1(pass.name));
            p.insert(QStringLiteral("blend"), passBlendName(pass.blend));
            p.insert(QStringLiteral("bytes"), pass.block.valid() ? pass.block.size() : 0);
            p.insert(QStringLiteral("samplers"), int(pass.samplers.size()));
            passes.append(p);
        }
        m_passFacts = QJsonObject { { QStringLiteral("passes"), passes } };
    }
    // N3.1: each pass's target size, filled in place, for a program with targets only (N2.9's: the surface's for all).
    const QList<QSize> *passTargets = nullptr;
    // ABI 28: a surface-sized scene target of a program with a composite step takes Python's SceneTarget geometry.
    ModeCard sceneCard;
    QSize sceneSize;
    const bool anchored = sceneAnchor(program, source.drawnCard(), target.texture->pixelSize(), &sceneCard, &sceneSize);
    ModeCard scaledCard;                      // ABI 69: the scaled scene's
    QSize scaledSize;
    const bool scaled = anchored && scaledSceneCard(program, sceneCard, sceneSize, &scaledCard, &scaledSize);
    if (!program.targets.isEmpty()) {
        program.passTargetSizes(target.texture->pixelSize(), &source.drawnTargets(), &m_passTargets,
                                anchored ? sceneSize : QSize(), scaled ? scaledSize : QSize());
        passTargets = &m_passTargets;
    }
    const QMatrix4x4 correction = targetCorrection(rhi); // N3.2: a vertex stage's uMatrix, corrected once (rule 1)
    // ABI 70 (the whole-scene upscale, P2.1): the upscale step's jitter, Halton (2, 3), a phase a drawn frame over
    // max(8, 8 x card area / render area) phases, in render pixels (rows down) to NGX with the step's signs and in NDC
    // (rows up) on its listed members; the prev_ members' previous frame (frameSerial: a repeated frame is its own).
    PackExtras extras;
    const int up = program.upscaleStep;
    if (up >= 0 && scaled) {
        m_upscaleRender = QSize(int(scaledCard.sceneItem[2]), int(scaledCard.sceneItem[3]));
        m_upscaleCard = QSize(int(sceneCard.sceneItem[2]), int(sceneCard.sceneItem[3]));
        const int phases = upscaleJitterPhases(m_upscaleRender, m_upscaleCard);
        const int index = int(m_jitterFrame % quint64(phases)) + 1;
        const ModePass &step = program.passes.at(up);
        UpscaleAsk ask;
        ask.method = step.upscaleMethod;
        ask.quality = step.upscaleQuality;
        ask.model = step.upscaleModel;
        ask.render = m_upscaleRender;
        ask.card = m_upscaleCard;
        // P3: a lifted frame holds still. ABI 89: a method taking over from lifted frames jitters by its share (else 1).
        const double part = m_upscale.decide(rhi, ask) ? double(m_upscale.share()) : 0.0;
        const double jx = part * (haltonPoint(index, 2) - 0.5);
        const double jy = part * (haltonPoint(index, 3) - 0.5);
        m_jitterPixels = QPointF(jx * step.upscaleJitterSign.x(), jy * step.upscaleJitterSign.y());
        m_jitterShift = QPointF(jx, jy);
        extras.jitterNdc = QPointF(2.0 * jx / qMax(1, m_upscaleRender.width()),
                                   -2.0 * jy / qMax(1, m_upscaleRender.height()));
        extras.settings = &source.drawnSettings();
    } else {
        m_upscaleRender = QSize();
        m_upscaleCard = QSize();
    }
    QHash<QByteArray, QByteArray> current;
    const bool newFrame = !m_prevSeen || source.frameSerial() != m_prevSerial;
    if (!program.prevNames.isEmpty()) {
        extras.previous = newFrame ? &m_lastValues : nullptr;
        extras.current = &current;
    }
    const qint64 valuesFrom = packTimer.nsecsElapsed();
    if (!program.packFrame(schema, m_plan, still ? QByteArray() : source.frameRecord(), source.drawnCard(),
                           target.texture->pixelSize(), m_blocks, &m_reason, passTargets, correction.constData(),
                           anchored ? &sceneCard : nullptr, scaled ? &scaledCard : nullptr, &extras)) {
        m_refused = true;                     // a value with no defined conversion: the frame is refused (M4)
        m_blocksGeneration = 0;               // the next frame starts from the packed settings again
        return;
    }
    const qint64 valuesNs = packTimer.nsecsElapsed() - valuesFrom;
    if (!program.prevNames.isEmpty() && newFrame) {
        m_lastValues = current;
        m_prevSerial = source.frameSerial();
        m_prevSeen = true;
    }
    if (up >= 0 && scaled)
        ++m_jitterFrame;
    m_facts = m_passFacts;
    m_reason.clear();
    m_draw = true;
    countPackTime(packTimer.nsecsElapsed(), valuesNs);
}

bool ModeContent::keepsTarget(QRhi *rhi, ColorTarget &target)
{
    retireTextures();                         // the retire path runs whatever is recorded next
    reportTextures();
    // Latched (M2): nothing built or recorded again for the same inputs, whatever failed: a build, whose pipelines went
    // with it, or the storage (26 Dec), beside which the last program's pipelines stand.
    if (m_latch.latched() && !m_latch.admit(latchKey(rhi, target), jobClockNs()))
        return true;
    // No stream (an unbind): the frame in the target stays for the card's fade-out (round 2, L3). A still has none by
    // design (N5.7a): it records whenever its inputs changed.
    if (!m_source->streamBound() && !m_source->drawnStill() && holdsFrame(target))
        return true;
    pack(rhi, target);
    if (m_refused && holdsFrame(target)) {
        m_source->noteRefused(m_reason);      // the last drawn frame stays (M4)
        return true;
    }
    return false;
}

bool ModeContent::holdsFrame(const ColorTarget &target) const
{
    return target.texture && m_drawnTexture == target.texture.get() && m_drawnSize == target.texture->pixelSize();
}

LatchKey ModeContent::latchKey(QRhi *rhi, const ColorTarget &target) const
{
    LatchKey key;
    key.rhi = rhi;
    key.target = target.generation;
    key.program = m_source->drawnProgram().generation;
    key.settings = m_source->drawnBuildGeneration(); // everything a build reads but the card (round 2, L4)
    // N3.1: the scene targets follow the program and the surface's size, both in the key already.
    return key;
}

bool ModeContent::ensure(QRhi *rhi, ColorTarget &target, bool withPasses, QString *error)
{
    const ModeProgram &program = m_source->drawnProgram();
    const quint64 layout = m_targets.layoutGeneration(); // N3.1: the scene targets' render-pass descriptors
    // N3.2 audit 4 H1: the streams, the arena's batch copies and the batched commands are sized from the bound schema; a
    // stream bound again under another layout (its fingerprint) builds them again. With no stream bound (an unbind)
    // nothing is drawn, so what was built stays for the next bind to be compared against.
    const RuntimeSchema *bound = m_source->drawnStill() ? nullptr : m_source->drawnSchema();
    const bool schemaHolds = (!bound && !m_source->drawnStill()) || m_streams.builtFor(bound);
    // N3.8: a texture object made or gone under the same program, pass and QRhi: only the passes' bindings are made
    // again over the new objects (the pipelines stay: layout-compatible), the render thread's cost of an image change.
    // N3.1: a scene target re-created at a new size is such an object too.
    if (m_res && m_res->rhi == rhi && m_res->pass == target.renderPass.get() && m_res->generation == program.generation
        && m_res->sceneLayout == layout && m_res->passesBuilt && withPasses
        && m_res->scissorEnabled == sceneScissorEnabled()
        && (m_res->meshObjects == m_meshes.objects() || geometryLayoutsHold())
        && schemaHolds                              // N3.2 audit 4 H1
        && (m_res->textureObjects != m_textureObjects || m_res->meshObjects != m_meshes.objects())
        && rebindResources(m_res->textureObjects == m_textureObjects))
        return true;
    if (m_res && (m_res->rhi != rhi || m_res->pass != target.renderPass.get() || m_res->generation != program.generation
                  || m_res->sceneLayout != layout || m_res->passesBuilt != withPasses
                  || m_res->scissorEnabled != sceneScissorEnabled()
                  || !schemaHolds                                              // N3.2 audit 4 H1: a new layout
                  || (withPasses && m_res->meshObjects != m_meshes.objects()) // layout changed or retarget failed
                  || (withPasses && m_res->textureObjects != m_textureObjects)))
        releasePipelines(); // a new program, or bindings that could not be made again: the pipelines and bindings again
    if (m_res)
        return true;
    const LatchKey key = latchKey(rhi, target);
    if (!m_latch.mayBuild(key)) {
        *error = m_latch.error();
        return false;
    }
    if (build(rhi, target, withPasses, error)) {
        ++m_report.builds;                    // ABI 48 (N5.5): published with the next texture report
        noteWarm();                           // ABI 53: the build's queued creates (run from the next records)
        return true;
    }
    releasePipelines();                       // the frame in the target stays (M4): the route fades the card over it
    const qint64 failures = m_latch.failed(key, *error);
    m_source->noteFailure(*error, failures);
    return false;
}

QRhiTexture *ModeContent::samplerTexture(const QByteArray &name) const
{
    if (targetTextureName(name)) {
        // N3.4: a bloom step's glow ("<step>.glow"; a step is never named as a target), else N3.1: a target's own (its
        // resolve when multisampled).
        const qsizetype dot = name.indexOf('.');
        if (name.mid(dot + 1) == kGlowAttachment) {
            if (QRhiTexture *glow = m_post.glow(name.left(dot)))
                return glow;
        }
        if (name.mid(dot + 1) == kEnvironmentAttachment) { // N5.2c: an environment step's mipped copy
            if (QRhiTexture *environment = m_post.environment(name.left(dot)))
                return environment;
        }
        return m_targets.sampledTexture(name);
    }
    if (const ModeStorage::Image *image = m_storage.image(name))
        return image->texture.get();           // N3.3: a storage image (the core's own)
    const GpuTexture *texture = front(name);
    return texture ? texture->texture.get() : nullptr;
}

QString ModeContent::itemTextureFilterRefusal(QRhi *rhi, const ModePass &pass, const PassSampler &sampler) const
{
    if (sampler.filter != SamplerFilter::Linear || targetTextureName(sampler.texture) || m_storage.image(sampler.texture))
        return QString();
    const GpuTexture *texture = front(sampler.texture);
    if (!texture || !texture->texture)
        return QString();                     // nothing to bind yet: passBindings refuses it as missing
    const QRhiTexture::Format format = texture->texture->format();
    if (format != QRhiTexture::RGBA32F && format != QRhiTexture::R32F)
        return QString();
    QString why;
    if (storageImageLinearFilter(rhi, format, &why))
        return QString();
    return QStringLiteral("pass '%1': the sampler '%2' filters the item texture '%3' linearly, and %4")
        .arg(QString::fromLatin1(pass.name), QString::fromLatin1(sampler.name), QString::fromLatin1(sampler.texture),
             why);
}

bool ModeContent::passBindings(const Resources &r, int index, QList<QRhiShaderResourceBinding> *out) const
{
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    const Resources::Pass &p = r.passes[index];
    out->clear();
    if (pass.capture) {
        // N3.1: the capture's block (uHasDepth), the conventions, the target's colour and, while a pass reads the
        // capture's depth, its depth (their resolves when multisampled); a target without depth binds its colour in the
        // depth's place, never read (uHasDepth 0).
        const SceneTargets::Target *t = m_targets.target(pass.target);
        QRhiBuffer *arena = m_streams.arena();
        if (!t || !t->ready() || !p.samplers[0] || !arena)
            return false;
        QRhiTexture *colour = t->readable(0);
        QRhiTexture *depth = t->decl.depth && t->decl.captureDepthRead ? t->readableDepth() : colour;
        if (!colour || !depth)
            return false;
        // N3.2: the blocks at their dynamic offsets in the arena (D15 point 3).
        out->append(QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(0, QRhiShaderResourceBinding::FragmentStage,
                                                                              arena, kCaptureBlockBytes));
        out->append(QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(
            kConventionsBinding, QRhiShaderResourceBinding::FragmentStage, arena, sizeof(ConventionsBlock)));
        out->append(QRhiShaderResourceBinding::sampledTexture(1, QRhiShaderResourceBinding::FragmentStage, colour,
                                                              p.samplers[0].get()));
        if (t->decl.captureDepthRead) {
            out->append(QRhiShaderResourceBinding::sampledTexture(2, QRhiShaderResourceBinding::FragmentStage, depth,
                                                                  p.samplers[0].get()));
        }
        return true;
    }
    if (pass.compute)
        return computeBindings(r, index, out); // N3.3
    if (pass.stage == StageKind::TransparencyResolve) {
        // N3.4 (D17 point 2): the conventions (fragTexel) and the transparency target's accumulation and coverage, read
        // by texel (per sample when multisampled: the multisampled textures themselves).
        const SceneTargets::Target *t = m_targets.target(pass.stageSource);
        QRhiBuffer *arena = m_streams.arena();
        if (!t || !t->ready() || t->dormant || !t->colour[0] || !t->colour[1] || !p.samplers[0] || !arena)
            return false;
        out->append(QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(
            kConventionsBinding, QRhiShaderResourceBinding::FragmentStage, arena, sizeof(ConventionsBlock)));
        out->append(QRhiShaderResourceBinding::sampledTexture(1, QRhiShaderResourceBinding::FragmentStage,
                                                              t->colour[0].get(), p.samplers[0].get()));
        out->append(QRhiShaderResourceBinding::sampledTexture(2, QRhiShaderResourceBinding::FragmentStage,
                                                              t->colour[1].get(), p.samplers[0].get()));
        return true;
    }
    QRhiBuffer *arena = m_streams.arena();
    if (!arena)
        return false;
    const auto stages = [](int flags) {
        return flags ? QRhiShaderResourceBinding::StageFlags::fromInt(flags)
                     : QRhiShaderResourceBinding::StageFlags(QRhiShaderResourceBinding::FragmentStage);
    };
    // N3.2 (D15 point 3): the pass's block and the conventions at their dynamic offsets in the arena.
    if (pass.block.valid()) {
        out->append(QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(
            pass.block.binding(), stages(pass.blockStages), arena, quint32(pass.block.size())));
    }
    if (pass.conventions) { // bound only to a pass that declares it (audit N29 M3)
        out->append(QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(
            kConventionsBinding, stages(pass.conventionsStages), arena, sizeof(ConventionsBlock)));
    }
    // N3.2: storage, read only, from its storage stream.
    for (const PassStorage &st : pass.storage) {
        const ModeStreams::Stream *stream = m_streams.find(st.stream);
        const ModeStorage::Buffer *storage = stream ? nullptr : m_storage.buffer(st.stream); // N3.3: compute's output
        QRhiBuffer *buffer = stream ? stream->buffer.get() : storage ? storage->buffer.get() : nullptr;
        if (!buffer)
            return false;
        out->append(QRhiShaderResourceBinding::bufferLoad(st.binding, stages(st.stages), buffer));
    }
    // The samplers (N4.a): each with its declared state, over the texture it names (an item texture's front, or N3.1 a
    // scene target's).
    for (int s = 0; s < int(pass.samplers.size()); ++s) {
        const PassSampler &declared = pass.samplers.at(s);
        QRhiTexture *texture = samplerTexture(declared.texture);
        if (!texture || s >= p.samplerCount || !p.samplers[s])
            return false;
        if (!itemTextureFilterRefusal(r.rhi, pass, declared).isEmpty())
            return false;                     // ABI 48: a replacement of 32-bit floats; build() refuses with the reason
        out->append(QRhiShaderResourceBinding::sampledTexture(declared.binding, stages(declared.stages), texture,
                                                              p.samplers[s].get()));
    }
    return true;
}

bool ModeContent::nearestBindings(const Resources &r, int target, int slot, QList<QRhiShaderResourceBinding> *out) const
{
    out->clear();
    const SceneTargets::Target *t = m_targets.target(target);
    const Resources::NearestResolve &n = r.nearest[target][slot];
    QRhiTexture *source = t ? t->nearestSource(slot) : nullptr;
    QRhiBuffer *arena = m_streams.arena();
    if (!source || !n.sampler || !arena)
        return false;
    // N3.2: its block and the conventions in the arena.
    out->append(QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(0, QRhiShaderResourceBinding::FragmentStage,
                                                                          arena, kNearestBlockBytes));
    out->append(QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(
        kConventionsBinding, QRhiShaderResourceBinding::FragmentStage, arena, sizeof(ConventionsBlock)));
    out->append(QRhiShaderResourceBinding::sampledTexture(1, QRhiShaderResourceBinding::FragmentStage, source,
                                                          n.sampler.get()));
    return true;
}

bool ModeContent::rebindResources(bool meshesOnly)
{
    bool reboundMesh = false;
    // D14 point 10: the nearest resolves' bindings over the targets' new objects (a resize of the same layout).
    for (int t = 0; !meshesOnly && t < m_res->targetClearCount; ++t) {
        for (int s = 0; s < kNearestSlots; ++s) {
            Resources::NearestResolve &n = m_res->nearest[t][s];
            if (!n.bindings)
                continue;
            QList<QRhiShaderResourceBinding> bindings;
            if (!nearestBindings(*m_res, t, s, &bindings))
                return false;
            n.bindings->setBindings(bindings.cbegin(), bindings.cend());
            if (!n.bindings->create())
                return false;
        }
    }
    const ModeProgram &program = m_source->drawnProgram();
    for (int i = 0; i < m_res->passCount; ++i) {
        const ModePass &pass = program.passes.at(i);
        if (meshesOnly) {
            bool readsMesh = false;
            for (const ComputeBinding &b : pass.computeBindings)
                readsMesh = readsMesh || b.kind == ComputeResource::Mesh;
            if (!pass.compute || !readsMesh)
                continue; // graphics binds the latest vertex/instance buffer per draw, never in an SRB
        }
        if (pass.stepOfItsOwn())
            continue;                         // N3.4: the stages' own bindings (m_post.rebind below)
        const bool resolve = pass.stage == StageKind::TransparencyResolve;
        if (pass.samplers.isEmpty() && !pass.capture && pass.storage.isEmpty() && !pass.compute && !resolve)
            continue;
        Resources::Pass &p = m_res->passes[i];
        if (resolve && !p.bindings)
            continue;                         // N3.4: a dormant target's resolve has none (the sorted fallback)
        if (p.mesh) {                         // ABI 95: it takes its textures and buffers at each draw
            QList<QRhiShaderResourceBinding> read;
            if (!passBindings(*m_res, i, &read))
                return false;
            continue;
        }
        if (!p.bindings || (!pass.capture && !resolve && p.samplerCount != int(pass.samplers.size())))
            return false;
        // build()'s order exactly (passBindings): the same layout over new objects.
        QList<QRhiShaderResourceBinding> bindings;
        if (!passBindings(*m_res, i, &bindings))
            return false;
        p.bindings->setBindings(bindings.cbegin(), bindings.cend());
        if (!p.bindings->create())
            return false;                     // ensure() builds everything again
        reboundMesh = reboundMesh || meshesOnly;
    }
    if (!meshesOnly) {
        if (!m_post.rebind(m_targets))        // N3.4: the bloom chains' and the defocus steps' bindings
            return false;
        m_postObjectsSeen = m_post.objectGeneration();
        m_res->textureObjects = m_textureObjects;
        ++m_report.rebinds;
        reportTextures();                     // the completed texture edge
    } else if (reboundMesh) {
        ++m_report.rebinds;
        reportTextures();                     // publish the completed compute-mesh binding edge too
    }
    m_res->meshObjects = m_meshes.objects();   // observed only after all required SRBs retargeted
    return true;
}

namespace {

// N3.1: a scene target's clearing draw for its number of colour attachments (shaders/scene_clear<n>.frag).
QShader sceneClearShader(int attachments)
{
    switch (attachments) {
    case 1:
        return shaderFrom(scene_clear1_frag_qsb, scene_clear1_frag_qsb_size);
    case 2:
        return shaderFrom(scene_clear2_frag_qsb, scene_clear2_frag_qsb_size);
    case 3:
        return shaderFrom(scene_clear3_frag_qsb, scene_clear3_frag_qsb_size);
    case 4:
        return shaderFrom(scene_clear4_frag_qsb, scene_clear4_frag_qsb_size);
    default:
        return QShader();
    }
}

// (N3.1's block sizes moved up, before the content: N3.2's arena bindings name them.)

QRhiVertexInputAttribute::Format floatFormat(int components)
{
    switch (components) {
    case 1: return QRhiVertexInputAttribute::Float;
    case 2: return QRhiVertexInputAttribute::Float2;
    case 3: return QRhiVertexInputAttribute::Float3;
    default: return QRhiVertexInputAttribute::Float4;
    }
}

// N3.2: a u32 of the record at `offset` (0 past its end).
quint32 recordU32At(const QByteArray &record, quint32 offset)
{
    quint32 value = 0;
    if (quint64(offset) + 4 <= quint64(record.size()))
        std::memcpy(&value, record.constData() + offset, 4);
    return value;
}

// N3.2 audit 4: why a pass's draw is refused (H2: an instance stream drawn other than its used records; M1: a count past
// the buffer it reads).
enum DrawRefusal {
    RefusedNone = 0,
    RefusedInstancesNotUsed,     // an instance stream's pass asked another count than the stream's used records
    RefusedInstancesPastSource,  // instances past the instance source's records
    RefusedVerticesPastMesh,     // first vertex plus vertices past the mesh's vertices
    RefusedBatchesPastTable,     // batches past the batch table's pairs
    RefusedCommandsPastStream,   // indirect commands past the indirect stream's
    RefusedCommandVertices,      // a record command's first vertex plus vertices past the mesh's
    RefusedCommandInstances,     // a record command's instances past the instance source's records
    RefusedCommandsPastStorage,  // N3.3: indirect commands past the storage buffer a compute entry writes them into
    RefusedGroupsPastDevice,     // N3.3: a compute entry's groups past the device's limit a dimension (not dispatched)
    RefusedMeshGroups,           // ABI 86: a mesh form's workgroups past the device's limit
    RefusedWeldedMesh,           // ABI 82: a welded mesh drawn by commands or batches, or by its vertices' numbers
};

const char *drawRefusalText(int what)
{
    switch (what) {
    case RefusedInstancesNotUsed:
        return "draws %1 instance(s) from its instance stream, which holds %2 used record(s) this record: an instance "
               "stream is drawn exactly its used records";
    case RefusedInstancesPastSource:
        return "draws %1 instance(s) from an instance source of %2 record(s)";
    case RefusedVerticesPastMesh:
        return "draws to vertex %1 of a mesh of %2 vertices";
    case RefusedBatchesPastTable:
        return "draws %1 batch(es) from a batch table of %2 pair(s)";
    case RefusedCommandsPastStream:
        return "draws %1 indirect command(s) from a stream of %2";
    case RefusedCommandVertices:
        return "has an indirect command drawing to vertex %1 of a mesh of %2 vertices";
    case RefusedCommandInstances:
        return "has an indirect command drawing %1 instance(s) from an instance source of %2 record(s)";
    case RefusedCommandsPastStorage:
        return "draws %1 indirect command(s) from a storage buffer of %2";
    case RefusedGroupsPastDevice:
        return "dispatches %1 group(s) a dimension past the device's %2";
    case RefusedMeshGroups:
        return "starts %1 mesh workgroup(s), past the device's %2";
    case RefusedWeldedMesh:
        return "draws a welded mesh (%1 vertices, %2 of them its own) by indirect commands, batches or gl_VertexIndex: "
               "those need the mesh sent without \"weld\"";
    default:
        return "is refused (%1 of %2)";
    }
}

} // namespace

// ------------------------------------------------------------------------------------------------- N3.2 (D15)

int ModeContent::batchCapacity(const ModePass &pass) const
{
    const RuntimeSchema *schema = m_source->drawnSchema();
    const fa::Field *field = schema ? schema->field(pass.batches) : nullptr;
    return field ? qMin(int(field->count / 2), kMaxBatches) : 0;
}

bool ModeContent::meshesReady() const
{
    return missingMeshMask().none();
}

PassMask ModeContent::missingMeshMask() const
{
    // Every record: the passes' mesh and instance source read in place (audit 4 L3: drawnMeshes() builds a list); bit
    // `pass` when its mesh or its instance source is missing (ABI 42: one bit a pass; ABI 65: a bit set of
    // kMaxModePasses; the waiting reason names the meshes themselves, so the edge needs only which passes wait).
    PassMask mask;
    const ModeProgram &program = m_source->drawnProgram();
    const auto isStream = [&program](const QByteArray &name) {
        for (const StreamDeclaration &s : program.streams) {
            if (s.name == name)
                return true;
        }
        return program.storageBuffer(name) != nullptr; // N3.3: a storage buffer is the core's own, never sent
    };
    for (int i = 0; i < int(program.passes.size()) && i < kMaxModePasses; ++i) {
        const ModePass &pass = program.passes.at(i);
        const QByteArray *names[2] = { &pass.mesh, &pass.instanceFrom };
        for (int slot = 0; slot < 2; ++slot) {
            const QByteArray &name = *names[slot];
            if (!name.isEmpty() && name != kBuiltinQuadMesh && !isStream(name) && !m_meshes.find(name))
                mask.set(i);
        }
        // N3.3: a mesh a compute entry reads (a compute entry draws no mesh of its own: its bit is the pass's first).
        for (const ComputeBinding &b : pass.computeBindings) {
            if (b.kind == ComputeResource::Mesh && !m_meshes.find(b.resource))
                mask.set(i);
        }
    }
    return mask;
}

void ModeContent::noteMeshBuffers()
{
    const quint64 seen = m_meshes.objects() * 1000003u + m_streams.generation();
    if (seen == m_meshBuffersNoted)
        return;
    m_meshBuffersNoted = seen;
    QJsonObject o = m_streams.stateJson();
    o.insert(QStringLiteral("meshes"), m_meshes.stateJson());
    o.insert(QStringLiteral("meshes_lost"), QJsonArray::fromStringList(m_meshesLost));
    // Audit 4 (H2, M1): each pass's draw refusal of this build, noted at its edge only.
    QJsonArray refused;
    for (int i = 0; m_res && i < m_res->passCount; ++i) {
        if (!m_res->passes[i].refusalReason.isEmpty())
            refused.append(m_res->passes[i].refusalReason);
    }
    o.insert(QStringLiteral("draws_refused"), refused);
    m_source->noteMeshBuffers(o);
}

quint32 ModeContent::resolveCount(const DrawCount &count, quint32 meshCount) const
{
    switch (count.kind) {
    case DrawCount::Kind::Number:
        return count.number;
    case DrawCount::Kind::Mesh:
        return meshCount;
    case DrawCount::Kind::Named:
        break;
    }
    // A record u32 scalar (its range rule held at the accept), else a setting (its number when admitted).
    const RuntimeSchema *schema = m_source->drawnStill() ? nullptr : m_source->drawnSchema();
    const fa::Field *field = schema ? schema->field(count.name) : nullptr;
    if (field && field->kind == fa::FieldKind::U32 && field->count == 1)
        return recordU32At(m_source->frameRecord(), field->offset);
    const double value = m_source->drawnProgram().drawSettings.value(count.name, 0.0);
    return value > 0.0 && value < 4294967295.0 ? quint32(value) : 0u;
}

void ModeContent::refuseDraw(int index, int what, quint64 asked, quint64 held)
{
    countDrawRefused();
    ++m_drawsMissed;                          // ABI 60: a persistent run holds nothing
    Resources::Pass &p = m_res->passes[index];
    if (p.refusal != what) {
        // The edge (once per kind a build): the reason made and noted in the state, never again per record.
        p.refusal = what;
        p.refusalReason = QStringLiteral("pass '%1' %2 (N3.2 audit 4): its draw is refused")
                              .arg(QString::fromLatin1(m_source->drawnProgram().passes.at(index).name),
                                   QString::fromLatin1(drawRefusalText(what)).arg(asked).arg(held));
        m_meshBuffersNoted = ~quint64(0);     // the state is noted again after this record (noteMeshBuffers)
    }
    m_reason = p.refusalReason;               // the record's reason (a shared copy: nothing allocated)
}

void ModeContent::fillArena()
{
    if (!m_res)
        return;
    Resources &r = *m_res;
    const ModeProgram &program = m_source->drawnProgram();
    const QByteArray record = m_source->drawnStill() ? QByteArray() : m_source->frameRecord();
    const RuntimeSchema *schema = m_source->drawnStill() ? nullptr : m_source->drawnSchema();
    char *arena = m_arena.data();
    char *commands = m_batchShadow.isEmpty() ? nullptr : m_batchShadow.data();
    for (int i = 0; i < r.passCount; ++i) {
        const ModePass &pass = program.passes.at(i);
        const Resources::Pass &p = r.passes[i];
        if (pass.capture || !pass.block.valid() || p.copies <= 0 || i >= m_blocks.size())
            continue;
        const QByteArray &bytes = m_blocks.at(i).bytes();
        if (bytes.isEmpty())
            continue;
        if (!pass.batched()) {
            if (quint64(p.blockOffset) + quint64(bytes.size()) <= quint64(m_arena.size()))
                std::memcpy(arena + p.blockOffset, bytes.constData(), size_t(bytes.size()));
            continue;
        }
        // D15 point 6: one copy of the block a batch, its u_srpss_batch set; and its indirect command (form 3).
        const BlockMember *batch = pass.block.member(kBatchMember);
        const fa::Field *table = schema ? schema->field(pass.batches) : nullptr;
        const quint32 batches = qMin(resolveCount(pass.batchCount, 0), quint32(p.copies));
        const ModeMeshes::Gpu *mesh = pass.mesh.isEmpty() ? nullptr : m_meshes.find(pass.mesh);
        const quint32 vertices = resolveCount(pass.vertices, mesh ? mesh->vertexCount : 0u);
        for (quint32 b = 0; b < quint32(p.copies); ++b) {
            const quint32 at = p.blockOffset + b * p.blockStride;
            if (quint64(at) + quint64(bytes.size()) > quint64(m_arena.size()))
                break;
            std::memcpy(arena + at, bytes.constData(), size_t(bytes.size()));
            if (batch) {
                const qint32 index = qint32(b);
                std::memcpy(arena + at + batch->offset, &index, sizeof(index));
            }
            if (commands && p.drawParameters && table) {
                const quint32 count = b < batches ? recordU32At(record, table->offset + 8 * b + 4) : 0u;
                const quint32 command[4] = { vertices, count, pass.firstVertex, 0u }; // firstInstance 0 (D15 point 6)
                std::memcpy(commands + (quint64(i) * kMaxBatches + b) * kIndirectCommandBytes, command, sizeof(command));
            }
        }
    }
}

bool ModeContent::geometryInputLayout(int index, QRhiVertexInputLayout *input, bool *meshBound,
                                      bool *instanceBound, QString *reason) const
{
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    const QString label = QString::fromLatin1(pass.name);
    // The vertex input layout: binding 0 the mesh (per vertex), then the instance source (per instance, step rate 1).
    const ModeMeshes::Gpu *mesh = pass.mesh.isEmpty() ? nullptr : m_meshes.find(pass.mesh);
    const ModeStreams::Stream *instanceStream = pass.instanceFrom.isEmpty() ? nullptr : m_streams.find(pass.instanceFrom);
    // N3.3: or a storage buffer a compute entry writes (its declared layout).
    const ModeStorage::Buffer *instanceStorage = (pass.instanceFrom.isEmpty() || instanceStream)
        ? nullptr : m_storage.buffer(pass.instanceFrom);
    const ModeMeshes::Gpu *instanceMesh = (pass.instanceFrom.isEmpty() || instanceStream || instanceStorage)
        ? nullptr : m_meshes.find(pass.instanceFrom);
    const RecordLayout *instanceLayout = instanceStream ? &instanceStream->decl.layout
        : instanceStorage ? &instanceStorage->decl.layout
        : (instanceMesh && instanceMesh->instanceLayout.valid() ? &instanceMesh->instanceLayout : nullptr);
    if ((!pass.mesh.isEmpty() && !mesh) || (!pass.instanceFrom.isEmpty() && !instanceLayout)) {
        *reason = QStringLiteral("pass '%1': its mesh '%2' or its instance source '%3' (a mesh with an instance stream, or "
                                 "an instance stream) is not held").arg(label, QString::fromLatin1(pass.mesh),
                                                                       QString::fromLatin1(pass.instanceFrom));
        return false;
    }
    QList<QRhiVertexInputBinding> bindings;
    QList<QRhiVertexInputAttribute> attributes;
    int meshBinding = -1;
    int instanceBinding = -1;
    if (mesh) {
        meshBinding = int(bindings.size());
        bindings.append(QRhiVertexInputBinding(mesh->vertexLayout.stride));
    }
    if (instanceLayout) {
        instanceBinding = int(bindings.size());
        bindings.append(QRhiVertexInputBinding(instanceLayout->stride, QRhiVertexInputBinding::PerInstance));
    }
    for (const PassInput &in : pass.inputs) {
        const MeshAttribute *a = mesh ? mesh->vertexLayout.attribute(in.name) : nullptr;
        int binding = meshBinding;
        if (!a && instanceLayout) {
            a = instanceLayout->attribute(in.name);
            binding = instanceBinding;
        }
        if (!a || a->components != in.components) {
            *reason = QStringLiteral("pass '%1' reads the vertex input '%2' (%3 float(s)): no attribute of that name and "
                                     "size in its mesh or instance source").arg(label, QString::fromLatin1(in.name))
                          .arg(in.components);
            return false;
        }
        attributes.append(QRhiVertexInputAttribute(binding, in.location, floatFormat(in.components), a->offset));
    }
    input->setBindings(bindings.cbegin(), bindings.cend());
    input->setAttributes(attributes.cbegin(), attributes.cend());
    *meshBound = mesh != nullptr;
    *instanceBound = instanceLayout != nullptr;
    return true;
}

bool ModeContent::geometryLayoutsHold() const
{
    // Only called after a mesh object edge. Compare exactly what QRhi's pipeline consumes, using the build's owner.
    const ModeProgram &program = m_source->drawnProgram();
    for (int i = 0; i < m_res->passCount; ++i) {
        const Resources::Pass &p = m_res->passes[i];
        if (!program.passes.at(i).ownVertex() || !p.pipeline)
            continue;
        QRhiVertexInputLayout input;
        bool mesh = false, instance = false;
        QString reason;
        if (!geometryInputLayout(i, &input, &mesh, &instance, &reason)
            || input != p.pipeline->vertexInputLayout())
            return false;
    }
    return true;
}

// ABI 66 (Small_Changes box 2.2): whether a pass's coarse shading rate is admitted on this QRhi at the pass's sample
// count (Vulkan's per-draw VRS; OpenGL reports no VariableRateShading and the pass draws at 1x1). Logged once per build
// for a pass that asks, with the device's rates at that count (the VRS proof packet's facts).
static bool shadingRateAdmitted(QRhi *rhi, const ModePass &pass, int samples)
{
    if (pass.shadingRate.isEmpty())
        return false;
    const bool feature = rhi->isFeatureSupported(QRhi::VariableRateShading);
    const QList<QSize> rates = feature ? rhi->supportedShadingRates(samples) : QList<QSize>();
    const bool admitted = rates.contains(pass.shadingRate);
    QStringList names;
    for (const QSize &rate : rates)
        names.append(QStringLiteral("%1x%2").arg(rate.width()).arg(rate.height()));
    qInfo("srpss core: pass '%s' shading rate %dx%d %s (%s, VariableRateShading %s, rates at %d samples: %s)",
          pass.name.constData(), pass.shadingRate.width(), pass.shadingRate.height(),
          admitted ? "admitted" : "not admitted, drawn at 1x1", rhi->backendName(), feature ? "yes" : "no", samples,
          qPrintable(names.isEmpty() ? QStringLiteral("none") : names.join(QLatin1Char(' '))));
    return admitted;
}

bool ModeContent::buildGeometryPass(QRhi *rhi, Resources &r, int index, QRhiRenderPassDescriptor *renderPass,
                                    int samples, QString *reason, int *objects, bool sorted)
{
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    Resources::Pass &p = r.passes[index];
    const QString label = QString::fromLatin1(pass.name);
    QRhiVertexInputLayout input;
    if (!geometryInputLayout(index, &input, &p.meshBinding, &p.instanceBinding, reason))
        return false;
    // D15 point 6: a batched pass's form, decided at the build from the device (and the harness control).
    p.drawParameters = pass.batched() && pass.vertexDrawParameters.isValid() && drawParametersAvailable(rhi);
    p.shadingRate = !sorted && shadingRateAdmitted(rhi, pass, samples); // ABI 66
    const QShader &vertex = p.drawParameters ? pass.vertexDrawParameters : pass.vertex;
    const QShader &fragment = sorted ? pass.sorted : pass.fragment;          // N3.4 (D17 choice D)
    QList<QRhiGraphicsPipeline::TargetBlend> blends;
    for (const PassOutput &output : sorted ? pass.sortedOutputs : pass.outputs)
        blends.append(outputBlend(output));
    const bool selected = pass.frontSelector.kind == DrawCount::Kind::Named;
    for (int variant = 0; variant < (selected ? 2 : 1); ++variant) {
        RhiOwned<QRhiGraphicsPipeline> pipeline { doorGraphicsPipeline(rhi) };
        QRhiGraphicsPipeline::Flags flags;
        if (r.scissorEnabled)
            flags |= QRhiGraphicsPipeline::UsesScissor;
        if (p.shadingRate)
            flags |= QRhiGraphicsPipeline::UsesShadingRate; // ABI 66
        pipeline->setFlags(flags);
        pipeline->setName(QByteArrayLiteral("srpss core mode pass ") + pass.name
                          + (variant ? QByteArrayLiteral(" (cw)") : QByteArray()));
        pipeline->setTopology(pass.topology == PassTopology::TriangleStrip ? QRhiGraphicsPipeline::TriangleStrip
                                                                           : QRhiGraphicsPipeline::Triangles);
        pipeline->setCullMode(pass.cull == PassCull::Back    ? QRhiGraphicsPipeline::Back
                              : pass.cull == PassCull::Front ? QRhiGraphicsPipeline::Front
                                                             : QRhiGraphicsPipeline::None);
        const bool clockwise = selected ? variant == 1 : pass.frontClockwise;
        pipeline->setFrontFace(clockwise ? QRhiGraphicsPipeline::CW : QRhiGraphicsPipeline::CCW);
        pipeline->setTargetBlends(blends.cbegin(), blends.cend());
        if (pass.target >= 0 && pass.depthTest != DepthTest::None) {
            pipeline->setDepthTest(true);
            pipeline->setDepthOp(rhiCompare(pass.depthTest));
            pipeline->setDepthWrite(pass.depthWrite);
            pipeline->setDepthBias(pass.depthBias);                 // ABI 83
            pipeline->setSlopeScaledDepthBias(pass.depthSlopeBias);
        }
        pipeline->setSampleCount(samples);
        pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vertex }, { QRhiShaderStage::Fragment, fragment } });
        pipeline->setVertexInputLayout(input);
        pipeline->setShaderResourceBindings(p.bindings.get());
        pipeline->setRenderPassDescriptor(renderPass);
        // ABI 53 (step 6): configured here, created by a warm-up unit (warmStep), never all at the first record.
        QRhiGraphicsPipeline *const queued = pipeline.get();
        WarmUnit unit;
        unit.graphics = queued;
        unit.what = QStringLiteral("pass '%1': its pipeline could not be created").arg(label);
        m_warmUnits.push_back(unit);
        ++*objects;
        (variant ? p.pipelineCw : p.pipeline) = std::move(pipeline);
    }
    return true;
}

// ABI 86 (N6.7): the pass's mesh form, on a device with mesh shaders (build() asked). ABI 95: with "depth_first" its
// depth alone before it, from the same mesh and task stage, so both runs place every triangle on the same bits.
bool ModeContent::buildMeshForm(QRhi *rhi, Resources &r, int index, QRhiRenderPassDescriptor *renderPass, int samples,
                                QString *reason)
{
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    Resources::Pass &p = r.passes[index];
    const QByteArray fragment = pass.fragment.shader(QShaderKey(QShader::SpirvShader, QShaderVersion(100))).shader();
    MeshPipelineState state;
    state.renderPass = renderPass;
    PipelineRecipe &recipe = state.recipe;
    const auto stage = [&recipe](int type, const QByteArray &spirv) {
        RecipeStage s;
        s.type = type;
        s.spirv = spirv;
        recipe.stages.append(s);
    };
    if (pass.taskInfo.valid)
        stage(kTaskStage, pass.taskStage);
    stage(kMeshStage, pass.meshStage);
    stage(int(QRhiShaderStage::Fragment), fragment);
    recipe.mesh = pass.meshInfo;
    recipe.task = pass.taskInfo;
    recipe.sampleCount = samples;
    for (const PassOutput &output : pass.outputs)
        recipe.blends.append(outputBlend(output));
    recipe.cullMode = pass.cull == PassCull::Back    ? QRhiGraphicsPipeline::Back
                      : pass.cull == PassCull::Front ? QRhiGraphicsPipeline::Front
                                                     : QRhiGraphicsPipeline::None;
    recipe.frontFace = pass.frontClockwise ? QRhiGraphicsPipeline::CW : QRhiGraphicsPipeline::CCW;
    recipe.depthTest = pass.depthTest != DepthTest::None;
    recipe.depthWrite = pass.depthWrite;
    recipe.depthOp = rhiCompare(pass.depthTest);
    recipe.depthBias = pass.depthBias;
    recipe.slopeScaledDepthBias = pass.depthSlopeBias;
    const auto bind = [&state](int binding, MeshBinding::Kind kind, int packStages, quint32 range = 0) {
        MeshBinding b;
        b.binding = binding;
        b.kind = kind;
        b.fragment = !packStages || (packStages & int(QRhiShaderResourceBinding::FragmentStage));
        b.range = range;
        state.bindings.append(b);
    };
    if (pass.block.valid())
        bind(pass.block.binding(), MeshBinding::Kind::UniformDynamic, pass.blockStages, quint32(pass.block.size()));
    if (pass.conventions)
        bind(kConventionsBinding, MeshBinding::Kind::UniformDynamic, pass.conventionsStages,
             quint32(sizeof(ConventionsBlock)));
    for (const PassStorage &st : pass.storage)
        bind(st.binding, MeshBinding::Kind::Storage, st.stages);
    for (int s = 0; s < int(pass.samplers.size()); ++s) {
        const QRhiSampler *sampler = p.samplers[s].get();
        bind(pass.samplers.at(s).binding, MeshBinding::Kind::Texture, pass.samplers.at(s).stages);
        MeshBinding &b = state.bindings.last();
        b.filter = sampler->minFilter();
        b.mipFilter = sampler->mipmapMode();
        b.wrap = sampler->addressU();
        b.compare = sampler->textureCompareOp();
    }
    const QString label = QString::fromLatin1(pass.name);
    const auto make = [this, rhi, reason, &label](const MeshPipelineState &made, const QString &what,
                                                  std::unique_ptr<MeshShaderPass> *form) {
        auto mesh = std::make_unique<MeshShaderPass>();
        QString why;
        if (!mesh->prepare(rhi, made, &why)) {
            *reason = QStringLiteral("pass '%1': %2 cannot be made: %3").arg(label, what, why);
            return false;
        }
        WarmUnit unit;
        unit.mesh = mesh.get();
        unit.what = QStringLiteral("pass '%1': the pipeline of %2 could not be created").arg(label, what);
        m_warmUnits.push_back(unit);
        *form = std::move(mesh);
        return true;
    };
    if (pass.depthFirst) {
        MeshPipelineState depth = state;
        depth.recipe.stages.removeLast();     // the fragment stage
        for (QRhiGraphicsPipeline::TargetBlend &blend : depth.recipe.blends) {
            blend = QRhiGraphicsPipeline::TargetBlend();
            blend.colorWrite = QRhiGraphicsPipeline::ColorMask();
        }
        if (!make(depth, QStringLiteral("its depth alone"), &p.meshDepth))
            return false;
        recipe.depthOp = QRhiGraphicsPipeline::Equal;
        recipe.depthWrite = false;
    }
    return make(state, QStringLiteral("its mesh form"), &p.mesh);
}

void ModeContent::takeMeshReads(int index)
{
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    Resources::Pass &p = m_res->passes[index];
    const auto take = [&](const MeshShaderPass *form, QList<MeshValue> *values) {
        if (!form)
            return;
        values->clear();
        for (const MeshBinding &b : form->bindings()) {
            MeshValue value;
            if (b.kind == MeshBinding::Kind::UniformDynamic) {
                value.buffer = m_streams.arena();
                value.offset = b.binding == kConventionsBinding ? m_res->conventionsOffset : p.blockOffset;
            } else if (b.kind == MeshBinding::Kind::Storage) {
                for (const PassStorage &st : pass.storage) {
                    if (st.binding != b.binding)
                        continue;
                    const ModeStreams::Stream *stream = m_streams.find(st.stream);
                    const ModeStorage::Buffer *storage = stream ? nullptr : m_storage.buffer(st.stream);
                    value.buffer = stream ? stream->buffer.get() : storage ? storage->buffer.get() : nullptr;
                }
            } else {
                for (const PassSampler &s : pass.samplers) {
                    if (s.binding == b.binding)
                        value.texture = samplerTexture(s.texture);
                }
            }
            values->append(value);
        }
        form->addReads(*values, &m_meshReads);
    };
    take(p.meshDepth.get(), &p.meshDepthValues);
    take(p.mesh.get(), &p.meshValues);
}

// ABI 97: what the vertex and the fragment stages of one run both sample. QRhi gives one barrier for the run and names
// the earlier stage alone, so what compute or a pass before it wrote was made ready for the vertices only.
void ModeContent::takeSharedReads(int first, int last)
{
    if (m_res->rhi->backend() != QRhi::Vulkan)
        return;                               // the barriers are Vulkan's
    const ModeProgram &program = m_source->drawnProgram();
    constexpr int vertex = int(QRhiShaderResourceBinding::VertexStage);
    constexpr int fragment = int(QRhiShaderResourceBinding::FragmentStage);
    const auto reads = [&](int k, const QByteArray &texture) {
        int stages = 0;
        for (const PassSampler &s : program.passes.at(k).samplers) {
            if (s.texture == texture)
                stages |= s.stages ? s.stages : fragment;
        }
        return stages;
    };
    for (int k = first; k <= last; ++k) {
        if (m_res->passes[k].mesh || drawsNothing(k))
            continue;
        for (const PassSampler &s : program.passes.at(k).samplers) {
            if (!(s.stages & vertex))
                continue;
            int stages = 0;
            for (int other = first; other <= last; ++other)
                stages |= drawsNothing(other) ? 0 : reads(other, s.texture);
            QRhiTexture *texture = stages & fragment ? samplerTexture(s.texture) : nullptr;
            if (texture)
                m_meshReads.append({ texture, nullptr, kDrawStages });
        }
    }
}

bool ModeContent::drawsDepthFirst(int index) const
{
    return m_res->passes[index].meshDepth && !drawsNothing(index);
}

void ModeContent::drawMeshForm(QRhi *rhi, QRhiCommandBuffer *cb, int index, bool depth, const QRect &viewport,
                               const QRect &scissor)
{
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    Resources::Pass &p = m_res->passes[index];
    MeshShaderPass *const form = depth ? p.meshDepth.get() : p.mesh.get();
    const SceneTargets::Target *target = m_targets.target(effectiveTarget(index));
    if (!form || !target)
        return;
    quint32 groups[3];
    for (int a = 0; a < 3; ++a)
        groups[a] = resolveCount(pass.groups[a], 0);
    if (!groups[0] || !groups[1] || !groups[2])
        return;                               // nothing to draw this record
    quint64 held = 0;
    if (const quint64 asked = form->groupsOverLimit(groups, &held)) {
        if (!depth)                           // said once, by the form that draws the colour
            refuseDraw(index, RefusedMeshGroups, asked, held);
        return;
    }
    QString why;
    if (!form->draw(rhi, cb, depth ? p.meshDepthValues : p.meshValues, groups, viewport, scissor, target->allocation,
                    m_textureObjects, m_registry ? m_registry->edges() : 0, &why)) {
        ++m_drawsMissed;                      // ABI 60: a persistent run holds nothing
        m_reason = QStringLiteral("pass '%1' %2").arg(QString::fromLatin1(pass.name), why);
    }
}

void ModeContent::syncSkippedPasses()
{
    const quint64 asked = skippedScenePassesGeneration();
    const ModeProgram &program = m_source->drawnProgram();
    if (asked == 0 || (asked == m_skippedGeneration && program.generation == m_skippedProgram))
        return;                               // never asked (the product), or nothing changed
    const QList<QByteArray> names = skippedScenePasses(&m_skippedGeneration);
    m_skippedProgram = program.generation;
    m_skippedPasses = PassMask();
    for (int i = 0; i < int(program.passes.size()) && i < kMaxModePasses; ++i) {
        if (names.contains(program.passes.at(i).name))
            m_skippedPasses.set(i);
    }
    for (Resources::Held &held : m_res->held)
        held = Resources::Held {};            // a persistent run drawn under another list is drawn again
}

void ModeContent::drawPass(QRhi *rhi, QRhiCommandBuffer *cb, int index, const QRect &viewport,
                           const QRhiCommandBuffer::VertexInput &triangle, const QRect &scissor,
                           quint32 triangleVertices)
{
    Q_UNUSED(rhi);
    if (m_skippedPasses.test(index))
        return;                               // harness (skip_scene_passes)
    if (entrySkipped(index))
        return;                               // ABI 42 (N5.6): no work this record (its "when" field is 0)
    const ModeProgram &program = m_source->drawnProgram();
    const ModePass &pass = program.passes.at(index);
    Resources &r = *m_res;
    Resources::Pass &p = r.passes[index];
    if (p.mesh) {
        drawMeshForm(rhi, cb, index, false, viewport, scissor); // ABI 86: raw, with nothing of QRhi's set before it
        return;
    }
    // ABI 66 (VRS rule 3): a pass at a coarse rate sets it after binding its pipeline and returns to 1x1 after its
    // draws, so no rate outlives the pass on any backend.
    struct ShadingRateReset {
        QRhiCommandBuffer *cb = nullptr;
        ~ShadingRateReset() { if (cb) cb->setShadingRate(QSize(1, 1)); }
    } shadingRateReset;
    const auto coarseRate = [&]() {
        if (p.shadingRate) {
            cb->setShadingRate(pass.shadingRate);
            shadingRateReset.cb = cb;
        }
    };
    // The arena's offsets of this pass's blocks (D15 point 3).
    QRhiCommandBuffer::DynamicOffset offsets[2];
    int count = 0;
    const int blockAt = pass.block.valid() ? count++ : -1;
    if (blockAt >= 0)
        offsets[blockAt] = { pass.block.binding(), p.blockOffset };
    if (pass.conventions)
        offsets[count++] = { kConventionsBinding, r.conventionsOffset };
    if (pass.stage == StageKind::TransparencyResolve) {
        // N3.4 (D17 point 2): nothing to resolve where the target is dormant (its passes drew their sorted packs).
        if (!p.pipeline)
            return;
        countTransparencyResolve();
        // Its accumulation and coverage are read per sample (multisampled textures, no sampler state): OpenGL only.
        adoptMultisampleSamplerState(rhi, p.bindings.get());
    }
    if (!pass.ownVertex()) {
        setGraphicsPipelineAdopting(cb, p.pipeline.get());
        coarseRate();
        setViewportAndScissor(cb, viewport, scissor, r.scissorEnabled);
        cb->setShaderResources(nullptr, count, offsets);
        cb->setVertexInput(0, 1, &triangle);
        drawCounted(cb, triangleVertices);
        return;
    }
    const bool clockwise = pass.frontSelector.kind == DrawCount::Kind::Named && resolveCount(pass.frontSelector, 0) == 1;
    setGraphicsPipelineAdopting(cb, clockwise && p.pipelineCw ? p.pipelineCw.get() : p.pipeline.get());
    coarseRate();
    setViewportAndScissor(cb, viewport, scissor, r.scissorEnabled);
    const ModeMeshes::Gpu *mesh = p.meshBinding ? m_meshes.find(pass.mesh) : nullptr;
    const ModeStreams::Stream *instanceStream = p.instanceBinding ? m_streams.find(pass.instanceFrom) : nullptr;
    const ModeStorage::Buffer *instanceStorage = p.instanceBinding && !instanceStream ? m_storage.buffer(pass.instanceFrom)
                                                                                      : nullptr; // N3.3
    const ModeMeshes::Gpu *instanceMesh = p.instanceBinding && !instanceStream && !instanceStorage
        ? m_meshes.find(pass.instanceFrom) : nullptr;
    QRhiCommandBuffer::VertexInput inputs[2];
    int bound = 0;
    if (mesh)
        inputs[bound++] = { mesh->vertices.get(), 0 };
    if (instanceStream)
        inputs[bound++] = { instanceStream->buffer.get(), 0 };
    else if (instanceStorage)
        inputs[bound++] = { instanceStorage->buffer.get(), 0 };
    else if (instanceMesh)
        inputs[bound++] = { instanceMesh->instances.get(), 0 };
    if (bound != int(p.meshBinding) + int(p.instanceBinding)) {
        ++m_drawsMissed;                      // ABI 60: a persistent run holds nothing
        return;                               // a source went (a mesh removed): the next build follows
    }
    QRhiBuffer *const welded = mesh ? mesh->indices.get() : nullptr; // ABI 82: the vertices' places, in drawing order
    if (welded && (pass.batched() || !pass.indirect.isEmpty() || pass.readsVertexIndex)) {
        refuseDraw(index, RefusedWeldedMesh, mesh->vertexCount, mesh->ownVertices);
        return;
    }
    if (bound)
        cb->setVertexInput(0, bound, inputs, welded, 0, QRhiCommandBuffer::IndexUInt32);
    const quint32 vertices = resolveCount(pass.vertices, mesh ? mesh->vertexCount : 0u);
    // Audit 4 M1: every count is checked here, at the record, against the buffer it reads (robustBufferAccess is off:
    // a fetch past a vertex buffer is undefined, on some drivers a device loss). A pass without a mesh reads no vertex
    // buffer per vertex, and one without an instance source none per instance.
    quint32 instanceRecords = instanceMesh ? instanceMesh->instanceCount : 0u;
    if (instanceStream && instanceStream->decl.layout.stride) {
        // Audit 4 H2: an instance stream holds its used records this record (the bytes past them are another frame
        // slot's on Vulkan, undefined on OpenGL).
        instanceRecords = instanceStream->used / instanceStream->decl.layout.stride;
    }
    if (instanceStorage && instanceStorage->decl.layout.stride) {
        // N3.3: a storage buffer a compute entry writes holds every record it has (zeroed at its allocation, never
        // past its bytes).
        instanceRecords = quint32(instanceStorage->bytes / instanceStorage->decl.layout.stride);
    }
    const quint64 lastVertex = quint64(pass.firstVertex) + quint64(vertices);
    if (mesh && vertices && lastVertex > mesh->vertexCount) {
        refuseDraw(index, RefusedVerticesPastMesh, lastVertex, mesh->vertexCount);
        return;
    }
    if (pass.batched()) {
        const RuntimeSchema *schema = m_source->drawnStill() ? nullptr : m_source->drawnSchema();
        const fa::Field *table = schema ? schema->field(pass.batches) : nullptr;
        const quint32 batches = resolveCount(pass.batchCount, 0);
        if (batches > quint32(qMax(0, p.copies))) {
            refuseDraw(index, RefusedBatchesPastTable, batches, quint64(qMax(0, p.copies)));
            return;
        }
        if (!table || batches == 0 || vertices == 0)
            return;
        if (p.drawParameters && m_streams.batchCommands()) {
            // Form 3: one multi-draw; gl_DrawID picks each batch's table entry.
            cb->setShaderResources(nullptr, count, offsets);
            drawIndirectCounted(cb, m_streams.batchCommands(), quint32(index) * kMaxBatches * kIndirectCommandBytes,
                                batches, kIndirectCommandBytes);
            countIndirectDraw();
            countBatched(true);
            return;
        }
        // Form 2: one draw a batch, its block at its dynamic offset (u_srpss_batch its index).
        const QByteArray record = m_source->frameRecord();
        for (quint32 b = 0; b < batches; ++b) {
            if (blockAt >= 0)
                offsets[blockAt].second = p.blockOffset + b * p.blockStride;
            const quint32 instances = recordU32At(record, table->offset + 8 * b + 4);
            if (instances == 0)
                continue;
            cb->setShaderResources(nullptr, count, offsets);
            drawCounted(cb, vertices, instances, pass.firstVertex, 0);
        }
        countBatched(false);
        return;
    }
    cb->setShaderResources(nullptr, count, offsets);
    if (!pass.indirect.isEmpty()) {
        const ModeStreams::Stream *commands = m_streams.find(pass.indirect);
        if (!commands) {
            // N3.3: a storage buffer a compute entry wrote: its command count checked against its bytes at the record,
            // as a stream's is. Its commands are the GPU's (written by the mode's compute entry, never seen here).
            const ModeStorage::Buffer *storageCommands = m_storage.buffer(pass.indirect);
            const quint32 drawn = storageCommands ? resolveCount(pass.drawCount, 0) : 0u;
            const quint32 held = storageCommands ? quint32(storageCommands->bytes / kIndirectCommandBytes) : 0u;
            if (drawn > held) {
                refuseDraw(index, RefusedCommandsPastStorage, drawn, held);
                return;
            }
            if (drawn && storageCommands->buffer) {
                drawIndirectCounted(cb, storageCommands->buffer.get(), 0, drawn, kIndirectCommandBytes);
                countIndirectDraw();
            }
            return;
        }
        const quint32 drawn = resolveCount(pass.drawCount, 0);
        const quint32 held = commands->decl.capacity / kIndirectCommandBytes;
        if (drawn > held) {
            refuseDraw(index, RefusedCommandsPastStream, drawn, held);
            return;
        }
        if (!drawn || !commands->field)
            return;
        // The record's commands as the stream uploaded them (its firstInstance written as 0): each within the mesh's
        // vertices and the instance source's records.
        const QByteArray record = m_source->frameRecord();
        for (quint32 c = 0; c < drawn; ++c) {
            const quint32 at = commands->field->offset + c * kIndirectCommandBytes;
            const quint32 commandVertices = recordU32At(record, at);
            const quint32 commandInstances = recordU32At(record, at + 4);
            const quint64 commandLast = quint64(recordU32At(record, at + 8)) + quint64(commandVertices);
            if (mesh && commandVertices && commandLast > mesh->vertexCount) {
                refuseDraw(index, RefusedCommandVertices, commandLast, mesh->vertexCount);
                return;
            }
            if (p.instanceBinding && commandInstances > instanceRecords) {
                refuseDraw(index, RefusedCommandInstances, commandInstances, instanceRecords);
                return;
            }
        }
        drawIndirectCounted(cb, commands->buffer.get(), 0, drawn, kIndirectCommandBytes);
        countIndirectDraw();
        return;
    }
    const quint32 instances = resolveCount(pass.instances, instanceRecords);
    if (instanceStream && instances != instanceRecords) {
        // Audit 4 H2: an instance stream is drawn exactly its used records; the harness control draws past them, up
        // to its capacity.
        const quint32 capacity = instanceStream->decl.layout.stride
            ? instanceStream->decl.capacity / instanceStream->decl.layout.stride : 0u;
        if (!instancesPastUsed() || instances > capacity) {
            refuseDraw(index, RefusedInstancesNotUsed, instances, instanceRecords);
            return;
        }
    } else if ((instanceMesh || instanceStorage) && instances > instanceRecords) {
        refuseDraw(index, RefusedInstancesPastSource, instances, instanceRecords); // audit 4 M1; N3.3 storage
        return;
    }
    if (vertices && instances && welded)
        drawIndexedCounted(cb, vertices, instances, pass.firstVertex, 0, directFirstInstance());
    else if (vertices && instances)
        drawCounted(cb, vertices, instances, pass.firstVertex, directFirstInstance()); // 0 but for the harness control
}

// ------------------------------------------------------------------------------------------------- N3.3 (D16)

bool ModeContent::computeBindings(const Resources &r, int index, QList<QRhiShaderResourceBinding> *out) const
{
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    const Resources::Pass &p = r.passes[index];
    const QRhiShaderResourceBinding::StageFlags cs = QRhiShaderResourceBinding::ComputeStage;
    out->clear();
    QRhiBuffer *arena = m_streams.arena();
    if (pass.block.valid()) {
        if (!arena)
            return false;
        out->append(QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(pass.block.binding(), cs, arena,
                                                                              quint32(pass.block.size())));
    }
    // D16 point 3: each resource by its declared access, so QRhi derives its barriers. The harness's write-as-read
    // control records a written binding as a read (QRhi then has no write to order: read-after-write's negative control).
    const bool asRead = computeWriteAsRead();
    for (const ComputeBinding &b : pass.computeBindings) {
        const StorageAccess access = asRead ? StorageAccess::Read : b.access;
        switch (b.kind) {
        case ComputeResource::Buffer:
        case ComputeResource::Stream:
        case ComputeResource::Mesh: {
            QRhiBuffer *buffer = nullptr;
            if (b.kind == ComputeResource::Buffer) {
                const ModeStorage::Buffer *storage = m_storage.buffer(b.resource);
                buffer = storage ? storage->buffer.get() : nullptr;
            } else if (b.kind == ComputeResource::Stream) {
                const ModeStreams::Stream *stream = m_streams.find(b.resource);
                buffer = stream ? stream->buffer.get() : nullptr;
            } else {
                const ModeMeshes::Gpu *mesh = m_meshes.find(b.resource);
                buffer = mesh && mesh->storage ? mesh->vertices.get() : nullptr;
            }
            if (!buffer)
                return false;
            out->append(access == StorageAccess::Read  ? QRhiShaderResourceBinding::bufferLoad(b.binding, cs, buffer)
                        : access == StorageAccess::Write ? QRhiShaderResourceBinding::bufferStore(b.binding, cs, buffer)
                                                         : QRhiShaderResourceBinding::bufferLoadStore(b.binding, cs, buffer));
            break;
        }
        case ComputeResource::Image: {
            const ModeStorage::Image *image = m_storage.image(b.resource);
            if (!image)
                return false;
            QRhiTexture *texture = image->texture.get();
            out->append(access == StorageAccess::Read  ? QRhiShaderResourceBinding::imageLoad(b.binding, cs, texture, 0)
                        : access == StorageAccess::Write ? QRhiShaderResourceBinding::imageStore(b.binding, cs, texture, 0)
                                                         : QRhiShaderResourceBinding::imageLoadStore(b.binding, cs, texture, 0));
            break;
        }
        }
    }
    for (int s = 0; s < int(pass.samplers.size()); ++s) {
        const PassSampler &declared = pass.samplers.at(s);
        QRhiTexture *texture = samplerTexture(declared.texture);
        if (!texture || s >= p.samplerCount || !p.samplers[s])
            return false;
        if (!itemTextureFilterRefusal(r.rhi, pass, declared).isEmpty())
            return false;                     // ABI 48, as passBindings
        out->append(QRhiShaderResourceBinding::sampledTexture(declared.binding, cs, texture, p.samplers[s].get()));
    }
    return true;
}

quint32 ModeContent::computeGroups(QRhi *rhi, const ModePass &pass, int axis) const
{
    quint32 groups = 0;
    if (!pass.groupsOver.isEmpty()) {
        // The resource's extent over the local size, rounded up (a buffer's 32-bit words along x).
        quint64 extent = 1;
        if (const ModeStorage::Image *image = m_storage.image(pass.groupsOver))
            extent = quint64(image->decl.size[axis]);
        else if (const ModeStorage::Buffer *buffer = m_storage.buffer(pass.groupsOver))
            extent = axis == 0 ? quint64(buffer->bytes / 4u) : 1u;
        else
            return 0;
        groups = quint32((extent + pass.localSize[axis] - 1) / pass.localSize[axis]);
    } else {
        groups = resolveCount(pass.groups[axis], 0);
    }
    const int limit = rhi->resourceLimit(QRhi::MaxThreadGroupsPerDimension);
    return limit > 0 && groups > quint32(limit) ? ~0u : groups; // ~0: past the device's limit (not dispatched)
}

bool ModeContent::entrySkipped(int index) const
{
    if (!whenOff(index))
        return false;
    countEntrySkipped();
    return true;
}

bool ModeContent::drawsNothing(int index) const
{
    if (m_skippedPasses.test(index) || whenOff(index))
        return true;
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    const Resources::Pass &p = m_res->passes[index];
    if (pass.stage == StageKind::TransparencyResolve)
        return !p.pipeline;                   // its target dormant
    if (p.mesh)                               // ABI 86: the mesh form is what draws
        return !resolveCount(pass.groups[0], 0) || !resolveCount(pass.groups[1], 0) || !resolveCount(pass.groups[2], 0);
    if (!pass.ownVertex() || (p.meshBinding && !m_meshes.find(pass.mesh)))
        return false;
    if (pass.batched())
        return resolveCount(pass.batchCount, 0) == 0;
    if (!pass.indirect.isEmpty())
        return resolveCount(pass.drawCount, 0) == 0;
    const ModeStreams::Stream *stream = p.instanceBinding ? m_streams.find(pass.instanceFrom) : nullptr;
    const quint32 records = stream && stream->decl.layout.stride ? stream->used / stream->decl.layout.stride : 1u;
    const quint32 instances = resolveCount(pass.instances, records);
    if (stream && instances != records)
        return false;                         // refused: an instance stream is drawn exactly its used records
    return instances == 0 || resolveCount(pass.vertices, 1u) == 0;
}

bool ModeContent::defocusRuns(int index) const
{
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    const SceneTargets::Target *layer = m_targets.target(pass.stageSource);
    const SceneTargets::Target *onto = m_targets.target(pass.target);
    return !m_skippedPasses.test(index) && !whenOff(index) && m_post.hasDefocus(index) && layer && onto
        && layer->colour[0] && layer->colour[1] && onto->renderTarget;
}

quint32 ModeContent::resolvesRead(int target, int last) const
{
    constexpr quint32 kEvery = (1u << kMaxTargetColour) - 1u;
    const SceneTargets::Target &t = *m_targets.target(target);
    if (t.samples <= 1 || t.decl.persistent || t.decl.cube || t.decl.resolveEachRun || resolveEveryRun())
        return kEvery;
    const ModeProgram &program = m_source->drawnProgram();
    quint32 read = 0;
    for (int j = last + 1; j < m_res->passCount; ++j) {
        const ModePass &later = program.passes.at(j);
        read |= later.colourReads[target];
        if (later.capture || later.compute || later.prefilter || later.depthClear || later.upscale
            || effectiveTarget(j) != target)
            continue;                         // no run on this target
        if (later.stage == StageKind::Defocus ? defocusRuns(j) : !drawsNothing(j))
            return read;                      // the next run, which resolves what is read after it
    }
    return kEvery;                            // the last run: what is read after it, and by the harness
}

bool ModeContent::whenOff(int index) const
{
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    if (pass.when.isEmpty())
        return false;
    const RuntimeSchema *schema = m_source->drawnStill() ? nullptr : m_source->drawnSchema();
    const fa::Field *field = schema ? schema->field(pass.when) : nullptr;
    if (!field || field->kind != fa::FieldKind::U32 || field->count != 1)
        return false;                         // refused at the accept; drawn as declared
    return recordU32At(m_source->frameRecord(), field->offset) == 0;
}

bool ModeContent::persistentKey(const TargetDeclaration &decl, quint32 *key) const
{
    const RuntimeSchema *schema = m_source->drawnStill() ? nullptr : m_source->drawnSchema();
    const fa::Field *field = schema ? schema->field(decl.persistentKey) : nullptr;
    if (!field || field->kind != fa::FieldKind::U32 || field->count != 1)
        return false;                         // a still, or refused at the accept: drawn every record
    *key = recordU32At(m_source->frameRecord(), field->offset);
    return true;
}

void ModeContent::reportCheck()
{
    if (!m_check || m_check->done.loadAcquire() == 0)
        return;                               // none in flight, or QRhi has not completed it: never waited on
    const QByteArray &data = m_check->result.data;
    QJsonArray floats;
    for (qsizetype at = 0; at + 4 <= data.size(); at += 4) {
        float v = 0.0f;
        std::memcpy(&v, data.constData() + at, 4);
        floats.append(double(v));
    }
    QJsonObject report;
    report.insert(QStringLiteral("entry"), QString::fromLatin1(m_check->entry));
    report.insert(QStringLiteral("buffer"), QString::fromLatin1(m_check->buffer));
    report.insert(QStringLiteral("bytes"), int(data.size()));
    report.insert(QStringLiteral("floats"), floats);
    report.insert(QStringLiteral("hex"), QString::fromLatin1(data.toHex()));
    m_source->noteCheck(report);
    qInfo("srpss core: check '%s' read back %d bytes of '%s' (reported once, the content's state \"check\")",
          m_check->entry.constData(), int(data.size()), m_check->buffer.constData());
    countCheckReport();
    m_check.reset();
}

bool ModeContent::syncStorage(QRhi *rhi, QRhiCommandBuffer *cb, const ColorTarget &target, QString *error)
{
    reportCheck();                            // ABI 42 (N5.6): a check QRhi completed since, reported once
    const ModeProgram &program = m_source->drawnProgram();
    if (program.generation != m_computeProgram) {
        // A new program: each entry it declares again by name keeps its history (audit 5 M2; the storage itself is kept
        // where declared the same way, and an entry is fresh only when its own storage was made zeroed).
        m_computeProgram = program.generation;
        retrackCompute(program);
    }
    // Audit 5 M1: empty() counts the buffers a program without storage replaced, until the next sync releases them.
    if (program.buffers.isEmpty() && program.images.isEmpty() && m_storage.empty())
        return true;                          // nothing declared, nothing held: no work
    QRhiResourceUpdateBatch *edgeUpdates = rhi->nextResourceUpdateBatch(); // its own: the record's batch is still filling
    bool fresh = false;
    const bool hadStorage = m_storage.holds();
    if (!m_storage.sync(rhi, edgeUpdates, program.buffers, m_source->drawnImages(), program.drawSettings, &fresh, error)) {
        edgeUpdates->release();
        const qint64 failures = m_latch.failed(latchKey(rhi, target), *error);
        m_source->noteFailure(*error, failures);
        return false;
    }
    bool seeded = false;
    if (m_source->storageSeedPending()) {
        // N3.9 (ABI 58): a display move carried its source's history here. It goes over the buffers of the same name
        // and size before any pass of this record, and the entries over them keep it: the drift's header names the
        // step it last applied, so the next dispatch applies the record window's steps after it, as the source would
        // have (a gap past the window restarts it there, as any render gap does).
        if (std::shared_ptr<StorageReadback> seed = m_source->takeStorageSeedFor(program.buffers)) {
            const QList<QByteArray> names = m_storage.seed(edgeUpdates, seed->take());
            seeded = !names.isEmpty();
            markSeeded(program, names);
            m_source->noteStorageSeeded(int(names.size()));
        }
    }
    if (fresh) {
        ++m_freshGeneration;
        // A carried history is no loss: the lost edge is for a content made again with nothing to go on.
        if (!seeded && !hadStorage && !m_storageHeldHere && m_source->storageHeld()) {
            // D16 choice I: a content made again found its storage gone; the owner is told once (the lost edge).
            QStringList names;
            for (const StorageBufferDeclaration &b : program.buffers)
                names.append(QStringLiteral("state:") + QString::fromLatin1(b.name));
            for (const StorageImageDeclaration &i : program.images)
                names.append(QStringLiteral("state:") + QString::fromLatin1(i.name));
            m_source->texturesLost(names);
            countStateLost();
        }
    }
    if (!syncGeometry(rhi, cb, program, error)) {     // ABI 42 (D3): before the bindings over the storage
        edgeUpdates->release();
        const qint64 failures = m_latch.failed(latchKey(rhi, target), *error);
        m_source->noteFailure(*error, failures);
        return false;
    }
    const bool holds = m_storage.holds();
    m_storageHeldHere = holds;
    m_source->setStorageHeld(holds);
    // The edge's kernels (clears, prefix copies) and the images' zeros, recorded now, before any pass of the record.
    const bool zeros = m_storage.uploadedAtSync();
    QRhiResourceUpdateBatch *left = m_storage.recordEdges(rhi, cb, edgeUpdates);
    if (left && zeros)
        resourceUpdateCounted(cb, left);      // outside any pass: an image's zeros, before any pass reads it
    else if (left)
        left->release();                      // nothing in it (the common record): back to QRhi's pool
    if (m_storage.objects() != m_storageObjectsSeen) {
        m_storageObjectsSeen = m_storage.objects();
        ++m_textureObjects;                   // the bindings over the storage are made again (pipelines kept)
    }
    if (m_storage.objects() != m_storageNoted) {
        m_storageNoted = m_storage.objects(); // the state at an edge only, never per record
        QJsonObject state = m_storage.stateJson();
        state.insert(QStringLiteral("device"), computeDeviceFacts(rhi));
        state.insert(QStringLiteral("fresh_generation"), double(m_freshGeneration));
        m_source->noteStorage(state);
    }
    return true;
}

bool ModeContent::syncGeometry(QRhi *rhi, QRhiCommandBuffer *cb, const ModeProgram &program, QString *error)
{
    m_geometryWaiting = false;
    bool declares = false;
    for (const StorageBufferDeclaration &b : program.buffers)
        declares = declares || b.geometry;
    if (!declares && m_storage.geometryResidencies() == 0)
        return true;                          // no geometry: nothing read, nothing held
    const quint64 serial = m_source->geometryArenaSerial();
    if (serial != m_geometryArenaSerial) {
        // A new name (an activation's arena, or none): this view goes and the new one opens, once per name; a name that
        // does not open is reported once and waited on (the next name opens again), never retried per record.
        m_geometryArenaSerial = serial;
        m_geometryArena.close();
        const QByteArray name = m_source->geometryArenaName();
        QString reason;
        if (!name.isEmpty() && !m_geometryArena.open(name, &reason))
            qWarning("srpss core: %s", qPrintable(reason));
        m_storage.releaseGeometry();          // D3 point 3: another activation's keys are never kept
    }
    const RuntimeSchema *schema = m_source->drawnStill() ? nullptr : m_source->drawnSchema();
    const QByteArray &record = m_source->frameRecord();
    for (const StorageBufferDeclaration &b : program.buffers) {
        if (!b.geometry)
            continue;
        const fa::Field *field = schema ? schema->field(b.geometryKey) : nullptr;
        GeometryKey key;
        if (field && field->kind == fa::FieldKind::U32 && field->count == quint32(kGeometryKeyWords)
            && quint64(field->offset) + 4u * kGeometryKeyWords <= quint64(record.size())) {
            quint32 words[kGeometryKeyWords];
            for (int w = 0; w < kGeometryKeyWords; ++w)
                words[w] = recordU32At(record, field->offset + 4u * quint32(w));
            key = GeometryKey::fromWords(words);
        }
        m_geometryKeys[b.name] = key;         // assigned in place: one node a name, made once
    }
    QRhiResourceUpdateBatch *uploads = rhi->nextResourceUpdateBatch();
    bool changed = false;
    if (!m_storage.syncGeometry(rhi, uploads, &m_geometryArena, program.buffers, m_geometryKeys, &changed,
                                &m_geometryWaiting, error)) {
        uploads->release();
        return false;
    }
    if (changed)
        resourceUpdateCounted(cb, uploads);   // outside any pass: a new key's bytes, before any pass reads them
    else
        uploads->release();
    return true;
}

void ModeContent::decideDispatches()
{
    const ModeProgram &program = m_source->drawnProgram();
    const QByteArray &record = m_source->frameRecord();
    const RuntimeSchema *schema = m_source->drawnSchema();
    const bool everyRecord = computeTriggerEveryRecord();
    for (int i = 0; i < m_res->passCount && i < kMaxModePasses; ++i) {
        const ModePass &pass = program.passes.at(i);
        m_dispatch[i] = false;
        if (!pass.compute)
            continue;
        quint64 value = m_source->frameSerial();
        if (pass.trigger.kind == ComputeTrigger::Kind::Field) {
            const fa::Field *field = schema ? schema->field(pass.trigger.field) : nullptr;
            value = field ? recordU32At(record, field->offset) : 0u;
        }
        ComputeTrack &t = m_compute[i];
        // ABI 37 (N4.i): a "draw" entry derives from what this record draws, so every drawn record has its work (its
        // trigger the count of its dispatches, strictly rising; this runs only for a record that draws its passes).
        const bool drawn = pass.trigger.kind == ComputeTrigger::Kind::Draw;
        if (drawn)
            value = t.dispatched ? t.lastTrigger + 1 : 1;
        // Audit 5 M2: fresh per entry, from its own storage bindings (a buffer or image of another entry made again, or
        // the same program sent again, restarts nothing).
        const quint64 freshKey = entryFreshKey(pass);
        const bool fresh = !t.dispatched || t.freshSeen != freshKey;
        // ABI 64 (R-302): an item texture switches when its upload job is done, records after the one that named it, so
        // a field entry dispatched at that record worked from the old image. A front that changed is new work too.
        const quint64 textures = pass.trigger.kind == ComputeTrigger::Kind::Field
            ? triggerTextureKey(pass.trigger.field) : 0u;
        // ABI 42 (N5.6): a "once" entry (a check) only at its first record with its storage (fresh), never again.
        const bool once = pass.trigger.kind == ComputeTrigger::Kind::Once;
        const bool due = drawn || (once ? (fresh || t.changed)
                                        : (fresh || t.changed || value != t.lastTrigger
                                           || textures != t.texturesSeen || everyRecord));
        if (!due) {
            countSkipped();                   // no new work: nothing dispatched (a re-record of the same frame)
            continue;
        }
        if (!geometryKeysResident(pass)) {
            // ABI 46 (N5.6, D3): an entry binding a geometry buffer whose record key is not resident yet (the arena
            // has not given it: its bank unwritten or torn at this record) is held, its trigger kept, so the next
            // record holding the key dispatches from where the entry last did (the drift window's suffix), never this
            // record's work over the previous key's geometry.
            countGeometryHold();
            continue;
        }
        m_dispatch[i] = true;
        // u_srpss_compute: (the trigger, its value at the last dispatch, fresh, the dispatches since the storage was
        // made), into the arena's copy (written whole after this).
        const Resources::Pass &p = m_res->passes[i];
        if (pass.computeMemberOffset >= 0 && p.copies > 0) {
            const quint32 member[4] = { quint32(value), t.dispatched ? quint32(t.lastTrigger) : 0u, fresh ? 1u : 0u,
                                        fresh ? 0u : quint32(t.dispatches) };
            const quint64 at = quint64(p.blockOffset) + quint64(pass.computeMemberOffset);
            if (at + sizeof(member) <= quint64(m_arena.size()))
                std::memcpy(m_arena.data() + at, member, sizeof(member));
        }
        t.dispatches = fresh ? 1 : t.dispatches + 1;
        t.dispatched = true;
        t.changed = false;
        t.lastTrigger = value;
        t.freshSeen = freshKey;
        t.texturesSeen = textures;
    }
}

quint64 ModeContent::triggerTextureKey(const QByteArray &field) const
{
    quint64 key = 0;
    for (const ModePass &pass : m_source->drawnProgram().passes) {
        if (!pass.compute || pass.trigger.kind != ComputeTrigger::Kind::Field || pass.trigger.field != field)
            continue;
        for (const PassSampler &sampler : pass.samplers) {
            // An item texture only: a target or a storage image is written by the record's own passes.
            if (const GpuTexture *texture = front(sampler.texture))
                key = key * 1099511628211u + texture->generation;
        }
    }
    return key;
}

bool ModeContent::geometryKeysResident(const ModePass &pass) const
{
    for (const ComputeBinding &b : pass.computeBindings) {
        if (b.kind != ComputeResource::Buffer)
            continue;
        // "<name>@previous" reads the key its current one replaces: the entry waits on the current key alone.
        const QByteArray base = b.resource.endsWith("@previous") ? b.resource.chopped(9) : b.resource;
        const auto key = m_geometryKeys.constFind(base);
        if (key != m_geometryKeys.cend() && !m_storage.geometryResident(base, key.value()))
            return false;
    }
    return true;
}

void ModeContent::markSeeded(const ModeProgram &program, const QList<QByteArray> &seeded)
{
    if (seeded.isEmpty())
        return;
    for (int i = 0; i < int(program.passes.size()) && i < kMaxModePasses; ++i) {
        const ModePass &pass = program.passes.at(i);
        if (!pass.compute)
            continue;
        // Kept only when every storage buffer it binds was seeded and it binds no storage image (an image is made
        // zeroed on this content): a geometry buffer or a stream is the record's, never history.
        bool all = true;
        bool any = false;
        for (const ComputeBinding &b : pass.computeBindings) {
            if (b.kind == ComputeResource::Image && m_storage.freshOf(b.kind, b.resource) != 0u)
                all = false;
            if (b.kind != ComputeResource::Buffer || !m_storage.buffer(b.resource))
                continue;
            any = true;
            all = all && seeded.contains(b.resource);
        }
        if (!any || !all)
            continue;
        ComputeTrack &t = m_compute[i];
        t.dispatched = true;                  // its history is the carried one: not fresh at its next dispatch
        t.freshSeen = entryFreshKey(pass);
    }
}

quint64 ModeContent::entryFreshKey(const ModePass &pass) const
{
    quint64 key = 0;
    for (const ComputeBinding &b : pass.computeBindings)
        key = qMax(key, m_storage.freshOf(b.kind, b.resource));
    return key;
}

void ModeContent::retrackCompute(const ModeProgram &program)
{
    ComputeTrack previous[kMaxModePasses];
    for (int i = 0; i < kMaxModePasses; ++i) {
        previous[i] = std::move(m_compute[i]);
        m_compute[i] = ComputeTrack();
    }
    for (int i = 0; i < int(program.passes.size()) && i < kMaxModePasses; ++i) {
        const ModePass &pass = program.passes.at(i);
        if (!pass.compute)
            continue;
        ComputeTrack &t = m_compute[i];
        for (const ComputeTrack &old : previous) {
            if (old.name.isEmpty() || old.name != pass.name)
                continue;
            t = old;                          // its history (dispatches, last trigger, fresh key) kept
            bool same = old.shader == pass.computeShader && old.bindings.size() == pass.computeBindings.size()
                && old.trigger.kind == pass.trigger.kind && old.trigger.field == pass.trigger.field;
            for (qsizetype k = 0; same && k < pass.computeBindings.size(); ++k) {
                const ComputeBinding &a = old.bindings.at(k);
                const ComputeBinding &b = pass.computeBindings.at(k);
                same = a.name == b.name && a.resource == b.resource && a.kind == b.kind && a.access == b.access;
            }
            t.changed = old.changed || !same; // a changed entry dispatches at the next record (not fresh)
            break;
        }
        t.name = pass.name;
        t.shader = pass.computeShader;
        t.bindings = pass.computeBindings;
        t.trigger = pass.trigger;
    }
}

void ModeContent::recordCompute(QRhi *rhi, QRhiCommandBuffer *cb, int index, QRhiResourceUpdateBatch **pending,
                                bool *open)
{
    const ModePass &pass = m_source->drawnProgram().passes.at(index);
    Resources::Pass &p = m_res->passes[index];
    if (!m_dispatch[index] || !p.computePipeline)
        return;
    quint32 groups[3];
    for (int a = 0; a < 3; ++a)
        groups[a] = computeGroups(rhi, pass, a);
    if (groups[0] == ~0u || groups[1] == ~0u || groups[2] == ~0u) {
        // Every count a dispatch reads is checked: past the device's limit, nothing is dispatched. The reason is made at
        // its edge only (once a build, as a draw's refusal is: audit 4), never per record.
        countDrawRefused();
        if (p.refusal != RefusedGroupsPastDevice) {
            p.refusal = RefusedGroupsPastDevice;
            p.refusalReason = QStringLiteral("compute entry '%1': its groups pass the device's %2 a dimension; not "
                                             "dispatched").arg(QString::fromLatin1(pass.name))
                                  .arg(rhi->resourceLimit(QRhi::MaxThreadGroupsPerDimension));
            m_source->noteRefused(p.refusalReason);
            m_meshBuffersNoted = ~quint64(0); // the mesh-buffer state's draws_refused names it after this record
        }
        return;
    }
    if (groups[0] == 0 || groups[1] == 0 || groups[2] == 0)
        return;                               // nothing to do this record
    if (!*open) {
        beginComputePassCounted(cb, *pending); // D16 choice A: its own QRhi compute pass
        *pending = nullptr;
        *open = true;
        countComputePass();
    }
    setComputePipelineAdopting(cb, p.computePipeline.get());
    if (pass.block.valid()) {
        const QRhiCommandBuffer::DynamicOffset offset { pass.block.binding(), p.blockOffset };
        cb->setShaderResources(nullptr, 1, &offset);
    } else {
        cb->setShaderResources();
    }
    dispatchCounted(cb, int(groups[0]), int(groups[1]), int(groups[2]));
    countDispatch();
    if (!pass.readback.isEmpty()) {
        // ABI 42 (N5.6): the check's results read once, in the batch that ends its compute pass (after the dispatch's
        // write); QRhi completes it at a later frame and reportCheck takes it at a later record, never waiting.
        const ModeStorage::Buffer *results = m_storage.buffer(pass.readback);
        if (results && results->buffer && results->bytes <= kMaxCheckReadbackBytes) {
            auto check = std::make_shared<CheckReadback>();
            check->entry = pass.name;
            check->buffer = pass.readback;
            check->bytes = results->bytes;
            CheckReadback *raw = check.get();
            check->result.completed = [raw]() { raw->done.storeRelease(1); };
            QRhiResourceUpdateBatch *read = rhi->nextResourceUpdateBatch();
            readBackBufferCounted(read, results->buffer.get(), 0, results->bytes, &check->result);
            endComputePassCounted(cb, read);
            *open = false;
            // until QRhi completed it
            keepReadbackUntilDone(check, [](const void *p) {
                return static_cast<const CheckReadback *>(p)->done.loadAcquire() != 0;
            });
            m_check = std::move(check);
            countCheckReadback(results->bytes);
            return;
        }
        if (results && results->bytes > kMaxCheckReadbackBytes && !m_checkRefusedNoted) {
            m_checkRefusedNoted = true;       // noted once: the check stays unread, the frame goes on
            qWarning("srpss core: check '%s': its results '%s' are %u bytes, past the %u a check reads back",
                     pass.name.constData(), pass.readback.constData(), results->bytes, kMaxCheckReadbackBytes);
        }
    }
    if (!computeSinglePass()) {
        endComputePassCounted(cb);
        *open = false;
    }
}

bool ModeContent::build(QRhi *rhi, ColorTarget &target, bool withPasses, QString *error)
{
    const ModeProgram &program = m_source->drawnProgram();
    if (!program.valid()) {
        *error = QStringLiteral("the mode has no program");
        return false;
    }
    // ABI 33 (N5.4): a self-mipped target's chain is the core's box kernel, a compute pass a level: refused, with the
    // reason, where the device has no compute (never assumed).
    for (const TargetDeclaration &declared : program.targets) {
        bool chain = false;
        for (const TargetAttachment &a : declared.colour)
            chain = chain || a.mipsRead;
        if (declared.selfMips && chain && !rhi->isFeatureSupported(QRhi::Compute)) {
            *error = QStringLiteral("target '%1': a sampler reads its levels, whose chain is a compute kernel, and this "
                                    "device does not report QRhi::Compute").arg(QString::fromLatin1(declared.name));
            return false;
        }
    }
    // Audit 4 L4: D15 point 3's and 6's device limits, refused with the reason (none is reached on this machine's
    // devices): a block within the device's uniform range, an indirect draw only where QRhi reports DrawIndirect.
    const int uniformRange = rhi->resourceLimit(QRhi::MaxUniformBufferRange);
    for (const ModePass &pass : program.passes) {
        if (pass.block.valid() && uniformRange > 0 && pass.block.size() > uniformRange) {
            *error = QStringLiteral("pass '%1': its block of %2 bytes is past this device's uniform range of %3 bytes")
                         .arg(QString::fromLatin1(pass.name)).arg(pass.block.size()).arg(uniformRange);
            return false;
        }
        if (!pass.indirect.isEmpty() && !drawIndirectAvailable(rhi)) {   // ABI 41: less the harness control
            *error = QStringLiteral("pass '%1' draws from the indirect stream '%2', and this device does not report "
                                    "QRhi::DrawIndirect").arg(QString::fromLatin1(pass.name),
                                                              QString::fromLatin1(pass.indirect));
            return false;
        }
        // ABI 33 (N5.4): a linear sampler over a storage image only where this device filters its format linearly
        // (Vulkan guarantees no linear filtering of 32-bit floats: Waveform's RGBA32F world field and floor give). The
        // program is refused with the reason, never drawn with an undefined filter.
        for (const PassSampler &s : pass.samplers) {
            const StorageImageDeclaration *image = program.storageImage(s.texture);
            QString why;
            if (image && s.filter == SamplerFilter::Linear && !storageImageLinearFilter(rhi, image->format, &why)) {
                *error = QStringLiteral("pass '%1': the sampler '%2' filters the storage image '%3' linearly, and %4")
                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(s.name),
                                  QString::fromLatin1(s.texture), why);
                return false;
            }
            // ABI 83 (N4.h): a comparing sampler is Vulkan's (new work is), and filters its compares only where the
            // device filters a D32F.
            if (s.compare != SamplerCompare::None && rhi->backend() != QRhi::Vulkan)
                why = QStringLiteral("only the core's Vulkan path compares");
            else if (s.compare != SamplerCompare::None && s.filter == SamplerFilter::Linear)
                (void)depthLinearFilter(rhi, &why);
            if (!why.isEmpty()) {
                *error = QStringLiteral("pass '%1': the sampler '%2' compares '%3', and %4")
                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(s.name),
                                  QString::fromLatin1(s.texture), why);
                return false;
            }
            // ABI 48 (N5.5): likewise an item texture's front of 32-bit floats (Neon Lake's RGBA32F and R32F
            // heightfield, a field's R32F output).
            const QString refusal = itemTextureFilterRefusal(rhi, pass, s);
            if (!refusal.isEmpty()) {
                *error = refusal;
                return false;
            }
        }
        if (pass.compute) {
            // Checkpoint audit 5 L3: the pack's reflected local size within the device's group limits (QRhi checks
            // neither; a pipeline past them fails to create, or is undefined on the device).
            const int sides[3] = { rhi->resourceLimit(QRhi::MaxThreadGroupX), rhi->resourceLimit(QRhi::MaxThreadGroupY),
                                   rhi->resourceLimit(QRhi::MaxThreadGroupZ) };
            const int threads = rhi->resourceLimit(QRhi::MaxThreadsPerThreadGroup);
            const quint64 invocations = quint64(pass.localSize[0]) * pass.localSize[1] * pass.localSize[2];
            bool fits = threads <= 0 || invocations <= quint64(threads);
            for (int a = 0; a < 3; ++a)
                fits = fits && (sides[a] <= 0 || pass.localSize[a] <= quint32(sides[a]));
            if (!fits) {
                *error = QStringLiteral("compute entry '%1': its local size %2x%3x%4 is past this device's thread group "
                                        "(%5x%6x%7, %8 threads)").arg(QString::fromLatin1(pass.name))
                             .arg(pass.localSize[0]).arg(pass.localSize[1]).arg(pass.localSize[2])
                             .arg(sides[0]).arg(sides[1]).arg(sides[2]).arg(threads);
                return false;
            }
        }
    }
    const QShader vs = shaderFrom(mode_vert_qsb, mode_vert_qsb_size); // the full-target triangle with both quads' uv
    // The same triangle with its output named vUv, for a fragment that reads vUv: Qt's OpenGL backend matches the
    // stages' varyings by name (it warned "Vertex output name 'v_uv' does not match fragment input 'vUv'" for each).
    const QShader vsUp = shaderFrom(mode_up_vert_qsb, mode_up_vert_qsb_size);
    const auto vertexFor = [&vs, &vsUp](PassUv uv) -> const QShader & { return uv == PassUv::Up ? vsUp : vs; };
    const QShader clear = shaderFrom(clear_frag_qsb, clear_frag_qsb_size);
    const QShader capture = shaderFrom(scene_capture_frag_qsb, scene_capture_frag_qsb_size); // N3.1
    const QShader captureColour = shaderFrom(scene_capture_colour_frag_qsb, scene_capture_colour_frag_qsb_size);
    const QShader nearestShader = shaderFrom(scene_nearest_frag_qsb, scene_nearest_frag_qsb_size); // D14 point 10
    if (!vs.isValid() || !vsUp.isValid() || !clear.isValid() || !capture.isValid() || !captureColour.isValid()
        || !nearestShader.isValid()) {
        *error = QStringLiteral("the core's triangle, clear, capture or nearest resolve shader does not load");
        return false;
    }
    auto res = std::make_unique<Resources>();
    res->rhi = rhi;
    res->pass = target.renderPass.get();
    res->generation = program.generation;
    res->passesBuilt = withPasses;
    res->textureObjects = m_textureObjects;
    res->sceneLayout = m_targets.layoutGeneration();
    res->scissorEnabled = sceneScissorEnabled();
    int objects = 0;
    QString reason;                           // a specific refusal (N3.1), else the generic failure below
    // ABI 53 (step 6, N3.6 Lifetime): every pipeline below but the surface's clear is configured here and its create
    // queued as a warm-up unit (warmStep runs them at the next records, none of which draws), counted as an object now
    // (released with the build either way). The surface's clear is created here: a record that draws nothing uses it.
    dropPrimes();                             // ABI 59: a previous build's (its units name objects gone)
    m_warmUnits.clear();
    m_warmNext = 0;
    // Audit M2: the warm reading is this build's own (a Stale rebuild's too); the lifetime totals stay.
    ++m_warm.builds;
    m_warm.buildUnits = 0;
    m_warm.records = 0;
    m_warm.created = 0;
    m_warm.createNs = 0;
    m_warm.maxCreateNs = 0;
    m_warm.fast = 0;
    m_warm.primed = 0;                        // ABI 59
    m_warm.primeNs = 0;
    m_warm.primeWaits = 0;
    m_warm.primeFallbacks = 0;
    m_warm.primeSkipped = 0;
    const auto queued = [this](auto *pipeline, const QString &what) {
        WarmUnit unit;
        if constexpr (std::is_same_v<std::remove_pointer_t<decltype(pipeline)>, QRhiComputePipeline>)
            unit.compute = pipeline;
        else
            unit.graphics = pipeline;
        unit.what = what;
        m_warmUnits.push_back(unit);
        return true;
    };
    // Counted as each is created, so a failure part-way releases (and uncounts) exactly what exists.
    auto created = [&objects](bool ok) {
        objects += ok ? 1 : 0;
        return ok;
    };
    const auto finish = [&](bool ok) {
        res->objects = objects;
        g_liveContentObjects.fetchAndAddRelaxed(objects);
        m_res = std::move(res);
        if (!ok) {
            *error = reason.isEmpty()
                ? QStringLiteral("the mode's buffers, samplers, bindings or pipelines could not be created")
                : reason;
        }
        return ok;
    };
    // Static: uploaded again when the card or the target moves its numbers (M6), never per frame at rest.
    res->vertices.reset(rhi->newBuffer(QRhiBuffer::Static, QRhiBuffer::VertexBuffer, sizeof(res->triangle)));
    res->vertices->setName(QByteArrayLiteral("srpss core mode vertices"));
    bool ok = created(res->vertices->create());
    // N3.2 (D15 point 3): the block arena's plan (every block a content draws with, at ubufAligned offsets), then the
    // streams and the arena, made here and never per frame.
    res->meshObjects = m_meshes.objects();
    res->targetClearCount = m_targets.count();
    res->passCount = withPasses ? int(program.passes.size()) : 0;
    {
        QList<quint32> sizes;
        sizes.append(sizeof(ConventionsBlock));
        for (int t = 0; t < res->targetClearCount; ++t) {
            sizes.append(kClearBlockBytes);
            const SceneTargets::Target *scene = m_targets.target(t);
            for (int s = 0; s < kNearestSlots; ++s) {
                if (scene && scene->nearestActive(s))
                    sizes.append(kNearestBlockBytes);
            }
        }
        for (int i = 0; i < res->passCount; ++i) {
            const ModePass &pass = program.passes.at(i);
            const int copies = pass.capture ? 1 : !pass.block.valid() ? 0 : pass.batched() ? batchCapacity(pass) : 1;
            const quint32 size = pass.capture ? kCaptureBlockBytes : quint32(qMax(0, pass.block.size()));
            for (int c = 0; c < copies; ++c)
                sizes.append(size);
            res->passes[i].copies = copies;
        }
        const ArenaLayout plan = arenaLayout(sizes, rhi->ubufAlignment());
        int k = 0;
        res->conventionsOffset = plan.offsets.at(k++);
        for (int t = 0; t < res->targetClearCount; ++t) {
            res->targetClears[t].offset = plan.offsets.at(k++);
            const SceneTargets::Target *scene = m_targets.target(t);
            for (int s = 0; s < kNearestSlots; ++s) {
                if (scene && scene->nearestActive(s))
                    res->nearest[t][s].offset = plan.offsets.at(k++);
            }
        }
        bool batchedForm3 = false;
        for (int i = 0; i < res->passCount; ++i) {
            Resources::Pass &pass = res->passes[i];
            if (pass.copies > 0)
                pass.blockOffset = plan.offsets.at(k);
            pass.blockStride = pass.copies > 1 ? plan.offsets.at(k + 1) - plan.offsets.at(k) : 0u;
            k += pass.copies;
            const ModePass &declared = program.passes.at(i);
            batchedForm3 = batchedForm3
                || (declared.batched() && declared.vertexDrawParameters.isValid() && drawParametersAvailable(rhi));
        }
        const quint32 batchBytes = batchedForm3 ? quint32(res->passCount) * kMaxBatches * kIndirectCommandBytes : 0u;
        // Audit 4 H1: the streams hold the schema they are built from (their fields point into it).
        ok = ok && m_streams.build(rhi, program.streams,
                                   m_source->drawnStill() ? QSharedPointer<const RuntimeSchema>()
                                                          : m_source->drawnSchemaShared(),
                                   plan.size, batchBytes, &reason);
        m_arena = QByteArray(qsizetype(plan.size), '\0');
        m_batchShadow = QByteArray(qsizetype(batchBytes), '\0');
        m_meshBuffersNoted = ~quint64(0);
    }
    res->clearBindings.reset(rhi->newShaderResourceBindings());
    res->clearBindings->setName(QByteArrayLiteral("srpss core mode clear bindings"));
    ok = ok && created(res->clearBindings->create());
    // One vertex buffer; each pipeline reads the position and the uv its fragment names (v_uv, or vUv).
    const auto layout = [](PassUv uv) {
        QRhiVertexInputLayout input;
        input.setBindings({ { quint32(kVertexFloats * sizeof(float)) } });
        input.setAttributes({ { 0, 0, QRhiVertexInputAttribute::Float2, 0 },
                              { 0, 1, QRhiVertexInputAttribute::Float2,
                                uv == PassUv::Up ? kUvUpOffset : kUvDownOffset } });
        return input;
    };
    res->clearPipeline.reset(doorGraphicsPipeline(rhi));
    res->clearPipeline->setFlags(QRhiGraphicsPipeline::UsesScissor);
    res->clearPipeline->setName(QByteArrayLiteral("srpss core mode clear"));
    res->clearPipeline->setTargetBlends({ QRhiGraphicsPipeline::TargetBlend() });
    res->clearPipeline->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, clear } });
    res->clearPipeline->setVertexInputLayout(layout(PassUv::Down));
    res->clearPipeline->setCullMode(QRhiGraphicsPipeline::None);
    res->clearPipeline->setShaderResourceBindings(res->clearBindings.get());
    res->clearPipeline->setRenderPassDescriptor(res->pass);
    ok = ok && created(createPipeline(res->clearPipeline.get()));
    // N3.1: each scene target's clearing draw (every attachment to its clear value, the depth to the far plane).
    res->targetClearCount = m_targets.count();
    for (int t = 0; ok && t < res->targetClearCount; ++t) {
        const SceneTargets::Target *scene = m_targets.target(t);
        if (scene && scene->dormant)
            continue;                         // N3.4: a transparency target not admitted holds nothing to clear
        if (scene && scene->decl.depthOnly())
            continue;                         // ABI 83: cleared at its first run's begin, never by a draw
        Resources::TargetClear &c = res->targetClears[t];
        const int attachments = int(scene->decl.colour.size());
        const QShader shader = sceneClearShader(attachments);
        if (!scene->ready() || !shader.isValid()) {
            ok = false;
            reason = QStringLiteral("scene target '%1' is not allocated, or its clear shader does not load")
                         .arg(QString::fromLatin1(scene->decl.name));
            break;
        }
        const QByteArray label = QByteArrayLiteral("srpss core scene target clear ") + scene->decl.name;
        c.bindings.reset(rhi->newShaderResourceBindings());
        c.bindings->setName(label + QByteArrayLiteral(" bindings"));
        // N3.2: its clear values in the arena (D15 point 3).
        c.bindings->setBindings({ QRhiShaderResourceBinding::uniformBufferWithDynamicOffset(
            0, QRhiShaderResourceBinding::FragmentStage, m_streams.arena(), kClearBlockBytes) });
        ok = ok && created(c.bindings->create());
        QList<QRhiGraphicsPipeline::TargetBlend> blends;
        for (int a = 0; a < attachments; ++a) {
            QRhiGraphicsPipeline::TargetBlend b; // blending off, every channel written
            if (scene->decl.colour.at(a).borrowed)
                b.colorWrite = QRhiGraphicsPipeline::ColorMask(); // N3.4: the owner's, never cleared by the borrower
            blends.append(b);
        }
        c.pipeline.reset(doorGraphicsPipeline(rhi));
        c.pipeline->setFlags(QRhiGraphicsPipeline::UsesScissor);
        c.pipeline->setName(label);
        c.pipeline->setTargetBlends(blends.cbegin(), blends.cend());
        if (scene->decl.depth && !scene->decl.transparency()) { // N3.4: the owner's depth is never cleared by it
            c.pipeline->setDepthTest(true);
            c.pipeline->setDepthOp(QRhiGraphicsPipeline::Always);
            c.pipeline->setDepthWrite(true);
        }
        c.pipeline->setSampleCount(scene->samples);
        c.pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, shader } });
        c.pipeline->setVertexInputLayout(layout(PassUv::Down));
        c.pipeline->setCullMode(QRhiGraphicsPipeline::None);
        c.pipeline->setShaderResourceBindings(c.bindings.get());
        c.pipeline->setRenderPassDescriptor(scene->renderPass.get());
        ok = ok && created(queued(c.pipeline.get(), QStringLiteral("scene target '%1': its clear pipeline could not be "
                                                                   "created").arg(QString::fromLatin1(scene->decl.name))));
        // D14 point 10: the target's nearest resolves (one R32F output, blending off, one sample).
        for (int s = 0; ok && s < kNearestSlots; ++s) {
            if (!scene->nearestActive(s))
                continue;
            if (!scene->nearestRenderPass[s]) {
                ok = false;
                reason = QStringLiteral("scene target '%1': a nearest resolve has no render target")
                             .arg(QString::fromLatin1(scene->decl.name));
                break;
            }
            Resources::NearestResolve &n = res->nearest[t][s];
            const QByteArray nearestLabel = QByteArrayLiteral("srpss core scene target nearest ") + scene->decl.name;
            n.sampler.reset(rhi->newSampler(QRhiSampler::Nearest, QRhiSampler::Nearest, QRhiSampler::None,
                                            QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
            n.sampler->setName(nearestLabel + QByteArrayLiteral(" sampler"));
            ok = ok && created(n.sampler->create());
            QList<QRhiShaderResourceBinding> bindings;
            ok = ok && nearestBindings(*res, t, s, &bindings);
            n.bindings.reset(rhi->newShaderResourceBindings());
            n.bindings->setName(nearestLabel + QByteArrayLiteral(" bindings"));
            n.bindings->setBindings(bindings.cbegin(), bindings.cend());
            ok = ok && created(n.bindings->create());
            n.pipeline.reset(doorGraphicsPipeline(rhi));
            n.pipeline->setFlags(QRhiGraphicsPipeline::UsesScissor);
            n.pipeline->setName(nearestLabel);
            n.pipeline->setTargetBlends({ QRhiGraphicsPipeline::TargetBlend() });
            n.pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vs },
                                          { QRhiShaderStage::Fragment, nearestShader } });
            n.pipeline->setVertexInputLayout(layout(PassUv::Down));
            n.pipeline->setCullMode(QRhiGraphicsPipeline::None);
            n.pipeline->setShaderResourceBindings(n.bindings.get());
            n.pipeline->setRenderPassDescriptor(scene->nearestRenderPass[s].get());
            ok = ok && created(queued(n.pipeline.get(), QStringLiteral("scene target '%1': a nearest resolve's pipeline "
                                                                       "could not be created")
                                                            .arg(QString::fromLatin1(scene->decl.name))));
        }
    }
    for (int i = 0; ok && i < res->passCount; ++i) {
        const ModePass &pass = program.passes.at(i);
        Resources::Pass &p = res->passes[i];
        const QByteArray label = QByteArrayLiteral("srpss core mode pass ") + pass.name;
        if (pass.stepOfItsOwn())
            continue;                         // N3.4: a bloom or defocus step's objects are the stages' (below)
        // N3.4 (D17 point 3): a pass on a transparency target the device gate did not admit draws its sorted pack into
        // the owner (choice D); its resolve step draws nothing.
        const int drawnInto = effectiveTarget(i);
        const bool fallback = drawnInto != pass.target;
        const SceneTargets::Target *scene = drawnInto >= 0 ? m_targets.target(drawnInto) : nullptr;
        if (drawnInto >= 0 && (!scene || !scene->ready() || scene->dormant)) {
            ok = false;
            reason = QStringLiteral("pass '%1': its scene target is not allocated").arg(QString::fromLatin1(pass.name));
            break;
        }
        if (pass.stage == StageKind::TransparencyResolve) {
            const SceneTargets::Target *source = m_targets.target(pass.stageSource);
            if (!source || source->dormant)
                continue;                     // the sorted fallback: nothing to resolve
            // D17 point 2: the core's resolve over the owner's render pass, per sample when multisampled (choice C;
            // the gate admitted per-sample shading), colour 0 premultiplied over and the owner's others masked.
            const QShader resolveShader = transparencyResolveShader(source->samples > 1, transparencyFirstSample());
            if (!resolveShader.isValid()) {
                ok = false;
                reason = QStringLiteral("resolve step '%1': the core's resolve shader does not load")
                             .arg(QString::fromLatin1(pass.name));
                break;
            }
            p.samplerCount = 1;
            p.samplers[0].reset(rhi->newSampler(QRhiSampler::Nearest, QRhiSampler::Nearest, QRhiSampler::None,
                                                QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
            p.samplers[0]->setName(label + QByteArrayLiteral(" sampler"));
            ok = ok && created(p.samplers[0]->create());
            QList<QRhiShaderResourceBinding> bindings;
            ok = ok && passBindings(*res, i, &bindings);
            p.bindings.reset(rhi->newShaderResourceBindings());
            p.bindings->setName(label + QByteArrayLiteral(" bindings"));
            p.bindings->setBindings(bindings.cbegin(), bindings.cend());
            ok = ok && created(p.bindings->create());
            QList<QRhiGraphicsPipeline::TargetBlend> blends;
            for (const PassOutput &output : pass.outputs)
                blends.append(outputBlend(output));
            p.pipeline.reset(doorGraphicsPipeline(rhi));
            if (res->scissorEnabled)
                p.pipeline->setFlags(QRhiGraphicsPipeline::UsesScissor);
            p.pipeline->setName(label);
            p.pipeline->setTargetBlends(blends.cbegin(), blends.cend());
            p.pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, resolveShader } });
            p.pipeline->setVertexInputLayout(layout(PassUv::Down));
            p.pipeline->setCullMode(QRhiGraphicsPipeline::None);
            p.pipeline->setSampleCount(scene->samples);
            p.pipeline->setShaderResourceBindings(p.bindings.get());
            p.pipeline->setRenderPassDescriptor(scene->renderPass.get());
            ok = ok && created(queued(p.pipeline.get(), QStringLiteral("resolve step '%1': its pipeline could not be "
                                                                       "created").arg(QString::fromLatin1(pass.name))));
            continue;
        }
        if (pass.capture) {
            // N3.1: the capture (D14 point 5): its block, a nearest sampler for both sources, its pipeline over the
            // capture's render pass (its colour, and its depth while a pass reads it; blending off, one sample).
            p.samplerCount = 1;
            p.samplers[0].reset(rhi->newSampler(QRhiSampler::Nearest, QRhiSampler::Nearest, QRhiSampler::None,
                                                QRhiSampler::ClampToEdge, QRhiSampler::ClampToEdge));
            p.samplers[0]->setName(label + QByteArrayLiteral(" sampler"));
            ok = ok && created(p.samplers[0]->create());
            QList<QRhiShaderResourceBinding> bindings;
            ok = ok && passBindings(*res, i, &bindings);
            p.bindings.reset(rhi->newShaderResourceBindings());
            p.bindings->setName(label + QByteArrayLiteral(" bindings"));
            p.bindings->setBindings(bindings.cbegin(), bindings.cend());
            ok = ok && created(p.bindings->create());
            p.pipeline.reset(doorGraphicsPipeline(rhi));
            p.pipeline->setFlags(QRhiGraphicsPipeline::UsesScissor);
            p.pipeline->setName(label);
            const bool withDepth = scene->decl.captureDepthRead;
            const QList<QRhiGraphicsPipeline::TargetBlend> blends(withDepth ? 2 : 1, QRhiGraphicsPipeline::TargetBlend());
            p.pipeline->setTargetBlends(blends.cbegin(), blends.cend());
            p.pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vs },
                                          { QRhiShaderStage::Fragment, withDepth ? capture : captureColour } });
            p.pipeline->setVertexInputLayout(layout(PassUv::Down));
            p.pipeline->setCullMode(QRhiGraphicsPipeline::None);
            p.pipeline->setShaderResourceBindings(p.bindings.get());
            p.pipeline->setRenderPassDescriptor(scene->captureRenderPass.get());
            ok = ok && created(queued(p.pipeline.get(), QStringLiteral("capture '%1': its pipeline could not be "
                                                                       "created").arg(QString::fromLatin1(pass.name))));
            continue;
        }
        if (pass.compute) {
            // N3.3 (D16): a compute entry: its samplers, its bindings (its block, its resources by access), its pipeline.
            if (!rhi->isFeatureSupported(QRhi::Compute)) {
                ok = false;
                reason = QStringLiteral("compute entry '%1': this device does not report QRhi::Compute (D16 point 6: the "
                                        "program is refused, never assumed)").arg(QString::fromLatin1(pass.name));
                break;
            }
            for (const ComputeBinding &b : pass.computeBindings) {
                const ModeMeshes::Gpu *mesh = b.kind == ComputeResource::Mesh ? m_meshes.find(b.resource) : nullptr;
                if (b.kind == ComputeResource::Mesh && (!mesh || !mesh->storage)) {
                    ok = false;
                    reason = QStringLiteral("compute entry '%1' reads the mesh '%2', which is not held with \"storage\": "
                                            "true").arg(QString::fromLatin1(pass.name), QString::fromLatin1(b.resource));
                }
            }
            if (!ok)
                break;
            p.samplerCount = int(pass.samplers.size());
            for (int s = 0; ok && s < p.samplerCount; ++s) {
                const PassSampler &declared = pass.samplers.at(s);
                p.samplers[s].reset(rhi->newSampler(rhiFilter(declared.filter), rhiFilter(declared.filter),
                                                    rhiMipFilter(declared.mips), rhiWrap(declared.wrap),
                                                    rhiWrap(declared.wrap), rhiWrap(declared.wrap)));
                p.samplers[s]->setName(label + QByteArrayLiteral(" sampler ") + declared.name);
                applyCompare(p.samplers[s].get(), declared.compare); // ABI 83
                ok = ok && created(p.samplers[s]->create());
            }
            QList<QRhiShaderResourceBinding> bindings;
            ok = ok && passBindings(*res, i, &bindings);
            p.bindings.reset(rhi->newShaderResourceBindings());
            p.bindings->setName(label + QByteArrayLiteral(" bindings"));
            p.bindings->setBindings(bindings.cbegin(), bindings.cend());
            ok = ok && created(p.bindings->create());
            p.computePipeline.reset(doorComputePipeline(rhi));
            p.computePipeline->setName(label);
            p.computePipeline->setShaderStage({ QRhiShaderStage::Compute, pass.computeShader });
            p.computePipeline->setShaderResourceBindings(p.bindings.get());
            ok = ok && created(queued(p.computePipeline.get(), QStringLiteral("compute entry '%1': its pipeline could "
                                                                              "not be created")
                                                                   .arg(QString::fromLatin1(pass.name))));
            continue;
        }
        // N3.4 (D17 choice D): the sorted fallback's fragment and outputs on the owner.
        const QShader &fragment = fallback ? pass.sorted : pass.fragment;
        const QList<PassOutput> &outputs = fallback ? pass.sortedOutputs : pass.outputs;
        // N3.1: differing attachment states need independent blending on the device. N3.4 (the latent defect D17
        // fixes): read from the core's own device facts (independentBlend on Vulkan), never QRhi's
        // PerRenderTargetBlending, which Vulkan reports true whatever the device.
        for (int a = 1; ok && a < int(outputs.size()); ++a) {
            QString why;
            if (!sameOutput(outputs.at(0), outputs.at(a)) && !perTargetBlendReal(rhi, &why)) {
                ok = false;
                reason = QStringLiteral("pass '%1' writes its attachments with differing masks or blends, which needs "
                                        "per-attachment blending: %2").arg(QString::fromLatin1(pass.name), why);
            }
        }
        if (!ok)
            break;
        // The samplers (N4.a): each with its declared state (passBindings binds them over their textures). ABI 40
        // (N5.4): the declared wrap on W too, as a compute entry's samplers have it; QRhi's default W is Repeat, so a
        // 3D image (Waveform's fog volume, read at its far and near slices) blended its first and last slices.
        p.samplerCount = int(pass.samplers.size());
        for (int s = 0; ok && s < p.samplerCount; ++s) {
            const PassSampler &declared = pass.samplers.at(s);
            p.samplers[s].reset(rhi->newSampler(rhiFilter(declared.filter), rhiFilter(declared.filter),
                                                rhiMipFilter(declared.mips), rhiWrap(declared.wrap),
                                                rhiWrap(declared.wrap), rhiWrap(declared.wrap)));
            p.samplers[s]->setName(label + QByteArrayLiteral(" sampler ") + declared.name);
            applyCompare(p.samplers[s].get(), declared.compare); // ABI 83
            ok = ok && created(p.samplers[s]->create());
        }
        QList<QRhiShaderResourceBinding> bindings;
        ok = ok && passBindings(*res, i, &bindings); // what it reads is held, whichever way it is drawn
        if (ok && pass.meshShader()) {
            // ABI 86 (N6.7): a pass's mesh form where the device draws one, and then (ABI 95) neither QRhi bindings nor
            // an ordinary pipeline beside it; elsewhere its vertex form (counted, and why said in the state), if it has
            // one.
            QString why;
            if (meshShadersAvailable(rhi, &why)) {
                ok = scene && buildMeshForm(rhi, *res, i, scene->renderPass.get(), scene->samples, &reason);
                continue;
            }
            if (!pass.ownVertex()) {
                ok = false;
                reason = QStringLiteral("pass '%1' is drawn by its mesh stage alone: %2")
                             .arg(QString::fromLatin1(pass.name), why);
                break;
            }
            countMeshVertexForm();
        }
        p.bindings.reset(rhi->newShaderResourceBindings());
        p.bindings->setName(label + QByteArrayLiteral(" bindings"));
        p.bindings->setBindings(bindings.cbegin(), bindings.cend());
        ok = ok && created(p.bindings->create());
        if (ok && pass.ownVertex()) {
            // N3.2 (D15): its own vertex stage, geometry and pipelines.
            int made = 0;
            ok = buildGeometryPass(rhi, *res, i, scene ? scene->renderPass.get() : res->pass, scene ? scene->samples : 1,
                                   &reason, &made, fallback);
            objects += made;
            continue;
        }
        QList<QRhiGraphicsPipeline::TargetBlend> blends;
        for (const PassOutput &output : outputs)
            blends.append(outputBlend(output));
        p.pipeline.reset(doorGraphicsPipeline(rhi));
        p.shadingRate = !fallback && shadingRateAdmitted(rhi, pass, scene ? scene->samples : 1); // ABI 66
        QRhiGraphicsPipeline::Flags flags;
        if (res->scissorEnabled)
            flags |= QRhiGraphicsPipeline::UsesScissor;
        if (p.shadingRate)
            flags |= QRhiGraphicsPipeline::UsesShadingRate;
        p.pipeline->setFlags(flags);
        p.pipeline->setName(label);
        p.pipeline->setTargetBlends(blends.cbegin(), blends.cend());
        p.pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vertexFor(pass.uv) },
                                      { QRhiShaderStage::Fragment, fragment } });
        p.pipeline->setVertexInputLayout(layout(pass.uv));
        p.pipeline->setCullMode(QRhiGraphicsPipeline::None);
        p.pipeline->setShaderResourceBindings(p.bindings.get());
        if (scene) {
            // N3.1: the pass's scene target: its render pass, its samples, its depth state.
            if (pass.depthTest != DepthTest::None) {
                p.pipeline->setDepthTest(true);
                p.pipeline->setDepthOp(rhiCompare(pass.depthTest));
                p.pipeline->setDepthWrite(pass.depthWrite);
                p.pipeline->setDepthBias(pass.depthBias);           // ABI 83
                p.pipeline->setSlopeScaledDepthBias(pass.depthSlopeBias);
            }
            p.pipeline->setSampleCount(scene->samples);
            p.pipeline->setRenderPassDescriptor(scene->renderPass.get());
        } else {
            p.pipeline->setRenderPassDescriptor(res->pass);
        }
        ok = ok && created(queued(p.pipeline.get(), QStringLiteral("pass '%1': its pipeline could not be created")
                                                        .arg(QString::fromLatin1(pass.name))));
    }
    if (ok && withPasses && (!m_bloomSpecs.isEmpty() || !m_defocusSpecs.isEmpty() || !m_environmentSpecs.isEmpty())) {
        // N3.4 (D17 points 4 and 6): the bloom chains' and the defocus steps' pipelines and bindings (the stages' own
        // objects, counted by the stages: PostStages::live); N5.2c: the environments' copies.
        quint32 defocusBlock = 0;
        for (const ModePass &pass : program.passes) {
            if (pass.stage == StageKind::Defocus)
                defocusBlock = quint32(qMax(0, pass.block.size()));
        }
        int made = 0;
        ok = m_post.build(rhi, m_targets, vertexFor(PassUv::Up), layout(PassUv::Up), m_streams.arena(), quint32(sizeof(ConventionsBlock)),
                          defocusBlock, &reason, &made, &m_warmUnits); // ABI 53: their creates queued too
        m_postObjectsSeen = m_post.objectGeneration();
    }
    m_warmPostReleases = m_post.pipelineReleases(); // ABI 53: the stages' objects the queued creates name
    m_warm.buildUnits = qint64(m_warmUnits.size()); // M2
    if (ok)
        queuePrimes(rhi);                     // ABI 59: the units' twins on the job thread, ahead of the records
    return finish(ok);
}

// ------------------------------------------------------------------------------------------------- N3.4 (D17)

int ModeContent::effectiveTarget(int pass) const
{
    const ModePass &p = m_source->drawnProgram().passes.at(pass);
    if (p.target < 0 || p.stage != StageKind::None)
        return p.target;
    const SceneTargets::Target *t = m_targets.target(p.target);
    return t && t->dormant && t->decl.transparency() ? t->decl.owner : p.target;
}

void ModeContent::decideTransparencyGate(QRhi *rhi)
{
    // D17 point 3: decided per QRhi, program and harness control (the device's facts are read once here, never per
    // record); a transparency target not admitted is dormant: its passes draw their sorted pack into the owner.
    const ModeProgram &program = m_source->drawnProgram();
    const quint64 controls = stageControlGeneration();
    const quint64 sampleControls = removedSampleCountsGeneration();
    if (m_gateRhi == rhi && m_gateProgram == program.generation && m_gateControls == controls
        && m_gateSampleControls == sampleControls)
        return;
    const QList<int> samples = supportedSampleCounts(rhi); // canonical owner; only copied at this gate's edge
    quint32 mask = 0;
    QStringList reasons;
    for (int t = 0; t < int(program.targets.size()) && t < kMaxSceneTargets; ++t) {
        const TargetDeclaration &d = program.targets.at(t);
        if (!d.transparency())
            continue;
        const TransparencyGate gate = transparencyGate(rhi, clampSamples(samples, d.samples) > 1);
        if (gate.admitted)
            continue;
        mask |= 1u << t;
        reasons.append(QStringLiteral("%1: %2").arg(QString::fromLatin1(d.name), gate.reason));
        if ((m_dormant & (1u << t)) == 0 || m_gateProgram != program.generation)
            countFallback();                  // noted once per content and gate edge
    }
    m_targets.setDormant(mask, reasons);
    m_dormant = mask;
    m_gateRhi = rhi;
    m_gateProgram = program.generation;
    m_gateControls = controls;
    m_gateSampleControls = sampleControls;
}

int ModeContent::defocusLevel(int pass) const
{
    // The block's u_defocus_level as packed (the record's or the settings'; before a frame, the settings').
    const QList<BlockValues> &blocks = pass < m_blocks.size() ? m_blocks : m_source->drawnSettings();
    const int offset = pass < kMaxModePasses ? m_defocusLevelOffset[pass] : -1;
    if (pass >= blocks.size() || offset < 0 || quint64(offset) + 4 > quint64(blocks.at(pass).bytes().size()))
        return 0;
    qint32 level = 0;
    std::memcpy(&level, blocks.at(pass).bytes().constData() + offset, sizeof(level));
    return level;
}

float ModeContent::defocusRadius(int pass) const
{
    const QList<BlockValues> &blocks = pass < m_blocks.size() ? m_blocks : m_source->drawnSettings();
    const int offset = pass < kMaxModePasses ? m_defocusRadiusOffset[pass] : -1;
    if (pass >= blocks.size() || offset < 0 || quint64(offset) + 4 > quint64(blocks.at(pass).bytes().size()))
        return 0.0f;
    float radius = 0.0f;
    std::memcpy(&radius, blocks.at(pass).bytes().constData() + offset, sizeof(radius));
    return radius;
}

bool ModeContent::syncStages(QRhi *rhi, QString *error)
{
    const ModeProgram &program = m_source->drawnProgram();
    if (m_specsProgram != program.generation) {
        // The program's steps, derived once per program (nothing per record).
        m_bloomSpecs.clear();
        m_defocusSpecs.clear();
        m_environmentSpecs.clear();
        m_stagesDeclared = false;
        for (int i = 0; i < int(program.passes.size()) && i < kMaxModePasses; ++i) {
            const ModePass &pass = program.passes.at(i);
            m_defocusLevelOffset[i] = -1;
            m_defocusRadiusOffset[i] = -1;
            m_stagesDeclared = m_stagesDeclared || pass.stage != StageKind::None;
            if (pass.stage == StageKind::Bloom) {
                BloomSpec spec;
                spec.pass = i;
                spec.name = pass.name;
                spec.source = pass.stageSource;
                spec.attachment = pass.stageAttachment;
                m_bloomSpecs.append(spec);
            } else if (pass.stage == StageKind::Defocus) {
                DefocusSpec spec;
                spec.pass = i;
                spec.near = pass.stageSource;
                spec.onto = pass.target;
                m_defocusSpecs.append(spec);
                const BlockMember *level = pass.block.member(QByteArray(kDefocusLevelMember));
                const BlockMember *radius = pass.block.member(QByteArrayLiteral("u_defocus_radius"));
                m_defocusLevelOffset[i] = level ? level->offset : -1;
                m_defocusRadiusOffset[i] = radius ? radius->offset : -1;
            } else if (pass.stage == StageKind::Environment) { // N5.2c
                EnvironmentSpec spec;
                spec.pass = i;
                spec.name = pass.name;
                spec.source = pass.environmentSource;
                spec.size = pass.environmentSize;
                m_environmentSpecs.append(spec);
            }
        }
        m_environmentPhotos.fill(nullptr, m_environmentSpecs.size()); // sized once per program, written in place
        m_specsProgram = program.generation;
    }
    for (DefocusSpec &spec : m_defocusSpecs)
        spec.level = defocusLevel(spec.pass); // in place: no list made per record
    if (m_bloomSpecs.isEmpty() && m_defocusSpecs.isEmpty() && m_environmentSpecs.isEmpty() && m_post.live() == 0)
        return true;                          // no stage declared, nothing held: no work
    if (!m_post.sync(rhi, m_bloomSpecs, m_defocusSpecs, m_targets, error))
        return false;
    // N5.2c: each environment at its size, over its photograph's front (the item's textures committed this record).
    for (int n = 0; n < int(m_environmentSpecs.size()); ++n) {
        const GpuTexture *photo = front(m_environmentSpecs.at(n).source);
        m_environmentPhotos[n] = photo ? photo->texture.get() : nullptr;
    }
    if (!m_post.syncEnvironments(rhi, m_environmentSpecs, m_environmentPhotos, error))
        return false;
    if (m_post.objectGeneration() != m_postObjectsSeen) {
        m_postObjectsSeen = m_post.objectGeneration();
        ++m_textureObjects;                   // the passes that sample a glow, and the stages' own bindings, made again
    }
    return true;
}

void ModeContent::drawTargetClear(QRhiCommandBuffer *cb, int target)
{
    Resources &r = *m_res;
    g_sceneDrawClears.fetchAndAddRelaxed(1);
    setGraphicsPipelineAdopting(cb, r.targetClears[target].pipeline.get());
    setViewportAndScissor(cb, QRect(QPoint(), m_targets.target(target)->allocation));
    const QRhiCommandBuffer::DynamicOffset clearOffset { 0, r.targetClears[target].offset };
    cb->setShaderResources(nullptr, 1, &clearOffset); // N3.2: the arena
    const QRhiCommandBuffer::VertexInput input(r.vertices.get(), 0);
    cb->setVertexInput(0, 1, &input);
    drawCounted(cb, 3);
}

void ModeContent::recordTargetClear(QRhi *rhi, QRhiCommandBuffer *cb, int target, QRhiResourceUpdateBatch **pending)
{
    const SceneTargets::Target &t = *m_targets.target(target);
    QRhiTexture *textures[kMaxTargetColour];
    const int colours = m_targets.loadedColour(target, textures);
    if (t.clearingTarget && !sceneClearDraw()) {
        primeForClear(rhi, cb, textures, colours);
        beginPassCounted(cb, t.clearingTarget.get(), t.clearingColour, { 1.0f, 0 }, *pending);
        g_scenePassClears.fetchAndAddRelaxed(1);
    } else {
        primeForLoad(rhi, cb, textures, colours);
        beginPassCounted(cb, t.renderTarget.get(), QColor(0, 0, 0, 0), { 1.0f, 0 }, *pending);
        drawTargetClear(cb, target);
    }
    *pending = nullptr;
    endPassCounted(cb);
}

void ModeContent::recordDefocus(QRhi *rhi, QRhiCommandBuffer *cb, int index, QRhiResourceUpdateBatch **pending,
                                bool *cleared, bool readback)
{
    const ModeProgram &program = m_source->drawnProgram();
    const ModePass &pass = program.passes.at(index);
    Resources &r = *m_res;
    SceneTargets::Target *layer = m_targets.target(pass.stageSource);
    SceneTargets::Target *onto = m_targets.target(pass.target);
    if (!defocusRuns(index))
        return;
    if (*pending) {
        resourceUpdateCounted(cb, *pending);  // the record's uploads before the step's own passes
        *pending = nullptr;
    }
    const QRhiCommandBuffer::VertexInput ownInput(r.vertices.get(), quint32(kTriangleFloats * sizeof(float)));
    // D17 choice G: the layer's mips by QRhi's generateMips (Python's glGenerateTextureMipmap), this layer only.
    QRhiResourceUpdateBatch *mips = rhi->nextResourceUpdateBatch();
    generateMipsCounted(mips, layer->colour[0].get());
    generateMipsCounted(mips, layer->colour[1].get());
    countGeneratedMips(2);
    m_post.recordDefocusClip(rhi, cb, index, ownInput, mips, r.passes[index].blockOffset, r.conventionsOffset);
    // The gather's tiles and the sprites' cull, outside the passes (the layer's mips made).
    m_post.recordDefocusCull(cb, index, r.passes[index].blockOffset, defocusRadius(index) >= 0.5f);
    // The onto target's run: loaded and primed as any run (rule C, depth, resolves), then the gather and the sprites.
    QRhiTexture *textures[kMaxTargetColour];
    primeForLoad(rhi, cb, textures, m_targets.loadedColour(pass.target, textures));
    if (onto->depthTexture() && !skipDepthPrime() && primeDepthForLoad(rhi, cb, onto->depthTexture()))
        countDepthPrime();
    const quint32 resolved = resolvesRead(pass.target, index);
    if (!skipResolvePrime())
        countResolvePrimes(primeResolvesForPass(rhi, cb, textures,
                                                m_targets.averageResolves(pass.target, textures, resolved)));
    beginPassCounted(cb, m_targets.targetResolving(rhi, pass.target, resolved), QColor(0, 0, 0, 0), { 1.0f, 0 },
                     nullptr, m_post.defocusPassFlags());
    if (!cleared[pass.target]) {
        drawTargetClear(cb, pass.target);
        cleared[pass.target] = true;
    }
    m_post.recordDefocusOnto(cb, index, ownInput, r.passes[index].blockOffset, r.conventionsOffset,
                             defocusRadius(index) >= 0.5f,
                             contentViewport(rhi->isYUpInFramebuffer(), onto->allocation, onto->content));
    endPassCounted(cb);
    if (!skipReadChain())
        chainShaderReads(rhi, cb);            // the layer read in two stages: QRhi's next barrier keeps one (targets.h)
    recordNearest(cb, pass.target, index, readback); // D14 point 10: what a later pass or the readback reads
}

bool ModeContent::syncTargets(QRhi *rhi, const ColorTarget &target, QString *error)
{
    const QList<TargetDeclaration> &declared = m_source->drawnTargets();
    if (declared.isEmpty() && m_targets.count() == 0)
        return true;                          // nothing declared, nothing held: no work (N2.9's programs)
    decideTransparencyGate(rhi);              // N3.4 (D17 point 3): at its edge only
    bool relayout = false;
    // ABI 28: a surface-sized scene target of a program with a composite step holds Python's SceneTarget content.
    ModeCard sceneCard;
    QSize sceneSize;
    const bool anchored = sceneAnchor(m_source->drawnProgram(), m_source->drawnCard(), target.texture->pixelSize(),
                                      &sceneCard, &sceneSize);
    ModeCard scaledCard;                      // ABI 69: a scaled target's size is the scaled scene's
    QSize scaledSize;
    if (anchored)
        scaledSceneCard(m_source->drawnProgram(), sceneCard, sceneSize, &scaledCard, &scaledSize);
    bool ok = m_targets.sync(rhi, declared, sceneSize, &relayout, error, anchored, scaledSize);
    if (relayout)
        releasePipelines();                   // before the descriptors they were built over go (allocateStep)
    bool done = m_targets.complete();
    const int stepLimit = done ? 0 : sceneAllocationStepLimit(); // harness only; no work at rest
    int steps = 0;
    while (ok && !done && (!stepLimit || steps < stepLimit)) // N3.6 will schedule the product's warm-up units
    {
        ok = m_targets.allocateStep(&done, error);
        ++steps;
    }
    if (!ok) {
        // The content's failure, latched like a build's (the targets go; the frame in the surface stays). The pipelines
        // go before the targets' descriptors (audit 2, L5: allocateStep leaves a failed target's objects to this).
        releasePipelines();
        m_targets.release();
        m_targetObjectsSeen = 0;
        const qint64 failures = m_latch.failed(latchKey(rhi, target), *error);
        m_source->noteFailure(*error, failures);
        m_targets.takeStateChange();
        m_source->noteTargets(m_targets.state(rhi));
        return false;
    }
    if (!done) {
        // A harness record stopped between attachment allocations. Never build a pipeline over partial targets.
        if (m_targets.takeStateChange())
            m_source->noteTargets(m_targets.state(rhi));
        *error = QStringLiteral("harness: scene target allocation paused between steps");
        return false;
    }
    if (m_targets.objectGeneration() != m_targetObjectsSeen) {
        m_targetObjectsSeen = m_targets.objectGeneration();
        ++m_textureObjects;                   // the passes that sample a target: their bindings made again
    }
    // N3.4 (D17 points 4 and 6): the bloom chains and the defocus steps' read levels at the targets' sizes. A failure is
    // the content's, latched as the targets' is (the pipelines go before the stages' objects).
    if (!syncStages(rhi, error)) {
        releasePipelines();
        m_post.release();
        m_postObjectsSeen = 0;
        const qint64 failures = m_latch.failed(latchKey(rhi, target), *error);
        m_source->noteFailure(*error, failures);
        return false;
    }
    return true;
}

void ModeContent::recordNearest(QRhiCommandBuffer *cb, int target, int last, bool readback)
{
    const SceneTargets::Target &t = *m_targets.target(target);
    if (t.samples <= 1)
        return;
    const ModeProgram &program = m_source->drawnProgram();
    Resources &r = *m_res;
    // The slots a pass before the target's next run reads (the next run's resolve serves the passes after it): a
    // capture of this target (its depth), a sampler naming the depth or a nearest attachment; after the target's last
    // run, every slot in use when the harness reads the targets back.
    bool needed[kNearestSlots] = {};
    bool laterRun = false;
    for (int j = last + 1; j < r.passCount; ++j) {
        const ModePass &later = program.passes.at(j);
        if (later.target == target && !later.capture) {
            laterRun = true;
            break;
        }
        if (later.capture && later.target == target && t.decl.captureDepthRead)
            needed[kNearestDepthSlot] = true;
        for (const PassSampler &s : later.samplers) {
            // Views, not copies: this runs every record (audit 2, M5).
            const QByteArrayView texture(s.texture);
            const qsizetype dot = texture.indexOf('.');
            if (dot <= 0 || texture.first(dot) != QByteArrayView(t.decl.name))
                continue;
            const QByteArrayView attachment = texture.sliced(dot + 1);
            if (attachment == QByteArrayView("depth"))
                needed[kNearestDepthSlot] = true;
            for (int c = 0; c < int(t.decl.colour.size()) && c < kMaxTargetColour; ++c) {
                if (attachment == QByteArrayView(t.decl.colour.at(c).name))
                    needed[c] = true;
            }
        }
    }
    const QRect whole(QPoint(), t.allocation);
    const QRhiCommandBuffer::VertexInput input(r.vertices.get(), 0);
    for (int s = 0; s < kNearestSlots; ++s) {
        const Resources::NearestResolve &n = r.nearest[target][s];
        if (!n.pipeline || !t.nearestTarget[s] || !(needed[s] || (readback && !laterRun)))
            continue;
        beginPassCounted(cb, t.nearestTarget[s].get(), QColor(255, 0, 0, 255), { 1.0f, 0 });
        adoptMultisampleSamplerState(n.pipeline->rhi(), n.bindings.get()); // the multisampled source: OpenGL only
        setGraphicsPipelineAdopting(cb, n.pipeline.get());
        setViewportAndScissor(cb, whole);
        const QRhiCommandBuffer::DynamicOffset offsets[2] = { { 0, n.offset }, { kConventionsBinding, r.conventionsOffset } };
        cb->setShaderResources(nullptr, 2, offsets); // N3.2: the arena
        cb->setVertexInput(0, 1, &input);
        drawCounted(cb, 3);
        endPassCounted(cb);
        countNearestResolve();
    }
}

void ModeContent::recordPasses(QRhi *rhi, QRhiCommandBuffer *cb, ColorTarget &target, QRhiResourceUpdateBatch *updates,
                               bool draw, bool readback)
{
    Resources &r = *m_res;
    const ModeProgram &program = m_source->drawnProgram();
    const QSize size = target.texture->pixelSize();
    const QRect surfaceViewport(QPoint(), size);
    const QRhiCommandBuffer::VertexInput cardInput(r.vertices.get(), 0);
    const QRhiCommandBuffer::VertexInput ownInput(r.vertices.get(), quint32(kTriangleFloats * sizeof(float)));
    const QRhiCommandBuffer::VertexInput sceneInput(r.vertices.get(),
                                                    quint32(kSceneTriangle * kTriangleFloats * sizeof(float)));
    const QRhiCommandBuffer::VertexInput scaledInput(r.vertices.get(), // ABI 69: the scaled scene's card
                                                     quint32(kScaledSceneTriangle * kTriangleFloats * sizeof(float)));
    const QRhiCommandBuffer::VertexInput quadInput(r.vertices.get(), quint32(kCardQuadFirstFloat * sizeof(float)));
    const QRhiCommandBuffer::VertexInput cubeInput(r.vertices.get(),          // ABI 42: a cube face's rows up
                                                   quint32(kCubeTriangle * kTriangleFloats * sizeof(float)));
    QRhiResourceUpdateBatch *pending = updates; // the record's uploads, handed to its first pass
    // N5.2h: the record's unit brackets (null unless time_scene_passes) and whether a scene run is timed in parts
    // (time_scene_run_parts), read once per record.
    const GpuUnitBrackets *const brackets = gpuUnitBrackets();
    const bool runParts = brackets && timeSceneRunParts()
        && (rhi->backend() == QRhi::OpenGLES2 || rhi->backend() == QRhi::Vulkan);
    const bool splitRuns = splitSceneRuns();  // harness: every pass a run of its own (gpu_timer.h)
    syncSkippedPasses();
    // ABI 35: the item textures committed with mips this record: their chains before any pass samples them.
    {
        // N5.2h: each unit below is bracketed under the harness's time_scene_passes; the brackets are read once here
        // (null at rest: every scope below is then a null test, and a scene run's are not made at all).
        const GpuUnitScope timed(brackets, rhi, cb, -1, GpuUnitPart::Chains);
        recordTextureChains(rhi, cb, &pending);
    }
    bool surfaceOpened = false;
    // N5.2h, on Vulkan since ABI 96: the surface's first run begins on its clearing render target, whose pass clears the
    // whole texture to the transparent black the clearing draw wrote over the same whole surface (surfaceViewport is the
    // texture), without the draw's fragments: the draw's share of the record (about 0.02 ms per frame at 4K, a fifth of
    // Crossfade's) goes. The control surface_clear_draw keeps the draw.
    QString clearingError;
    QRhiTextureRenderTarget *const clearingTarget
        = surfaceClearDraw() ? nullptr : clearingRenderTarget(rhi, &target, &clearingError);
    if (!clearingError.isEmpty())
        m_reason = clearingError;             // the draw clears instead: nothing is lost but the share
    bool cleared[kMaxSceneTargets] = {};
    // ABI 49 (N5.3): a depth clear met since the target's last run: its next run begins on the depth-clearing target.
    bool depthClearPending[kMaxSceneTargets] = {};
    const int count = draw ? r.passCount : 0;
    bool computeOpen = false;                 // N3.3: a QRhi compute pass left open (the single-pass control only)
    int i = 0;
    while (i < count) {
        const ModePass &pass = program.passes.at(i);
        if (pass.compute) {
            // N3.3 (D16 point 1): at its place in the list, outside any render pass, only with new work.
            {
                const GpuUnitScope timed(brackets, rhi, cb, i, GpuUnitPart::Unit);
                recordCompute(rhi, cb, i, &pending, &computeOpen);
            }
            ++i;
            continue;
        }
        if (computeOpen) {
            endComputePassCounted(cb);
            computeOpen = false;
        }
        if (pass.capture) {
            // N3.1: the capture (D14 point 5): the target's pass ended; its capture's two textures primed for the load
            // (rule C: a later pass or a readback left them elsewhere) and written over the whole allocation.
            const SceneTargets::Target &t = *m_targets.target(pass.target);
            const GpuUnitScope timed(brackets, rhi, cb, i, GpuUnitPart::Unit);
            QRhiTexture *const captured[2] = { t.captureColour.get(), t.captureDepth.get() };
            primeForLoad(rhi, cb, captured, t.captureDepth ? 2 : 1); // no list per capture (audit 2, M5)
            beginPassCounted(cb, t.captureTarget.get(), QColor(0, 0, 0, 0), { 1.0f, 0 }, pending);
            pending = nullptr;
            setGraphicsPipelineAdopting(cb, r.passes[i].pipeline.get());
            setViewportAndScissor(cb, QRect(QPoint(), t.allocation));
            const QRhiCommandBuffer::DynamicOffset captureOffsets[2] = { { 0, r.passes[i].blockOffset },
                                                                         { kConventionsBinding, r.conventionsOffset } };
            cb->setShaderResources(nullptr, 2, captureOffsets); // N3.2: the arena
            cb->setVertexInput(0, 1, &cardInput);
            drawCounted(cb, 3);
            endPassCounted(cb);
            ++i;
            continue;
        }
        if (pass.stage == StageKind::Environment) {
            // N5.2c (N4.j): the photo's mipped copy, its own render pass outside any run, drawn only when the photo's
            // front changed since it was last drawn (once per photo; the record's uploads stay pending otherwise).
            const GpuTexture *photo = front(pass.environmentSource);
            const GpuUnitScope timed(brackets, rhi, cb, i, GpuUnitPart::Unit);
            m_post.recordEnvironment(rhi, cb, i, ownInput, photo ? photo->generation : 0, &pending);
            ++i;
            continue;
        }
        if (pass.stage == StageKind::Bloom) {
            // N3.4 (D17 point 4): the chain, each level a render pass of its own, outside any run; ABI 27: its first
            // downsample from the item's own pixel (bloomTriangle).
            int n = 0;
            while (n < int(m_bloomSpecs.size()) && m_bloomSpecs.at(n).pass != i)
                ++n;
            const QRhiCommandBuffer::VertexInput firstInput(
                r.vertices.get(), n < kMaxBloomStages && n < int(m_bloomSpecs.size())
                                      ? quint32((kFirstBloomTriangle + n) * kTriangleFloats * sizeof(float))
                                      : quint32(kTriangleFloats * sizeof(float)));
            const GpuUnitScope timed(brackets, rhi, cb, i, GpuUnitPart::Unit);
            m_post.recordBloom(rhi, cb, i, ownInput, firstInput, &pending);
            ++i;
            continue;
        }
        if (pass.stage == StageKind::Defocus && m_skippedPasses.test(i)) {
            ++i;                              // harness (skip_scene_passes)
            continue;
        }
        if (pass.stage == StageKind::Defocus && entrySkipped(i)) {
            ++i;                              // ABI 42: no work this record ("when" 0): none of its passes
            continue;
        }
        if (pass.stage == StageKind::Defocus) {
            // N3.4 (D17 point 6): the layer's mips and the clip, then a run on the onto target (gather, sprites).
            const GpuUnitScope timed(brackets, rhi, cb, i, GpuUnitPart::Unit);
            recordDefocus(rhi, cb, i, &pending, cleared, readback);
            ++i;
            continue;
        }
        if (pass.upscale) {
            // ABI 70 (the whole-scene upscale, P2.1): DLSS from the scaled scene into the out, outside any run.
            const GpuUnitScope timed(brackets, rhi, cb, i, GpuUnitPart::Unit);
            if (!cleared[pass.target]) {
                // ABI 96: no pass drew into the out before the step (the parse: one attachment, no depth, so the step
                // writes all of its content). It is cleared all the same, for what lies round the content and for a
                // step that fails.
                recordTargetClear(rhi, cb, pass.target, &pending);
                cleared[pass.target] = true;
            }
            if (pending) {
                resourceUpdateCounted(cb, pending); // the external commands follow what QRhi holds
                pending = nullptr;
            }
            SceneUpscaleFrame frame;
            const SceneTargets::Target *scene = m_targets.target(pass.upscaleColour);
            const SceneTargets::Target *motion = m_targets.target(pass.upscaleMotion);
            const SceneTargets::Target *out = m_targets.target(pass.target);
            if (scene && motion && out) {
                frame.colour = scene->colour[pass.upscaleColourAttachment].get();
                frame.depth = scene->depth.get();
                frame.motion = motion->colour[pass.upscaleMotionAttachment].get();
                frame.out = out->colour[pass.upscaleOutAttachment].get();
            }
            frame.objects = m_targets.objectGeneration();
            frame.render = m_upscaleRender;
            frame.card = m_upscaleCard;
            frame.jitter = m_jitterPixels;
            frame.shift = m_jitterShift;
            frame.quality = pass.upscaleQuality;
            frame.model = pass.upscaleModel;
            frame.method = pass.upscaleMethod;
            if (pass.upscaleCameraPass >= 0 && pass.upscaleCameraPass < int(m_blocks.size())) {
                // ABI 79 (P4): FSR's camera from the named projection as packed this frame (GL-style, or Vulkan-corrected:
                // its row 1 negated, row 2 halved toward row 3), column-major.
                const QByteArray bytes = m_blocks.at(pass.upscaleCameraPass).memberBytes(pass.upscaleCameraMember);
                if (bytes.size() == 64) {
                    float m[16];
                    std::memcpy(m, bytes.constData(), sizeof(m));
                    const bool corrected = m[5] < 0.0f;
                    const float zNear = corrected ? m[14] / m[10] : m[14] / (m[10] - 1.0f);
                    const float zFar = m[14] / (m[10] + 1.0f);
                    if (std::isfinite(zNear) && std::isfinite(zFar) && zNear > 0.0f && zFar > zNear && m[5] != 0.0f) {
                        frame.cameraNear = zNear;
                        frame.cameraFar = zFar;
                        frame.fovY = 2.0f * std::atan(1.0f / std::fabs(m[5]));
                        frame.cameraKnown = true;
                    }
                }
            }
            QString upscaleError;
            if (!m_upscale.record(rhi, cb, frame, m_registry ? m_registry->edges() : 0, &upscaleError))
                m_reason = upscaleError;
            ++i;
            continue;
        }
        if (pass.prefilter) {
            // ABI 42 (N5.6): the cube's levels from what its faces hold now (cube_prefilter.h), outside any run.
            QString prefilterError;
            const GpuUnitScope timed(brackets, rhi, cb, i, GpuUnitPart::Unit);
            if (SceneTargets::Target *cube = m_targets.target(pass.target)) {
                const int deepest = pass.prefilterEvery ? kMaxCubeLevels
                                                        : int(qMin(resolveCount(pass.prefilterDeepest, 0),
                                                                   quint32(kMaxCubeLevels)));
                if (!m_cubePrefilter.record(rhi, cb, *cube, deepest, &pending, &prefilterError))
                    m_reason = prefilterError;
            }
            ++i;
            continue;
        }
        if (pass.depthClear) {
            // ABI 49 (N5.3): no render pass of its own: the target's next run begins on its depth-clearing render target
            // (the depth's load op a clear to 1, its colour loaded). The parse admits a clear only after a pass drew into
            // the target, whose run has begun (and cleared it) even when its "when" skips that pass's draw, so the target
            // is always cleared here; the guard only keeps a clear from ever standing in for that first clear.
            if (pass.target >= 0 && pass.target < kMaxSceneTargets && cleared[pass.target])
                depthClearPending[pass.target] = true;
            ++i;
            continue;
        }
        // N3.4: a run is the passes drawing into one target this record (a dormant transparency target's passes draw
        // into its owner: D17 choice D).
        const int runTarget = effectiveTarget(i);
        int last = i;
        const SceneTargets::Target *const whole = splitRuns && runTarget >= 0 ? m_targets.target(runTarget) : nullptr;
        // Never a persistent target's run (kept or drawn whole) nor a cube face's (every run on one clears it).
        const bool split = splitRuns && !(whole && (whole->decl.persistent || whole->decl.cube));
        // ABI 42: a run on a cube target is one face's passes (each face its own render target, cleared per face).
        while (!split && last + 1 < count && !program.passes.at(last + 1).capture
               && !program.passes.at(last + 1).compute && !program.passes.at(last + 1).stepOfItsOwn() && effectiveTarget(last + 1) == runTarget
               && program.passes.at(last + 1).face == pass.face)
            ++last;
        if (runTarget < 0) {
            const GpuUnitScope timed(brackets, rhi, cb, i, GpuUnitPart::Unit);
            const bool passClears = !surfaceOpened && clearingTarget;
            if (passClears)
                primeColorForClear(rhi, cb, target.texture.get());
            beginPassCounted(cb, passClears ? clearingTarget : target.renderTarget.get(), QColor(0, 0, 0, 0),
                             { 1.0f, 0 }, pending);
            pending = nullptr;
            if (passClears) {
                g_surfacePassClears.fetchAndAddRelaxed(1);
                surfaceOpened = true;
            } else if (!surfaceOpened) {
                setGraphicsPipelineAdopting(cb, r.clearPipeline.get());
                setViewportAndScissor(cb, surfaceViewport);
                cb->setShaderResources();
                cb->setVertexInput(0, 1, &cardInput);
                drawCounted(cb, 3);
                g_surfaceDrawClears.fetchAndAddRelaxed(1);
                surfaceOpened = true;
            }
            for (int k = i; k <= last; ++k) {
                // ABI 32: a mode's own pass reading the Visualizer quad's uv draws over the card's own quad, as the
                // Python renderer draws it (cardQuad); the core's steps, vUv passes and a card-less content keep the
                // full triangle, and so does every pass under the harness control card_triangle.
                const ModePass &drawn = program.passes.at(k);
                const bool quad = m_cardQuad && drawn.uv == PassUv::Down && drawn.stage == StageKind::None
                    && !drawn.ownGeometry() && !cardTriangle();
                drawPass(rhi, cb, k, surfaceViewport, quad ? quadInput : cardInput, surfaceViewport,
                         quad ? quint32(kCardQuadVertices) : 3u); // N3.2
            }
            endPassCounted(cb);
        } else {
            // N3.1: a run on a scene target: its attachments primed for the load (rule C, depth too), its average
            // resolves ordered after their last store (audit 2, H1: defect B's UNDEFINED transition), cleared over the
            // whole allocation at its first run of the record, the passes over its content viewport.
            SceneTargets::Target &t = *m_targets.target(runTarget);
            // A run whose passes all draw nothing (the Bead off, no glass in view) is not opened: it would load and
            // store every sample of the target to leave them as they were (0.1 ms a frame at 4K, the waste audit's
            // finding 6). Its target was cleared by an earlier run, which made its resolves and its levels; the nearest
            // copies a later pass reads are still made here, since that run left them to this one.
            if (cleared[runTarget] && !depthClearPending[runTarget] && !t.decl.persistent && !t.decl.cube) {
                int k = i;
                while (k <= last && drawsNothing(k))
                    ++k;
                if (k > last) {
                    for (k = i; k <= last; ++k)
                        (void)entrySkipped(k); // counted as drawPass counts it
                    countEmptyRun();
                    recordNearest(cb, runTarget, last, readback);
                    i = last + 1;
                    continue;
                }
            }
            // ABI 60 (8.W): a persistent target's run (all its passes: the parse's rule) is kept whole (no begin, no
            // clear, nothing recorded) while the target holds its last drawn run (this build's, at the same
            // allocation generation, which a new allocation or a resize renews, and content size) and its key equals
            // the value that run was drawn at. Otherwise it is drawn whole, so nothing the program cannot see (the
            // core's own reallocation, a rebuild) leaves it empty or stale. By value, not a change flag: a record the
            // render thread never draws (a newer one replaced it) loses no change.
            std::optional<Resources::Held> holds;
            if (quint32 key = 0; t.decl.persistent && persistentKey(t.decl, &key)) {
                const Resources::Held &h = r.held[runTarget];
                const bool held = h.generation != 0 && h.generation == t.generation && h.content == t.content;
                if (held && h.key == key) {
                    countPersistentRun(true);
                    i = last + 1;
                    continue;
                }
                if (h.generation != 0 && !held && h.key == key)
                    countPersistentRun(false); // drawn whole for what it lost, its key unchanged
                holds = Resources::Held { t.generation, t.content, key };
            }
            const quint64 missedBefore = m_drawsMissed;
            // N5.2h: the run's unit (primes, passes, the pass's own resolves at endPass), then its nearest copies and
            // its self mips, each timed apart under time_scene_passes.
            // Under time_scene_run_parts too (gpu_timer.h) the unit is told in parts: its opening, each pass and its
            // end-of-pass resolves, all but the opening bracketed inside the pass. At rest (null brackets) no scope is
            // made.
            // ABI 86 (N6.7): a run that draws a mesh form takes raw commands (ExternalContent below).
            bool meshes = false, others = false;
            for (int k = i; k <= last; ++k) {
                if (!drawsNothing(k))
                    (r.passes[k].mesh ? meshes : others) = true;
            }
            std::optional<GpuUnitScope> timed;
            if (brackets)
                timed.emplace(brackets, rhi, cb, i, runParts ? GpuUnitPart::RunOpen : GpuUnitPart::Unit,
                              !meshes ? GpuUnitCounts::Whole : others ? GpuUnitCounts::None : GpuUnitCounts::MeshDraws);
            QRhiTexture *textures[kMaxTargetColour];
            // ABI 42: a cube's run draws into its face's render target, and every face is cleared at its run (colour to
            // the attachment's clear, depth to 1: probe.py clears both per face).
            const bool cube = t.decl.cube && pass.face >= 0;
            // N5.2h, on Vulkan since ABI 96: a pass-clearable target's first run begins on its clearing render target,
            // whose pass clears every attachment and the depth to what its clearing draw wrote, without the draw's
            // fragments over the whole allocation (per attachment and per sample), and loads nothing. What
            // scenePassClearColour refuses and the control scene_clear_draw keep the draw; a depth-only target has none
            // (ABI 83).
            const bool passClears = !cube && !cleared[runTarget] && t.clearingTarget
                && (t.decl.depthOnly() || !sceneClearDraw());
            // N3.4: a transparency target's borrowed attachments and depth (the owner's) are loaded and primed too. A run
            // that clears them has them ordered after their last store instead, as its resolves (defect B).
            const int colours = m_targets.loadedColour(runTarget, textures);
            if (!passClears)
                primeForLoad(rhi, cb, textures, colours);
            else if (!skipResolvePrime())
                primeForClear(rhi, cb, textures, colours);
            if (!passClears && t.depthTexture() && !skipDepthPrime() && primeDepthForLoad(rhi, cb, t.depthTexture()))
                countDepthPrime();
            // ABI 49 (N5.3): a depth clear before this run (after the first): the depth cleared at the pass's begin.
            const bool depthClears = !passClears && !cube && cleared[runTarget] && depthClearPending[runTarget]
                && t.depthClearTarget;
            depthClearPending[runTarget] = false;
            // ABI 82: the resolves something reads before this target's next run; a run that begins on a render target of
            // its own (a cube's face, a clear at the pass's begin) makes them all.
            const quint32 resolved = cube || passClears || depthClears ? ~0u : resolvesRead(runTarget, last);
            if (!skipResolvePrime())
                countResolvePrimes(primeResolvesForPass(rhi, cb, textures,
                                                        m_targets.averageResolves(runTarget, textures, resolved)));
            // Its depth is not preserved, so QRhi begins the pass from UNDEFINED with no external dependency (defect B,
            // N3.1 audit 2 H1's resolves): on Vulkan an always-recorded barrier orders that transition after the last
            // store (targets.h primeDepthForClear; scene_depth_prime_control is its negative control too).
            if ((depthClears || passClears) && !skipDepthPrime() && primeDepthForClear(rhi, cb, t.depthTexture()))
                countDepthPrime();
            // What the mesh stages of the run read is made ready for them before it (the record's uploads first). A run
            // told in parts takes raw commands too: its brackets.
            QRhiCommandBuffer::BeginPassFlags flags;
            if (runParts || meshes)
                flags |= QRhiCommandBuffer::ExternalContent;
            m_meshReads.clear();
            for (int k = i; k <= last; ++k) {
                if (r.passes[k].mesh && !drawsNothing(k))
                    takeMeshReads(k);
            }
            takeSharedReads(i, last);
            if (!m_meshReads.isEmpty()) {
                if (pending)
                    resourceUpdateCounted(cb, pending);
                pending = nullptr;
                makeMeshReadsReady(rhi, cb, m_meshReads);
            }
            if (passClears)
                beginPassCounted(cb, t.clearingTarget.get(), t.clearingColour, { 1.0f, 0 }, pending, flags);
            else if (depthClears)
                beginPassCounted(cb, t.depthClearTarget.get(), QColor(0, 0, 0, 0), { 1.0f, 0 }, pending, flags);
            else
                beginPassCounted(cb,
                                 cube ? t.faceRenderTarget(pass.face)
                                      : m_targets.targetResolving(rhi, runTarget, resolved),
                                 QColor(0, 0, 0, 0), { 1.0f, 0 }, pending, flags);
            pending = nullptr;
            if (cube) {
                cleared[runTarget] = false;
                countCubeFaceRun();
            }
            if (passClears) {
                cleared[runTarget] = true;
                g_scenePassClears.fetchAndAddRelaxed(1);
            } else if (!cleared[runTarget]) {
                drawTargetClear(cb, runTarget);
                cleared[runTarget] = true;
            }
            const QRect v = contentViewport(rhi->isYUpInFramebuffer(), t.allocation, t.content);
            // Harness only: a full-allocation viewport makes a quad extend into slack independently of clip-volume
            // clipping. The scissor remains the content rect; the product always uses v for both.
            const QRect viewport = sceneOversizeViewport() ? QRect(QPoint(), t.allocation) : v;
            const QRhiCommandBuffer::VertexInput &surfaceInput = t.decl.scaled() ? scaledInput : sceneInput;
            const QRhiCommandBuffer::VertexInput &input = cube ? cubeInput : t.decl.surfaceSized() ? surfaceInput : ownInput;
            const QRect whole(QPoint(), t.allocation);
            // ABI 37 (N4.i): a pass declaring "viewport": "allocation" covers the whole allocation (the trails'
            // edges, as Python draws them); every other pass the content viewport, as before.
            const auto drawRunPass = [&](int k) {
                if (program.passes.at(k).allocationViewport)
                    drawPass(rhi, cb, k, whole, ownInput, whole);
                else
                    drawPass(rhi, cb, k, viewport, input, v); // N3.2
            };
            for (int k = i; k <= last; ++k) {
                // ABI 95: passes in a row that draw their depth first draw it for them all before the first one's
                // colour, so nothing one of them hides of another is shaded.
                const bool rowBegins = drawsDepthFirst(k) && (k == i || !drawsDepthFirst(k - 1));
                for (int d = k; rowBegins && d <= last && drawsDepthFirst(d); ++d) {
                    if (runParts)
                        timed.emplace(brackets, rhi, cb, d, GpuUnitPart::RunDepth);
                    drawMeshForm(rhi, cb, d, true, viewport, v);
                }
                if (runParts)
                    timed.emplace(brackets, rhi, cb, k, GpuUnitPart::RunDraw);
                drawRunPass(k);
            }
            if (runParts)
                timed.emplace(brackets, rhi, cb, i, GpuUnitPart::RunResolve);
            endPassCounted(cb);
            noteMeshReads(m_meshReads);
            // ABI 60: what the persistent target now holds: this run, or nothing when a draw of it was missed (audit).
            if (holds)
                r.held[runTarget] = m_drawsMissed == missedBefore ? *holds : Resources::Held {};
            if (brackets)
                timed.emplace(brackets, rhi, cb, i, GpuUnitPart::Nearest); // the run's unit ends here (N5.2h)
            recordNearest(cb, runTarget, last, readback); // D14 point 10: what a later pass or the readback reads
            if (brackets)
                timed.emplace(brackets, rhi, cb, i, GpuUnitPart::SelfMips);
            // ABI 33 (N5.4): a self-mipped target's chains from what this run drew (the core's box kernel, the text the
            // Python renderer runs after the reflection's passes), before any later pass reads its levels. Its kernel
            // is checked at the build (compute on the device), so a failure here is a binding the driver refused.
            bool chained = true;
            QString chainError;
            m_targets.generateSelfMips(rhi, cb, runTarget, &chained, &chainError);
            if (!chained)
                m_reason = chainError;
        }
        i = last + 1;
    }
    if (computeOpen)
        endComputePassCounted(cb);            // N3.3: the program ended on compute entries
    if (!surfaceOpened) {
        // The surface is cleared once at least (its frame is what the composite shows): by its pass (N5.2h) or by the
        // clearing draw.
        const GpuUnitScope timed(brackets, rhi, cb, -1, GpuUnitPart::LastClear);
        if (clearingTarget)
            primeColorForClear(rhi, cb, target.texture.get());
        beginPassCounted(cb, clearingTarget ? clearingTarget : target.renderTarget.get(), QColor(0, 0, 0, 0),
                         { 1.0f, 0 }, pending);
        if (clearingTarget) {
            g_surfacePassClears.fetchAndAddRelaxed(1);
        } else {
            setGraphicsPipelineAdopting(cb, r.clearPipeline.get());
            setViewportAndScissor(cb, surfaceViewport);
            cb->setShaderResources();
            cb->setVertexInput(0, 1, &cardInput);
            drawCounted(cb, 3);
            g_surfaceDrawClears.fetchAndAddRelaxed(1);
        }
        endPassCounted(cb);
    }
}

// ABI 53: a record's warm-up budget past its first unit: units go on in the same record only while they stay under it
// (a cache's hits, well under a millisecond each), so a cold compile runs one a record.
constexpr qint64 kWarmRecordBudgetNs = 2000000;

// ABI 53 (audit H1): whether a warming record asks for the next one. A still has no next frame; a stream asks only when
// no next frame is coming: this record brought none accepted since the previous record (the stream rests: paused, or a
// rebuild under a held frame), or the frame it holds is not a playing one (a paused publication: none follows it). A
// playing stream publishes every record (each brings a fresh playing frame): it never asks, its cadence is its own.
constexpr bool warmAsksNextRecord(bool still, bool freshFrame, bool playing)
{
    return still || !freshFrame || !playing;
}

ModeContent::Warm ModeContent::warmStep(QRhi *rhi, const ColorTarget &target, bool &all, QString *error)
{
    if (m_warmNext >= m_warmUnits.size())
        return Warm::Idle;                    // at rest: one comparison
    all = all || m_source->diagnosticWarmAll(); // diagnostic flag has no per-record load while the queue rests
    if (m_post.pipelineReleases() != m_warmPostReleases) {
        // A stage's pipelines went under the warming build (its sync made the stage again): the queued creates name
        // objects that are gone, so the build goes and the record makes it again (nothing is latched).
        releasePipelines();
        return Warm::Stale;
    }
    QElapsedTimer spent;
    spent.start();
    // ABI 59: a unit still priming on the job thread holds the record (explicit warm-all creates it in-frame).
    if (!all && primeHolds(m_warmNext))
        return Warm::Waiting;
    ++m_warm.records;                         // M2: a record the build spent warming
    do {
        const WarmUnit &unit = m_warmUnits.at(m_warmNext++);
        QElapsedTimer one;
        one.start();
        const bool ok = unit.create();
        const qint64 ns = one.nsecsElapsed();
        ++m_warm.done;
        if (!ok) {
            // The build's failure, as one in build() is: released and latched for the same key; the frame in the
            // target stays (M4) for the route to fade the card out over.
            *error = unit.what + (unit.mesh ? QStringLiteral(" (%1)").arg(unit.mesh->failure()) : m_post.warmFailureNote());
            releasePipelines();
            const qint64 failures = m_latch.failed(latchKey(rhi, target), *error);
            m_source->noteFailure(*error, failures);
            noteWarm();
            return Warm::Failed;
        }
        ++m_warm.created;                     // the build's (M2)
        m_warm.createNs += ns;
        m_warm.maxCreateNs = qMax(m_warm.maxCreateNs, ns);
        m_warm.fast += ns < kFastPipelineCreateNs ? 1 : 0;
        ++m_warm.totalCreated;                // the content's lifetime
        m_warm.totalCreateNs += ns;
    } while (m_warmNext < m_warmUnits.size() && (all || spent.nsecsElapsed() < kWarmRecordBudgetNs)
             && (all || !primeHolds(m_warmNext)));
    if (m_warmNext >= m_warmUnits.size())
        dropPrimes();                         // ABI 59: every unit created: the batch is spent
    noteWarm();
    return Warm::Ran;
}

// ABI 59: how long the warm step waits on one unit's prime before it creates the unit in-frame (D9's in-frame form).
// ABI 88: only time in which the job thread compiled nothing counts (JobService::idlePrimeNs), so a compile is never
// begun a second time on the render thread because it, or one queued ahead of it, is slow: Concrete Rain's two heaviest
// take 16 s each from cold, and the in-frame form then froze the window for as long again (23 Dec).
constexpr qint64 kPrimeWaitNs = 15000000000;

void ModeContent::queuePrimes(QRhi *rhi)
{
    dropPrimes();
    if (m_warmUnits.isEmpty())
        return;
    const std::shared_ptr<JobService> &service = jobService(rhi);
    if (!service)
        return;                               // OpenGL, a device without a spare queue, or a service that failed
    QList<PipelineRecipe> recipes;
    recipes.reserve(m_warmUnits.size());
    for (const WarmUnit &unit : m_warmUnits)
        recipes.append(unit.mesh      ? unit.mesh->recipe()
                       : unit.compute ? pipelineRecipe(unit.compute)
                                      : pipelineRecipe(unit.graphics));
    auto batch = std::make_shared<PrimeBatch>(std::move(recipes), m_source->notifier(), m_source->primeProgress());
    if (batch->usable() == 0 || !service->submitPrimes(batch))
        return;                               // nothing to prime: every unit is created in-frame as before
    m_prime = std::move(batch);
    m_primeService = service;
    m_primeWaitUnit = -1;
}

void ModeContent::dropPrimes()
{
    if (!m_prime)
        return;
    m_prime->release();                       // nothing pending runs; a unit in flight ends alone, unheard
    if (m_primeService)
        m_primeService->dropPrimes(m_prime);
    m_prime.reset();
    m_primeService.reset();
    m_primeWaitUnit = -1;
}

bool ModeContent::primeHolds(qsizetype unit)
{
    if (!m_prime || unit >= m_prime->size())
        return false;
    const auto counted = [this, unit](PrimeState state) {
        if (state == PrimeState::Primed) {
            ++m_warm.primed;
            m_warm.primeNs += m_prime->primeNs(unit);
        } else {
            ++m_warm.primeSkipped;
        }
        return false;
    };
    PrimeState state = m_prime->state(unit);
    if (primeTerminal(state))
        return counted(state);
    const qint64 now = jobClockNs();
    if (m_primeWaitUnit != unit) {
        m_primeWaitUnit = unit;
        m_primeWaitSinceNs = now;
        ++m_warm.primeWaits;
        noteWarm();                           // an edge per waited unit, never per record
    }
    if (m_primeService->idlePrimeNs(m_primeWaitSinceNs, now) >= kPrimeWaitNs
        && m_prime->claim(unit)) {            // it was still Pending and is never primed now
        ++m_warm.primeFallbacks;
        return false;
    }
    // Named before the last look: the job thread's end of this unit either sees the name (and asks for the next
    // record) or ended before this look (which then sees it).
    m_prime->await(unit);
    state = m_prime->stateAfterAwait(unit);
    return primeTerminal(state) ? counted(state) : true;
}

void ModeContent::noteWarm()
{
    m_warm.pending = qint64(m_warmUnits.size() - m_warmNext);
    m_source->noteWarm(m_warm);
}

bool ModeContent::record(QRhi *rhi, QRhiCommandBuffer *cb, ColorTarget &target, QString *error)
{
    if (!target.isValid()) {
        *error = QStringLiteral("the mode's surface has no target");
        return false;
    }
    // ABI 92: every pipeline this record makes is asked for by the window, under the item's label, and is this content's.
    const PipelineScope asked(PipelineAsker::Window, m_source->label(), this);
    // ABI 98: every way out of here has sent the record's batch, and with it read the images that share it.
    const auto sent = qScopeGuard([this] { m_uploading.clear(); });
    QElapsedTimer recordTimer;                // N3.8: the render thread's cost of a record that changes an image
    recordTimer.start();
    // ABI 53 (H1): whether this record brings a frame the stream accepted since the previous record (a publication).
    const quint64 frameSerial = m_source->frameSerial();
    const bool freshFrame = frameSerial != m_recordedSerial;
    m_recordedSerial = frameSerial;
    QRhiResourceUpdateBatch *updates = rhi->nextResourceUpdateBatch();
    qint64 imageBytes = 0;
    // N4.a, N3.8: each new image once, before the passes that sample it: handed to a job, or uploaded in the frame;
    // the item's textures commit together.
    const QString imageChange = advanceTextures(rhi, updates, &imageBytes);
    // ABI 43 (N5.2g): the field outputs this commit makes in the frame, over their inputs' fronts just switched (the
    // record's uploads go with their first compute pass, so a new batch takes the rest); then the owner's ready edge
    // with every texture the commit switched (the transition's start, D9 point 2), once per committing record.
    recordFieldsInFrame(rhi, cb, &updates);
    if (!updates)
        updates = rhi->nextResourceUpdateBatch();
    if (!m_committed.isEmpty()) {
        m_source->texturesReady(m_committed);
        m_committed.clear();
    }
    reportTextures();
    // N3.2 (D15 point 2): each new mesh once, before the passes that draw it; a mesh the item no longer holds goes.
    m_meshesLost.clear();
    bool quad = false;                        // the built-in quad, made only for a program that draws it
    for (const ModePass &pass : m_source->drawnProgram().passes)
        quad = quad || pass.mesh == kBuiltinQuadMesh || pass.instanceFrom == kBuiltinQuadMesh;
    m_meshes.sync(rhi, updates, m_source->drawnMeshes(),
                  [this](const QByteArray &name) { return m_source->takeMeshImage(name); }, &m_meshesLost, quad);
    // N5.2c (playbook checklist 13): a mesh this content has nothing to upload from (a content made again) is an edge to
    // its owner, once per name newly lost ("mesh:<name>" on the one lost edge), so the owner sends it again and the
    // drawing goes on; never a state the owner polls. Nothing is made at rest (both lists empty).
    if (m_meshesLost != m_meshesLostNoted) {
        QStringList newly;
        for (const QString &name : m_meshesLost) {
            if (!m_meshesLostNoted.contains(name))
                newly.append(QStringLiteral("mesh:") + name);
        }
        m_meshesLostNoted = m_meshesLost;
        if (!newly.isEmpty())
            m_source->texturesLost(newly);
    }
    // N3.3 (D16): the storage at this record, its allocation edge's kernels recorded now (before any pass).
    for (bool &dispatch : m_dispatch)
        dispatch = false;
    if (!syncStorage(rhi, cb, target, error)) {
        resourceUpdateCounted(cb, updates);   // the uploads stand (their images are taken): nothing is lost
        return false;
    }
    // N3.1: the scene targets at this surface's size, made before the pipelines that draw into them.
    if (!syncTargets(rhi, target, error)) {
        resourceUpdateCounted(cb, updates);   // the uploads stand (their images are taken): nothing is lost
        return false;
    }
    // N3.2: every drawn mesh uploaded; ABI 42 (D3): every geometry buffer with a resident key.
    const bool withPasses = texturesReady() && meshesReady() && !m_geometryWaiting;
    if (!ensure(rhi, target, withPasses, error)) {
        resourceUpdateCounted(cb, updates);   // the uploads stand (their images are taken): nothing is lost
        return false;
    }
    // ABI 53 (step 6, N3.6 Lifetime): the build's pipelines are created at the records after it, a record that ran one
    // draws nothing (kept or cleared below). Explicit diagnostic warm-all or target readback finishes the queue in
    // this same record, which may then draw. Diagnostic preparation requests no target-texture readback.
    const bool readbackAsked = m_source->targetReadRequests() != m_targetReadsDone;
    bool warmAll = readbackAsked;
    Warm warm = warmStep(rhi, target, warmAll, error);
    if (warm == Warm::Stale) {
        // The build went under a stage's sync. Ordinary warming defers its fresh units as before; explicit warm-all
        // completes the rebuilt queue here, without another input/frame or a partially prepared draw.
        if (!ensure(rhi, target, withPasses, error)) {
            resourceUpdateCounted(cb, updates); // the uploads stand (their images are taken): nothing is lost
            return false;
        }
        warm = warmAll ? warmStep(rhi, target, warmAll, error) : Warm::Ran;
        if (warm == Warm::Stale) {
            *error = QStringLiteral("diagnostic warm-all pipelines became stale again after their rebuild");
            resourceUpdateCounted(cb, updates);
            return false;
        }
    }
    if (warm == Warm::Failed) {
        resourceUpdateCounted(cb, updates);   // the uploads stand (their images are taken): nothing is lost
        return false;
    }
    // Never drawn with a create still queued; use the same warm-all decision that ran the units in this record.
    const bool warming = m_warmNext < m_warmUnits.size() || (warm == Warm::Ran && !warmAll);
    // M2: the storage, the targets and every pipeline stand. Not at the build: a pipeline the driver refuses fails
    // after it, and each try would begin the count of tries anew.
    if (!warming) {
        m_latch.succeeded();
        // Under a new label those it held before are used too: another preset may draw with this very program.
        if (m_toldLabel != m_source->label()) {
            m_toldLabel = m_source->label();
            pipelinesUsedBy(this, m_toldLabel);
            for (const GpuTexture &gpu : m_textures)
                pipelinesUsed(gpu.fieldPipelines, m_toldLabel); // the job thread's recorder holds those
        }
    }
    const bool draw = m_draw && withPasses && !warming; // packed by keepsTarget for this record
    if (warming && warm != Warm::Waiting
        && warmAsksNextRecord(m_source->drawnStill(), freshFrame, m_source->framePlaying())) {
        // Audit H1: a warming content with no next frame coming asks for the warm-up's next record, one edge per
        // warming record (the coalesced update() a publication makes; its sync records: askWarmRecord). A still has no
        // frames; a stream at rest (paused, a settings edit, a relayout or a device change under a held frame) brought
        // none since the previous record, or its frame is not a playing one. A playing stream's records come with its
        // frames and ask for nothing: the Visualizer's cadence is unchanged. Bounded by the build's units. A still's ask
        // at each warming record is accepted (audit L1): it finishes an admitted build of the drawn layer, never R138's
        // idle repaint-for-warm-up.
        m_source->askWarmRecord();
    }
    if (m_draw && !withPasses) {
        // The waiting reason, made only at its edge (audit 4's side defect: a string and a mesh list every record while
        // the content waits): what it names is compared in place (the program, the jobs in flight, the lost textures,
        // and which passes' meshes are missing), and the reason kept is reused while that holds.
        const bool meshesWaiting = texturesReady() && !meshesReady();
        const PassMask missingMask = meshesWaiting ? missingMeshMask() : PassMask();
        const quint64 program = m_source->drawnProgram().generation;
        if (!m_waitingValid || m_waitingProgram != program || m_waitingJobs != m_report.jobsPending
            || m_waitingMeshes != missingMask || m_waitingLost != m_texturesLost
            || m_waitingGeometry != m_geometryWaiting) {
            m_waitingValid = true;
            m_waitingProgram = program;
            m_waitingJobs = m_report.jobsPending;
            m_waitingMeshes = missingMask;
            m_waitingLost = m_texturesLost;   // a shared copy, at the edge only
            m_waitingGeometry = m_geometryWaiting;
            if (texturesReady() && meshesReady() && m_geometryWaiting) {
                // ABI 42 (D3): a geometry key the arena does not hold yet (the worker writes it before the frame
                // naming it, so a first key waits a record or two), or one that failed with no key drawn before.
                m_waitingReason = QStringLiteral("waiting: a geometry buffer has no resident key yet");
            } else if (meshesWaiting) {
                // Every mesh the program draws that the content does not hold: lost with a content made again, or one
                // the owner removed while the program still draws it (the sync's list names only the first).
                QStringList missing;
                for (const QByteArray &name : m_source->drawnProgram().drawnMeshes()) {
                    if (!m_meshes.find(name))
                        missing.append(QString::fromLatin1(name));
                }
                m_waitingReason = QStringLiteral("lost: mesh(es) %1 (the owner sends them again)")
                                      .arg(missing.join(QStringLiteral(", ")));
            } else {
                m_waitingReason = m_report.jobsPending > 0 && m_texturesLost.isEmpty()
                    ? QStringLiteral("waiting: the item's textures are uploading (%1 job(s) in flight)")
                          .arg(m_report.jobsPending)
                    : QStringLiteral("lost: %1 (the owner sends the image again)")
                          .arg(m_texturesLost.join(QStringLiteral(", ")));
            }
        }
        m_reason = m_waitingReason;           // a shared copy: nothing allocated while the content waits
    } else {
        m_waitingValid = false;               // the next wait is an edge again
        if (m_draw && warming)
            m_reason = QStringLiteral("warming: the build's pipelines are made at the records before it draws");
    }
    noteMeshBuffers();                        // N3.2: only when the meshes' or streams' objects changed
    Resources &r = *m_res;
    float triangle[kVertexBufferFloats] = {};
    fullTriangle(rhi, m_source->drawnCard(), target.texture->pixelSize(), triangle);
    // ABI 32: the card's own quad, where the mode's v_uv passes draw on the surface (recordPasses).
    m_cardQuad = cardQuad(rhi, m_source->drawnCard(), target.texture->pixelSize(), triangle + kCardQuadFirstFloat);
    fullTriangle(rhi, ModeCard(), target.texture->pixelSize(), triangle + kTriangleFloats); // N3.1: a target's own uv
    // ABI 28: a surface-sized scene target's passes draw under the scene's card over its content (sceneAnchor); the
    // card's own triangle when the program is not anchored.
    ModeCard sceneCard;
    QSize sceneSize;
    sceneAnchor(m_source->drawnProgram(), m_source->drawnCard(), target.texture->pixelSize(), &sceneCard, &sceneSize);
    fullTriangle(rhi, sceneCard, sceneSize, triangle + kSceneTriangle * kTriangleFloats);
    ModeCard scaledCard;                      // ABI 69
    QSize scaledSize;
    if (scaledSceneCard(m_source->drawnProgram(), sceneCard, sceneSize, &scaledCard, &scaledSize))
        fullTriangle(rhi, scaledCard, scaledSize, triangle + kScaledSceneTriangle * kTriangleFloats);
    for (int n = 0; n < int(m_bloomSpecs.size()) && n < kMaxBloomStages; ++n)
        bloomTriangle(m_bloomSpecs.at(n), sceneCard, triangle + kTriangleFloats,
                      triangle + (kFirstBloomTriangle + n) * kTriangleFloats);
    cubeTriangle(triangle + kTriangleFloats, triangle + kCubeTriangle * kTriangleFloats); // ABI 42
    m_keptTarget = false;
    const bool readback = m_source->targetReadRequests() != m_targetReadsDone; // N3.1, harness
    if (m_draw && !withPasses && !readback && holdsFrame(target)) {
        // Black flicker (operator, 21 Nov): a content waiting for its textures or meshes (a transition's destination
        // uploading by its job on Vulkan, the program already the run's) keeps the frame its target holds, as a refused
        // build does (M4), instead of recording no pass over a cleared target: the layer showed one black frame at
        // every run's start. The record after the commit draws the new program (its still signature is new).
        resourceUpdateCounted(cb, updates);   // the uploads stand (their images are taken): nothing is lost
        m_keptTarget = true;
        ++m_report.waitingKept;
        reportTextures();
        // The record is noted with its waiting reason (what it waits for, or the meshes the owner removed), as every
        // undrawn record is: skipping it here (22 Nov) left the state's last reason at the frame drawn before.
        m_source->noteRecorded(false, m_reason, m_facts);
        return true;
    }
    if (m_draw && warming && holdsFrame(target) && m_drawnFrameBind == m_source->frameBind()) {
        // ABI 53: a record that made the build's pipelines keeps the frame its target holds (a rebuild under a shown
        // card: a settings or target edge), as a waiting content does; the record after the last unit draws. Only a
        // frame of the stream drawn now is kept (gate 2, 30 Nov): after a mode switch the target still holds the
        // previous mode's last frame, which the new build's warming record showed under the new card (one stale frame,
        // and which one depended on how many of the retiring stream's frames were recorded, so the worker and in-process
        // paths differed). Such a record draws nothing over the cleared target, as a warming record without a frame does.
        resourceUpdateCounted(cb, updates);   // the uploads stand (their images are taken): nothing is lost
        m_keptTarget = true;
        ++m_report.warmingKept;
        reportTextures();
        m_source->noteRecorded(false, m_reason, m_facts); // its warming reason, as the waiting record above
        return true;
    }
    if (draw && m_source->drawnStill()) {
        // A still (N5.7a) draws again only when what it draws changed: its program, its blocks (settings and the core's
        // members), its triangle (card and target), its target and the textures its passes sample. A record that only
        // hands a new image to its job (the front, the picture drawn, unchanged until the commit) keeps the frame the
        // target holds and records no pass: nothing is drawn again, and the commit's record draws the new picture.
        const QByteArray signature = stillSignature(target, triangle);
        if (!readback && signature == m_stillSignature && holdsFrame(target)) {
            resourceUpdateCounted(cb, updates); // nothing to upload that a pass would read; the batch is handed back
            m_keptTarget = true;
            ++m_report.stillKept;
            reportTextures();
            if (!imageChange.isEmpty()) {
                ImageChangeRecord change;
                change.kind = imageChange;
                change.recordNs = recordTimer.nsecsElapsed();
                change.bytes = imageBytes;
                change.edge = m_registry ? m_registry->edges() : 0;
                m_source->noteImageChange(change);
            }
            return true;
        }
        m_stillSignature = signature;
    } else {
        m_stillSignature.clear();             // the next drawn frame of a still is recorded whatever it holds
    }
    if (!r.triangleUploaded || std::memcmp(triangle, r.triangle, sizeof(triangle)) != 0) {
        std::memcpy(r.triangle, triangle, sizeof(triangle));
        uploadStaticBufferCounted(updates, r.vertices.get(), r.triangle);
        r.triangleUploaded = true;
    }
    if (!r.staticUploaded) {
        const ConventionsBlock conventions = targetConventions(rhi); // F1, F2: a target the core owns
        if (quint64(r.conventionsOffset) + sizeof(conventions) <= quint64(m_arena.size()))
            std::memcpy(m_arena.data() + r.conventionsOffset, &conventions, sizeof(conventions)); // N3.2: the arena
        r.staticUploaded = true;
    }
    qint64 streamWriteNs = 0;                 // N3.2: the stream and arena writes of this record
    if (!r.targetsUploaded) {
        // N3.1: the targets' clear values and the captures' blocks, once per build (they come with the program).
        for (int t = 0; t < r.targetClearCount; ++t) {
            const SceneTargets::Target *scene = m_targets.target(t);
            float values[16] = {};
            for (int a = 0; scene && a < int(scene->decl.colour.size()); ++a)
                std::memcpy(values + 4 * a, scene->decl.colour.at(a).clear, 4 * sizeof(float));
            if (r.targetClears[t].pipeline && quint64(r.targetClears[t].offset) + kClearBlockBytes <= quint64(m_arena.size()))
                std::memcpy(m_arena.data() + r.targetClears[t].offset, values, kClearBlockBytes); // N3.2: the arena
            // D14 point 10: the nearest resolves' blocks (the target's samples; the harness's sample-0 control).
            const qint32 nearestBlock[4] = { scene ? scene->samples : 1, nearestFirstSample() ? 1 : 0, 0, 0 };
            for (int s = 0; s < kNearestSlots; ++s) {
                if (r.nearest[t][s].pipeline
                    && quint64(r.nearest[t][s].offset) + kNearestBlockBytes <= quint64(m_arena.size()))
                    std::memcpy(m_arena.data() + r.nearest[t][s].offset, nearestBlock, kNearestBlockBytes); // N3.2
            }
        }
        const ModeProgram &program = m_source->drawnProgram();
        for (int i = 0; i < r.passCount; ++i) {
            const ModePass &pass = program.passes.at(i);
            if (!pass.capture || !r.passes[i].pipeline)
                continue;
            const SceneTargets::Target *scene = m_targets.target(pass.target);
            const qint32 block[4] = { scene && scene->decl.depth ? 1 : 0, 0, 0, 0 };
            if (quint64(r.passes[i].blockOffset) + kCaptureBlockBytes <= quint64(m_arena.size()))
                std::memcpy(m_arena.data() + r.passes[i].blockOffset, block, kCaptureBlockBytes); // N3.2: the arena
        }
        r.targetsUploaded = true;
    }
    if (draw) {
        // N3.2 (D15 points 3, 4 and 6): the streams from the record, every block into the arena's copy (the batched
        // passes' commands with them), then the arena whole by the fast path (one copy; never a batch update).
        const qint64 writesFrom = recordTimer.nsecsElapsed();
        if (!m_source->drawnStill())
            m_streams.write(rhi, updates, m_source->frameRecord());
        fillArena();
        decideDispatches();                   // N3.3: the entries with new work, their u_srpss_compute into the copy
        m_streams.writeArena(m_arena);
        if (!m_batchShadow.isEmpty())
            m_streams.writeBatchCommands(m_batchShadow.constData(), quint32(m_batchShadow.size()));
        streamWriteNs = recordTimer.nsecsElapsed() - writesFrom;
    }
    recordPasses(rhi, cb, target, updates, draw, readback);
    if (draw)
        m_storage.geometryRecorded();     // ABI 42 (D3): a frame using every current key recorded
    if (draw && !m_upscaleRender.isEmpty() && m_upscale.asksRecord()
        && warmAsksNextRecord(m_source->drawnStill(), freshFrame, m_source->framePlaying())) {
        // ABI 89: a card that rests (paused) has no frame of its own to settle its new size with, nor to fill the
        // upscaler's history: it records again, a refresh each, until its picture is sharp. A playing stream asks for
        // nothing, as a warming one: the Visualizer's cadence is unchanged.
        m_source->askWarmRecord();
    }
    noteMeshBuffers();                        // N3.2 audit 4: a draw refused at its edge in this record (else nothing)
    if (draw && !m_source->drawnStill())
        countRecordTime(recordTimer.nsecsElapsed(), streamWriteNs); // D15 point 7: the stream ring's CPU axis
    if (draw && m_stagesDeclared)
        countStageRecordTime(recordTimer.nsecsElapsed()); // N3.4: a record with stages, still or streamed
    const QSize size = target.texture->pixelSize();
    if (readback) {
        // N3.1, harness: every scene target's readable texture as this record left it.
        m_targetReadsDone = m_source->targetReadRequests();
        m_source->setTargetReadback(m_targets.startReadback(cb));
    }
    if (m_source->storageReadRequests() != m_storageReadsDone) {
        // N3.3, harness only (D16 point 8): every storage buffer and image as this record left it.
        m_storageReadsDone = m_source->storageReadRequests();
        QRhiResourceUpdateBatch *readbacks = rhi->nextResourceUpdateBatch();
        m_source->setStorageReadback(m_storage.startReadback(readbacks));
        resourceUpdateCounted(cb, readbacks);
    }
    if (m_source->storageCaptureRequests() != m_storageCapturesDone) {
        // N3.9 (ABI 58): a display move's capture, every storage buffer as this record left it (its dispatches in).
        // QRhi completes it at a later frame (Vulkan: never waited on; OpenGL reads it when the batch runs, a stall at
        // this lifecycle edge, D16 choice G's precedent); the move carries it to the target's content.
        m_storageCapturesDone = m_source->storageCaptureRequests();
        QRhiResourceUpdateBatch *captures = rhi->nextResourceUpdateBatch();
        m_source->setStorageCapture(m_storage.startReadback(captures, true), m_storageCapturesDone);
        resourceUpdateCounted(cb, captures);
    }
    if (m_targets.takeStateChange())          // audit 2, M5: only when it changed (an allocation edge), never per record
        m_source->noteTargets(m_targets.state(rhi));
    if (draw) {
        m_drawnTexture = target.texture.get();
        m_drawnSize = size;
        m_drawnFrameBind = m_source->frameBind();
    } else {
        m_drawnTexture = nullptr;
    }
    if (m_refused)
        m_source->noteRefused(m_reason);
    m_source->noteRecorded(draw, m_reason, m_facts);
    if (!imageChange.isEmpty()) {
        ImageChangeRecord change;
        change.kind = imageChange;
        change.recordNs = recordTimer.nsecsElapsed(); // the uploads' CPU half included (the batch runs at beginPass)
        change.bytes = imageBytes;
        change.edge = m_registry ? m_registry->edges() : 0;
        m_source->noteImageChange(change);
    }
    return true;
}

} // namespace srpss_core
