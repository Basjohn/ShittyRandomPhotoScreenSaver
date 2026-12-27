// A generic mode's program: its declaration parsed, checked, packed and planned (mode_program.h has the contract).
#include "mode_program.h"

#include "conventions.h"
#include "core_shader_files.h" // scene_capture.frag, whose conventions block is the canonical one

#include <rhi/qshaderdescription.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonParseError>
#include <QtCore/QMutex>
#include <QtCore/QMutexLocker>
#include <QtCore/QSet>

#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>
#include <type_traits>
#include <utility>

namespace srpss_core {

namespace fa = frame_abi;

namespace {

// Each core member's values (L6): one function per row of the table below.
void valueZeros(const ModeCard &, const QSize &, double *) {}  // its numbers are zeros by definition (uMatrix, the origin)
void valueOne(const ModeCard &, const QSize &, double *out) { out[0] = 1.0; }
void valueItemSize(const ModeCard &card, const QSize &, double *out)
{
    out[0] = card.itemSize[0];
    out[1] = card.itemSize[1];
}
void valueQuarters(const ModeCard &card, const QSize &, double *out) { out[0] = card.quarters; }
void valueOrientedSize(const ModeCard &card, const QSize &, double *out)
{
    out[0] = card.orientedSize[0];
    out[1] = card.orientedSize[1];
}
void valueDpr(const ModeCard &card, const QSize &, double *out) { out[0] = card.dpr; }
void valueContentFade(const ModeCard &card, const QSize &, double *out) { out[0] = card.contentFade; }
void valueBorderWidth(const ModeCard &card, const QSize &, double *out) { out[0] = card.borderWidth; }
void valueItemFromFragX(const ModeCard &card, const QSize &, double *out)
{
    for (int i = 0; i < 3; ++i)
        out[i] = card.itemFromWindow[i];
}
void valueItemFromFragY(const ModeCard &card, const QSize &, double *out)
{
    for (int i = 0; i < 3; ++i)
        out[i] = card.itemFromWindow[3 + i];
}
void valueWindowFromTargetX(const ModeCard &card, const QSize &, double *out)
{
    for (int i = 0; i < 3; ++i)
        out[i] = card.windowFromTarget[i];
}
void valueWindowFromTargetY(const ModeCard &card, const QSize &, double *out)
{
    for (int i = 0; i < 3; ++i)
        out[i] = card.windowFromTarget[3 + i];
}
void valueTargetPixels(const ModeCard &, const QSize &target, double *out)
{
    out[0] = target.width();
    out[1] = target.height();
}
void valueSceneItem(const ModeCard &card, const QSize &target, double *out)
{
    if (bloomAtTargetOrigin()) {               // the harness's negative control: the target's origin, as before ABI 27
        out[0] = 0.0;
        out[1] = 0.0;
        out[2] = target.width();
        out[3] = target.height();
        return;
    }
    sceneItemRect(card, out);
    if (out[2] <= 0.0 || out[3] <= 0.0) {     // no card (a harness probe): the whole target, as before ABI 27
        out[0] = 0.0;
        out[1] = 0.0;
        out[2] = target.width();
        out[3] = target.height();
    }
}
// ABI 29: the drawn target's pixel (x right, rows down, continuous) to the scene's texel coordinate (Python's
// SceneTarget texel: x from the item's left, rows up from its bottom, in the scene's frame), rows x then y. Unturned (and
// under either control) the surface's own: x - left, top + height - y (ABI 28's local texel, unchanged). Under a turned
// card, the window's frame (sceneAnchor's): the window pixel through window_from_target, less the item's window
// origin (Python's gl_FragCoord.xy - uOrigin). Exact: a signed permutation with whole offsets.
void valueSceneFromTarget(const ModeCard &card, const QSize &target, double *out, int row)
{
    double item[4];
    valueSceneItem(card, target, item);
    // ABI 35: a scene drawn in the content's orientation (Python's oriented SceneTarget): the surface's pixel to the
    // window's (window_from_target), turned back into the oriented viewport (the card's scene_from_window: Python's
    // sceneTexel), less the item's oriented origin (Python's uOrigin). Exact: signed permutations with whole offsets.
    if (card.valid && (card.quarters & 3) != 0 && card.orientedFrame && card.hasSceneOriented && !bloomAtTargetOrigin()
        && !sceneFrameSurface()) {
        const double *s = card.sceneFromWindow + 3 * row;
        const double *w = card.windowFromTarget;
        out[0] = s[0] * w[0] + s[1] * w[3];
        out[1] = s[0] * w[1] + s[1] * w[4];
        out[2] = s[0] * w[2] + s[1] * w[5] + s[2] - card.sceneOriented[row];
        return;
    }
    double window[4];
    sceneWindowRect(card, window);
    const bool turned = card.valid && (card.quarters & 3) != 0 && window[2] > 0.0 && window[3] > 0.0
        && !bloomAtTargetOrigin() && !sceneFrameSurface();
    if (!turned) {
        const double surface[2][3] = { { 1.0, 0.0, -item[0] }, { 0.0, -1.0, item[1] + item[3] } };
        for (int i = 0; i < 3; ++i)
            out[i] = surface[row][i];
        return;
    }
    const double *w = card.windowFromTarget + 3 * row;
    out[0] = w[0];
    out[1] = w[1];
    out[2] = w[2] - window[row];
}
void valueSceneFromTargetX(const ModeCard &card, const QSize &target, double *out)
{
    valueSceneFromTarget(card, target, out, 0);
}
void valueSceneFromTargetY(const ModeCard &card, const QSize &target, double *out)
{
    valueSceneFromTarget(card, target, out, 1);
}

} // namespace

// ABI 27 (the lead's decision, 21 Nov; N5.1 owner rule (a)): Python's SceneTarget starts at the item's own device pixel
// (item_pixel_rect: the item quad's outward cover of whole window pixels), so its bloom pairs pixels and counts rows from
// there. ABI 28 (checkpoint audit 10, M2: one owner): the rect is Python's own, computed once by the route
// (rendering/native/spectrum.py item_target_rect: item_pixel_rect of Qt's float32 item matrix, mapped into the target's
// pixels) and carried by the card; the core never re-derives it (its own snap disagreed near whole pixels). Without one:
// nothing (zeros), so the caller reads the whole target.
void sceneItemRect(const ModeCard &card, double *out)
{
    for (int i = 0; i < 4; ++i)
        out[i] = card.valid && card.hasSceneItem ? card.sceneItem[i] : 0.0;
}

void sceneWindowRect(const ModeCard &card, double *out)
{
    for (int i = 0; i < 4; ++i)
        out[i] = 0.0;
    if (!card.valid || !card.hasSceneItem)
        return;
    const double *s = card.sceneItem;
    const double *w = card.windowFromTarget;
    const double xs[2] = { s[0], s[0] + s[2] };
    const double ys[2] = { s[1], s[1] + s[3] };
    double wx[2], wy[2];
    for (int i = 0; i < 2; ++i) {
        wx[i] = std::round(w[0] * xs[i] + w[1] * ys[i] + w[2]);
        wy[i] = std::round(w[3] * xs[i] + w[4] * ys[i] + w[5]);
    }
    out[0] = std::min(wx[0], wx[1]);
    out[1] = std::min(wy[0], wy[1]);
    out[2] = std::abs(wx[1] - wx[0]);
    out[3] = std::abs(wy[1] - wy[0]);
}

bool sceneAnchor(const ModeProgram &program, const ModeCard &card, const QSize &surface, ModeCard *sceneCard,
                 QSize *sceneSize)
{
    *sceneCard = card;
    *sceneSize = surface;
    if (!card.valid || !card.hasSceneItem || bloomAtTargetOrigin())
        return false;
    bool composite = false;
    for (const ModePass &pass : program.passes)
        composite = composite || pass.stage == StageKind::Composite;
    if (!composite)
        return false;
    const bool turned = (card.quarters & 3) != 0;
    const bool oriented = program.sceneFrameOriented() && card.hasSceneOriented;
    if (turned && !program.sceneFrameWindow() && !oriented)
        return false;                         // refused at the pack (M3)
    if (turned && oriented && !sceneFrameSurface()) {
        // ABI 35: Python's SceneTarget of the oriented frame (orient_visualizer_scene_frame). The scene's pixel (tx, ty)
        // (top-first rows, the item's oriented rect at its content's bottom left) is the oriented viewport's
        // (left + tx, bottom + H - ty), y up; the passes draw unturned there (quarters 0, the oriented item size).
        const int ow = int(card.sceneOriented[2]);
        const int oh = int(card.sceneOriented[3]);
        if (ow <= 0 || oh <= 0)
            return false;
        const QSize size(bucketPixels(ow), bucketPixels(oh));
        const double w[6] = { 1.0, 0.0, card.sceneOriented[0], 0.0, -1.0, card.sceneOriented[1] + double(size.height()) };
        for (int i = 0; i < 6; ++i)
            sceneCard->windowFromTarget[i] = w[i];
        // N5.3: the scene card's "window" is now the oriented viewport, so its item map is too: the card's item_from_window
        // (the window's pixel to the oriented item) after the inverse of scene_from_window (the oriented viewport's pixel
        // back to the window's; a signed permutation with whole offsets, exact). The passes' uMatrix (itemClipMatrix) and
        // item_from_frag read it; with the window's map left here a vertex stage's item landed off the scene target (a
        // turned Extruded Spectrum and Neon Lake drew nothing of their geometry).
        const double *s = card.sceneFromWindow;
        const double det = s[0] * s[4] - s[1] * s[3];
        if (det == 0.0)
            return false;
        double back[6] = { s[4] / det, -s[1] / det, 0.0, -s[3] / det, s[0] / det, 0.0 };
        back[2] = -(back[0] * s[2] + back[1] * s[5]);
        back[5] = -(back[3] * s[2] + back[4] * s[5]);
        for (int row = 0; row < 2; ++row) {
            const double *m = card.itemFromWindow + 3 * row;
            sceneCard->itemFromWindow[3 * row] = m[0] * back[0] + m[1] * back[3];
            sceneCard->itemFromWindow[3 * row + 1] = m[0] * back[1] + m[1] * back[4];
            sceneCard->itemFromWindow[3 * row + 2] = m[0] * back[2] + m[1] * back[5] + m[2];
        }
        sceneCard->quarters = 0;
        sceneCard->itemSize[0] = card.orientedSize[0];
        sceneCard->itemSize[1] = card.orientedSize[1];
        sceneCard->sceneItem[0] = 0.0;
        sceneCard->sceneItem[1] = double(size.height() - oh);
        sceneCard->sceneItem[2] = double(ow);
        sceneCard->sceneItem[3] = double(oh);
        *sceneSize = size;
        return true;
    }
    if (turned && !oriented && !sceneFrameSurface()) {
        // ABI 29: Python's SceneTarget of the physical frame. The scene's pixel (tx, ty) (top-first rows, the item's
        // window rect at its content's bottom left) is the window's (left + tx, bottom + H - ty), y up.
        double window[4];
        sceneWindowRect(card, window);
        const int pw = int(window[2]);
        const int ph = int(window[3]);
        if (pw <= 0 || ph <= 0)
            return false;
        const QSize size(bucketPixels(pw), bucketPixels(ph));
        const double w[6] = { 1.0, 0.0, window[0], 0.0, -1.0, window[1] + double(size.height()) };
        for (int i = 0; i < 6; ++i)
            sceneCard->windowFromTarget[i] = w[i];
        sceneCard->sceneItem[0] = 0.0;
        sceneCard->sceneItem[1] = double(size.height() - ph);
        sceneCard->sceneItem[2] = double(pw);
        sceneCard->sceneItem[3] = double(ph);
        *sceneSize = size;
        return true;
    }
    const int iw = int(card.sceneItem[2]);
    const int ih = int(card.sceneItem[3]);
    const QSize size(bucketPixels(iw), bucketPixels(ih));
    // The scene's target pixel (tx, ty) (top-first rows, the item's at its content's bottom left) is the surface's
    // (tx + left, ty + top - (H - h)); window_from_target maps the surface's to the window's, exactly (whole pixels).
    const double dx = card.sceneItem[0];
    const double dy = card.sceneItem[1] - double(size.height() - ih);
    const double *w = card.windowFromTarget;
    sceneCard->windowFromTarget[2] = w[0] * dx + w[1] * dy + w[2];
    sceneCard->windowFromTarget[5] = w[3] * dx + w[4] * dy + w[5];
    sceneCard->sceneItem[0] = 0.0;
    sceneCard->sceneItem[1] = double(size.height() - ih);
    *sceneSize = size;
    return true;
}

bool scaledSceneCard(const ModeProgram &program, const ModeCard &sceneCard, const QSize &sceneSize, ModeCard *scaledCard,
                     QSize *scaledSize)
{
    *scaledCard = sceneCard;
    *scaledSize = QSize();
    int n = 1;
    int d = 1;
    if (!program.sceneScale(&n, &d))
        return false;
    const int iw = int(sceneCard.sceneItem[2]);
    const int ih = int(sceneCard.sceneItem[3]);
    if (iw <= 0 || ih <= 0 || sceneSize.isEmpty())
        return false;
    const int sw = qMax(1, (2 * iw * n + d) / (2 * d));
    const int sh = qMax(1, (2 * ih * n + d) / (2 * d));
    const QSize size(sw, sh);                 // ABI 85: exact, so an upscaler's input starts at its image's first row
    // The scaled target's pixel (tx, ty) (top-first rows) is the scene's (tx * iw / sw, (H - ih) + ty * ih / sh):
    // window_from_target is the scene's after that map.
    const double ax = double(iw) / double(sw);
    const double ay = double(ih) / double(sh);
    const double by = double(sceneSize.height() - ih);
    const double *w = sceneCard.windowFromTarget;
    const double scaled[6] = { w[0] * ax, w[1] * ay, w[1] * by + w[2], w[3] * ax, w[4] * ay, w[4] * by + w[5] };
    for (int i = 0; i < 6; ++i)
        scaledCard->windowFromTarget[i] = scaled[i];
    scaledCard->sceneItem[0] = 0.0;
    scaledCard->sceneItem[1] = 0.0;
    scaledCard->sceneItem[2] = double(sw);
    scaledCard->sceneItem[3] = double(sh);
    *scaledSize = size;
    return true;
}

// The core's conventions (mode_program.h): the members the Python renderers of Spectrum, Spline Curve and Bubble compute
// per frame from the card and their target (implementations/spectrum.py spectrum_settings_values, devcurve.py and
// bubble.py render), the minimum that covers them, each with its values. A mode's own layout arithmetic
// (u_content_rect, u_visual_scale, ...) is its settings, resolved in Python.
const ModeCoreMember kModeCoreMembers[] = {
    // The Python quad's item matrix: zeros on the core's triangle (nothing reads it there); for a pass with its own vertex
    // stage (N3.2, D15 choice H) packFrame fills it with item pixels to the drawn target's clip space (itemClipMatrix).
    { "uMatrix", 16, false, valueZeros },
    { "uItemSize", 2, true, valueItemSize },                  // the item's logical size
    { "uContentRotationQuarters", 1, true, valueQuarters },
    { "u_resolution", 2, true, valueOrientedSize },           // the item's logical size in the content's orientation
    { "u_dpr", 1, true, valueDpr },
    { "u_viewport_origin_px", 2, false, valueZeros },         // (0, 0): the target is the card's own
    { "u_quick_item_coords", 1, false, valueOne },            // 1: item-local coordinates
    { "u_fade", 1, true, valueContentFade },                  // the content fade
    { "u_border_width", 1, true, valueBorderWidth },
    { "u_item_from_frag", 1, false, valueOne },               // 1: the item coordinate from fragPixel through the rows below
    { "u_item_from_frag_x", 3, true, valueItemFromFragX },    // the window's pixel -> the oriented item coordinate (rows x, y)
    { "u_item_from_frag_y", 3, true, valueItemFromFragY },
    { "u_window_from_target_x", 3, true, valueWindowFromTargetX }, // the target's pixel -> the window's (whole-pixel, exact)
    { "u_window_from_target_y", 3, true, valueWindowFromTargetY },
    { "u_target_px", 2, false, valueTargetPixels },           // the target's pixels (the core's own)
    // ABI 27: the item's cover in the target's pixels (left, top, width, height; sceneItemRect): where Python's
    // SceneTarget starts, read by the composite step (its texel, glow and dither from the item's own pixel).
    { "u_scene_item", 4, true, valueSceneItem },
    // ABI 29: the target's pixel to the scene's texel (rows x, y; valueSceneFromTarget), read by the composite step: the
    // surface's own unturned, the window's frame under a turned card (Python's gl_FragCoord.xy - uOrigin).
    { "u_scene_from_target_x", 3, true, valueSceneFromTargetX },
    { "u_scene_from_target_y", 3, true, valueSceneFromTargetY },
    // The Oscilloscope renderer's own names for two of the card's numbers (its program, oscilloscope_program.py; round
    // 2 L7's scan of implementations/oscilloscope.py).
    { "uOriented", 2, true, valueOrientedSize },          // the item's logical size in the content's orientation
    { "uQuarters", 1, true, valueQuarters },              // the content's quarter turns
    // N3.2 (D15 point 6): a batched pass's batch, 0 here; the arena's copy of each batch sets its own.
    { "u_srpss_batch", 1, false, valueZeros },
    // N3.3 (D16 point 7): a compute entry's (trigger, last trigger, fresh, dispatches), a uvec4; zeros here, the
    // content writes each entry's into the arena's copy at the record that dispatches it.
    { "u_srpss_compute", 4, false, valueZeros },
    // ABI 71: this frame's NDC jitter (x, y) on a pass drawing the scaled scene of a program with an upscale step,
    // zeros elsewhere; packFrame adds it (the motion pass's pixel without the jitter).
    { "u_upscale_jitter", 2, false, valueZeros },
};
const int kModeCoreMemberCount = int(sizeof(kModeCoreMembers) / sizeof(kModeCoreMembers[0]));

namespace {

constexpr const char kConventionsBlock[] = "SrpssConventions";
constexpr const char kUvDownName[] = "v_uv"; // rendering/quick/visualizer/render_contract.py
constexpr const char kUvUpName[] = "vUv";    // rendering/gl_programs/item_quad.py

const char *const kFilterNames[] = { "nearest", "linear" };
const char *const kWrapNames[] = { "clamp", "repeat", "mirror" };
const char *const kMipsNames[] = { "none", "nearest", "linear" };
const char *const kCompareNames[] = { "none", "less", "less_equal", "greater", "greater_equal" }; // ABI 83

int nameIndex(const QString &text, const char *const *names, int count)
{
    for (int i = 0; i < count; ++i) {
        if (text == QLatin1String(names[i]))
            return i;
    }
    return -1;
}

// A shader's sampler name (GLSL identifier) and an item's texture name (lower-case identifier).
// A combined sampler's dimensions as PassSampler holds them: 2 (sampler2D), 3 (sampler3D: a 3D storage image, N3.3)
// or ABI 42's 6 (samplerCube: a cube target, the scene probe).
constexpr int kCubeSamplerDimensions = 6;
int samplerDimensions(QShaderDescription::VariableType type)
{
    return type == QShaderDescription::Sampler3D ? 3 : type == QShaderDescription::SamplerCube ? kCubeSamplerDimensions
                                                                                                : 2;
}

bool shaderIdentifier(const QByteArray &name)
{
    if (name.isEmpty() || name.size() > 64 || (name.at(0) >= '0' && name.at(0) <= '9'))
        return false;
    for (const char c : name) {
        if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_'))
            return false;
    }
    return true;
}


const ModeCoreMember *coreMember(const QByteArray &name)
{
    for (const ModeCoreMember &member : kModeCoreMembers) {
        if (name == member.name)
            return &member;
    }
    return nullptr;
}

// A filled row's numbers into `out`, and how many.
int coreValues(const ModeCoreMember &member, const ModeCard &card, const QSize &target, double *out)
{
    for (int i = 0; i < member.components; ++i)
        out[i] = 0.0;
    member.values(card, target, out);
    return member.components;
}

const char *const kDepthTestNames[] = { "none", "never", "less", "equal", "less_equal", "greater", "not_equal",
                                        "greater_equal", "always" };

// ABI 83: the bindings a pack reads with a comparison (sampler2DShadow). Qt's reflection names such a sampler sampler2D
// like any other, and one read through an ordinary sampler (or an ordinary read through a comparing one) is undefined on
// Vulkan, so the pack's own SPIR-V answers: an OpTypeImage whose Depth operand is 1, behind the variable's binding.
QSet<int> comparingBindings(const QShader &shader)
{
    constexpr quint32 kMagic = 0x07230203u;
    constexpr int kOpTypeImage = 25, kOpTypeSampledImage = 27, kOpTypePointer = 32, kOpVariable = 59, kOpDecorate = 71;
    constexpr quint32 kBinding = 33;
    QSet<int> found;
    for (const QShaderKey &key : shader.availableShaders()) {
        if (key.source() != QShader::SpirvShader)
            continue;
        const QByteArray code = shader.shader(key).shader();
        QList<quint32> words(code.size() / qsizetype(sizeof(quint32)));
        std::memcpy(words.data(), code.constData(), size_t(words.size()) * sizeof(quint32));
        if (words.size() < 5 || words.at(0) != kMagic)
            continue;
        QHash<quint32, quint32> bindings;     // a variable's binding
        QSet<quint32> types;                  // comparing image types, and what is made of them
        QHash<quint32, quint32> variables;    // a variable's pointer type
        for (qsizetype i = 5; i < words.size();) {
            const qsizetype length = words.at(i) >> 16;
            const int op = int(words.at(i) & 0xffffu);
            if (length < 1 || i + length > words.size())
                break;
            if (op == kOpDecorate && length >= 4 && words.at(i + 2) == kBinding)
                bindings.insert(words.at(i + 1), words.at(i + 3));
            else if (op == kOpTypeImage && length >= 9 && words.at(i + 4) == 1u)
                types.insert(words.at(i + 1));
            else if (op == kOpTypeSampledImage && length >= 3 && types.contains(words.at(i + 2)))
                types.insert(words.at(i + 1));
            else if (op == kOpTypePointer && length >= 4 && types.contains(words.at(i + 3)))
                types.insert(words.at(i + 1));
            else if (op == kOpVariable && length >= 4)
                variables.insert(words.at(i + 2), words.at(i + 1));
            i += length;
        }
        for (auto it = variables.cbegin(); it != variables.cend(); ++it) {
            if (types.contains(it.value()) && bindings.contains(it.key()))
                found.insert(int(bindings.value(it.key())));
        }
        break;                                // every version of a pack is made from the same source
    }
    return found;
}

// ABI 83: each sampler of a pass that reads a depth, or compares, reads as its shaders declare it. A pass that does
// neither is not looked at (its packs' code is not read).
bool checkComparing(const ModePass &pass, const QList<const QShader *> &stages, QString *error)
{
    bool asked = false;
    for (const PassSampler &s : pass.samplers)
        asked = asked || s.compare != SamplerCompare::None || s.texture.endsWith(".depth");
    if (!asked)
        return true;
    QSet<int> comparing;
    for (const QShader *stage : stages) {
        if (stage->isValid())
            comparing.unite(comparingBindings(*stage));
    }
    for (const PassSampler &s : pass.samplers) {
        const bool declared = s.compare != SamplerCompare::None;
        if (declared == comparing.contains(s.binding))
            continue;
        *error = declared
            ? QStringLiteral("pass '%1': the sampler '%2' is declared with \"compare\", and its shader does not read it as "
                             "a sampler2DShadow").arg(QString::fromLatin1(pass.name), QString::fromLatin1(s.name))
            : QStringLiteral("pass '%1': its shader reads '%2' as a sampler2DShadow, and it is declared without "
                             "\"compare\"").arg(QString::fromLatin1(pass.name), QString::fromLatin1(s.name));
        return false;
    }
    return true;
}

bool readNumbers(const QJsonObject &o, const char *key, double *out, int count, QString *error)
{
    const QJsonValue value = o.value(QLatin1String(key));
    if (count == 1) {
        if (!value.isDouble() || !std::isfinite(value.toDouble())) {
            *error = QStringLiteral("'%1' is a finite number").arg(QLatin1String(key));
            return false;
        }
        *out = value.toDouble();
        return true;
    }
    const QJsonArray array = value.toArray();
    if (array.size() != count) {
        *error = QStringLiteral("'%1' is %2 finite numbers").arg(QLatin1String(key)).arg(count);
        return false;
    }
    for (int i = 0; i < count; ++i) {
        if (!array.at(i).isDouble() || !std::isfinite(array.at(i).toDouble())) {
            *error = QStringLiteral("'%1' is %2 finite numbers").arg(QLatin1String(key)).arg(count);
            return false;
        }
        out[i] = array.at(i).toDouble();
    }
    return true;
}

QJsonArray numbersJson(const double *values, int count)
{
    QJsonArray array;
    for (int i = 0; i < count; ++i)
        array.append(values[i]);
    return array;
}

// A pass's declared samplers ({"name", "texture", "filter", "wrap", "mips"} each, and ABI 83's "compare"; mode_program.h),
// before the pack is read: a sampler named twice is doubly bound.
bool parseSamplers(const QJsonValue &value, ModePass &pass, QString *error)
{
    const QString passLabel = QString::fromLatin1(pass.name);
    if (value.isUndefined())
        return true;
    if (!value.isArray() || value.toArray().size() > kMaxPassSamplers) {
        *error = QStringLiteral("pass '%1': samplers is a list of at most %2 {\"name\", \"texture\", \"filter\", "
                                "\"wrap\", \"mips\"}").arg(passLabel).arg(kMaxPassSamplers);
        return false;
    }
    for (const QJsonValue &entry : value.toArray()) {
        const QJsonObject o = entry.toObject();
        PassSampler s;
        s.name = o.value(QStringLiteral("name")).toString().toLatin1();
        s.texture = o.value(QStringLiteral("texture")).toString().toLatin1();
        const int filter = nameIndex(o.value(QStringLiteral("filter")).toString(), kFilterNames, 2);
        const int wrap = nameIndex(o.value(QStringLiteral("wrap")).toString(), kWrapNames, 3);
        const int mips = nameIndex(o.value(QStringLiteral("mips")).toString(), kMipsNames, 3);
        const bool compares = o.contains(QStringLiteral("compare")); // ABI 83
        const int compare = compares ? nameIndex(o.value(QStringLiteral("compare")).toString(), kCompareNames, 5) : 0;
        if (!entry.isObject() || o.size() != (compares ? 6 : 5) || !shaderIdentifier(s.name)
            || !(passName(s.texture) || targetTextureName(s.texture)) || filter < 0 || wrap < 0 || mips < 0
            || (compares && compare < 1)) {
            *error = QStringLiteral("pass '%1': a sampler is {\"name\": the shader's sampler2D, \"texture\": an item "
                                    "texture's name (a-z, 0-9, _) or a scene target's \"<target>.<attachment>\", "
                                    "\"filter\": nearest or linear, \"wrap\": clamp, repeat or mirror, \"mips\": none, "
                                    "nearest or linear, \"compare\"?: less, less_equal, greater or greater_equal}")
                         .arg(passLabel);
            return false;
        }
        s.compare = SamplerCompare(compare);
        if (compares && !(targetTextureName(s.texture) && s.texture.endsWith(".depth"))) {
            *error = QStringLiteral("pass '%1': the sampler '%2' compares '%3', which is no scene target's depth")
                         .arg(passLabel, QString::fromLatin1(s.name), QString::fromLatin1(s.texture));
            return false;
        }
        s.filter = SamplerFilter(filter);
        s.wrap = SamplerWrap(wrap);
        s.mips = SamplerMips(mips);
        for (const PassSampler &earlier : pass.samplers) {
            if (earlier.name == s.name) {
                *error = QStringLiteral("pass '%1': the sampler '%2' is bound twice (doubly bound)")
                             .arg(passLabel, QString::fromLatin1(s.name));
                return false;
            }
        }
        pass.samplers.append(s);
    }
    return true;
}

bool checkPassOutputs(ModePass &pass, const QList<TargetDeclaration> &targets, const QShaderDescription &d,
                      QString *error);
bool checkGeometryPass(ModePass &pass, const QList<TargetDeclaration> &targets, QString *error);

bool sameUniformInterface(QShaderDescription::UniformBlock left, QShaderDescription::UniformBlock right)
{
    // structName is the translated shader's instance identifier (_42, _100, ...), not the binding
    // contract. Qt resolves that name from the active pack; separate compilations need not share it.
    left.structName.clear();
    right.structName.clear();
    return left == right;
}

QString unsupportedUniformArray(const QList<QShaderDescription::BlockVariable> &members,
                                const QByteArray &prefix = {})
{
    for (const auto &member : members) {
        bool array = false;
        for (int dimension : member.arrayDims)
            array = array || dimension > 1;
        const QByteArray name = prefix.isEmpty() ? member.name : prefix + '.' + member.name;
        const auto type = member.type;
        const bool unsignedOrBool = type == QShaderDescription::Uint || type == QShaderDescription::Uint2
            || type == QShaderDescription::Uint3 || type == QShaderDescription::Uint4
            || type == QShaderDescription::Bool || type == QShaderDescription::Bool2
            || type == QShaderDescription::Bool3 || type == QShaderDescription::Bool4;
        if (array && unsignedOrBool)
            return QString::fromLatin1(name);
        // Qt expands an enclosing struct array into separately named leaves. Only the leaf's own array
        // dimensions reach the unsigned/bool upload cases that hardcode one element.
        const QString nested = unsupportedUniformArray(member.structMembers, name);
        if (!nested.isEmpty())
            return nested;
    }
    return {};
}

bool checkResourceDescriptors(const QShaderDescription &description, const QString &pass, QString *error)
{
    // QRhi has one SRB descriptor set, bound at set 0 on Vulkan, for graphics and compute alike.
    const auto checkSet = [&](int set, const QByteArray &resource) {
        if (set == 0)
            return true;
        *error = QStringLiteral("pass '%1': resource '%2' declares descriptor set %3 (only set 0 is supported)")
                     .arg(pass, QString::fromLatin1(resource)).arg(set);
        return false;
    };
    for (const auto &block : description.uniformBlocks()) {
        if (!checkSet(block.descriptorSet, block.blockName))
            return false;
        // Qt 6.12's GLES backend uploads only one element of unsigned/bool uniform arrays. Refuse these at
        // portable program admission, not in generic CPU block reflection/packing or storage-buffer layout.
        const QString unsupported = unsupportedUniformArray(block.members);
        if (!unsupported.isEmpty()) {
            *error = QStringLiteral("pass '%1': uniform block '%2' member '%3' is a multi-element unsigned/bool "
                                    "array (Qt OpenGL uploads only one element; use a single vector or storage buffer)")
                         .arg(pass, QString::fromLatin1(block.blockName), unsupported);
            return false;
        }
        if (block.blockName == kConventionsBlock) {
            // Reflect the embedded production include, rather than maintaining a second member-layout schema.
            // The capture consumes fragTexel, so its pack retains this block. Own the value, not a temporary-list pointer.
            static const QShaderDescription::UniformBlock canonical = [] {
                QShaderDescription::UniformBlock result;
                const QShader shader = shaderFrom(scene_capture_frag_qsb, scene_capture_frag_qsb_size);
                if (!shader.isValid())
                    return result;
                int found = 0;
                for (const auto &candidate : shader.description().uniformBlocks()) {
                    if (candidate.blockName == kConventionsBlock) {
                        result = candidate;
                        ++found;
                    }
                }
                if (found != 1 || result.size != sizeof(ConventionsBlock)
                    || result.binding != kConventionsBinding || result.descriptorSet != 0)
                    return QShaderDescription::UniformBlock{};
                return result;
            }();
            if (canonical.blockName != kConventionsBlock) {
                *error = QStringLiteral("pass '%1': the embedded canonical SrpssConventions layout is unavailable").arg(pass);
                return false;
            }
            if (!sameUniformInterface(block, canonical)) {
                *error = QStringLiteral("pass '%1': SrpssConventions differs from the canonical layout/binding "
                                        "(one fixed host block serves every draw stage)").arg(pass);
                return false;
            }
        }
    }
    for (const auto &block : description.storageBlocks()) {
        if (!checkSet(block.descriptorSet, block.blockName))
            return false;
    }
    for (const auto &image : description.combinedImageSamplers()) {
        if (!checkSet(image.descriptorSet, image.name))
            return false;
    }
    for (const auto &image : description.storageImages()) {
        if (!checkSet(image.descriptorSet, image.name))
            return false;
    }
    return true;
}

// What a pass may declare (mode_program.h): one block of its own at any binding but 17, the conventions block at 17,
// a vec2 at location 0 named v_uv or vUv, sampler2Ds each bound by name, one vec4 output (N3.1: on a scene target one
// output per colour attachment at locations 0..n-1, and gl_FragDepth into a target with depth).
bool checkPass(ModePass &pass, const QList<TargetDeclaration> &targets, QString *error)
{
    const QString name = QString::fromLatin1(pass.name);
    if (pass.fragment.stage() != QShader::FragmentStage) {
        *error = QStringLiteral("pass '%1': the pack is not a fragment shader").arg(name);
        return false;
    }
    if (pass.ownGeometry())
        return checkGeometryPass(pass, targets, error); // N3.2: its own vertex stage (ABI 95: or its mesh stage alone)
    const QShaderDescription d = pass.fragment.description();
    if (!checkResourceDescriptors(d, name, error))
        return false;
    QByteArray own;
    int ownBinding = -1;
    for (const QShaderDescription::UniformBlock &block : d.uniformBlocks()) {
        if (block.blockName == kConventionsBlock) {
            pass.conventions = true;
            continue;
        }
        if (!own.isEmpty()) {
            *error = QStringLiteral("pass '%1' declares the blocks '%2' and '%3': a pass has one block of its own")
                         .arg(name, QString::fromLatin1(own), QString::fromLatin1(block.blockName));
            return false;
        }
        // Binding 17 is the conventions block's whether or not the pass declares it (audit N29 M3).
        if (block.binding < 0 || block.binding == kConventionsBinding) {
            *error = QStringLiteral("pass '%1': block '%2' is at binding %3 (17 is the conventions block's)")
                         .arg(name, QString::fromLatin1(block.blockName)).arg(block.binding);
            return false;
        }
        own = block.blockName;
        ownBinding = block.binding;
    }
    if (!d.separateImages().isEmpty() || !d.separateSamplers().isEmpty() || !d.storageBlocks().isEmpty()
        || !d.storageImages().isEmpty() || !d.pushConstantBlocks().isEmpty()) {
        *error = QStringLiteral("pass '%1' declares a separate texture or sampler, storage or a push constant: that is "
                                "a primitive with its own C++, not pass data").arg(name);
        return false;
    }
    // The samplers (N4.a): every sampler2D the pack declares bound by name to an item texture, every binding named
    // in the pack, each binding once and clear of the blocks'.
    const QList<QShaderDescription::InOutVariable> images = d.combinedImageSamplers();
    for (PassSampler &s : pass.samplers) {
        const QShaderDescription::InOutVariable *image = nullptr;
        for (const QShaderDescription::InOutVariable &candidate : images) {
            if (candidate.name == s.name)
                image = &candidate;
        }
        if (!image) {
            *error = QStringLiteral("unknown: pass '%1' binds the sampler '%2', which its shader does not declare")
                         .arg(name, QString::fromLatin1(s.name));
            return false;
        }
        if (image->type != QShaderDescription::Sampler2D && image->type != QShaderDescription::Sampler3D
            && image->type != QShaderDescription::SamplerCube) {
            *error = QStringLiteral("pass '%1': the sampler '%2' is not a sampler2D (the sampling primitive reads 2D "
                                    "textures; a sampler3D reads a 3D storage image, N3.3; a samplerCube a cube "
                                    "target, ABI 42)")
                         .arg(name, QString::fromLatin1(s.name));
            return false;
        }
        s.dimensions = samplerDimensions(image->type); // checked against its texture later
        if (image->binding < 0 || image->binding == kConventionsBinding || image->binding == ownBinding) {
            *error = QStringLiteral("pass '%1': the sampler '%2' is at binding %3 (17 is the conventions block's; %4 "
                                    "its own block's)").arg(name, QString::fromLatin1(s.name)).arg(image->binding)
                         .arg(ownBinding);
            return false;
        }
        for (const PassSampler &other : pass.samplers) {
            if (&other != &s && other.binding == image->binding) {
                *error = QStringLiteral("pass '%1': the samplers '%2' and '%3' share binding %4 (doubly bound)")
                             .arg(name, QString::fromLatin1(other.name), QString::fromLatin1(s.name))
                             .arg(image->binding);
                return false;
            }
        }
        s.binding = image->binding;
    }
    for (const QShaderDescription::InOutVariable &image : images) {
        bool bound = false;
        for (const PassSampler &s : pass.samplers)
            bound = bound || s.name == image.name;
        if (!bound) {
            *error = QStringLiteral("unbound: pass '%1' samples '%2' (binding %3), which its program binds to no "
                                    "texture: a sampler binds by name to an item's texture (the sampling primitive)")
                         .arg(name, QString::fromLatin1(image.name)).arg(image.binding);
            return false;
        }
    }
    const QList<QShaderDescription::InOutVariable> inputs = d.inputVariables();
    for (const QShaderDescription::InOutVariable &input : inputs) {
        const bool down = input.name == kUvDownName;
        const bool up = input.name == kUvUpName;
        if (input.location != 0 || input.type != QShaderDescription::Vec2 || (!down && !up)) {
            *error = QStringLiteral("pass '%1' reads the input '%2': the core's triangle gives a vec2 at location 0 "
                                    "named v_uv (the Visualizer quad's uv, y down) or vUv (the item quad's, y up)")
                         .arg(name, QString::fromLatin1(input.name));
            return false;
        }
    }
    pass.uv = fragmentUv(d);
    if (!checkPassOutputs(pass, targets, d, error))
        return false;
    if (!own.isEmpty())
        pass.block = BlockLayout::reflect(pass.fragment, own);
    return true;
}

// The fragment's outputs (N3.1) and gl_FragDepth: a pass on the surface writes one vec4 at location 0; on a scene target
// one float vector at each location 0..n-1, one per colour attachment; gl_FragDepth only into a target with depth.
bool checkPassOutputs(ModePass &pass, const QList<TargetDeclaration> &targets, const QShaderDescription &d,
                      QString *error)
{
    const QString name = QString::fromLatin1(pass.name);
    const QList<QShaderDescription::InOutVariable> outputs = d.outputVariables();
    const TargetDeclaration *target = pass.target >= 0 ? &targets.at(pass.target) : nullptr;
    if (!target) {
        if (outputs.size() != 1 || outputs.first().location != 0 || outputs.first().type != QShaderDescription::Vec4) {
            *error = QStringLiteral("pass '%1' writes one vec4 at location 0 (the surface's colour)").arg(name);
            return false;
        }
    } else {
        // N3.1: location n is the target's attachment n, every attachment written once (a pass that leaves one alone
        // masks it with "write": false). ABI 33 (N5.4): an output past the target's attachments is refused too (Vulkan's
        // validation names every such pipeline, Undefined-Value-ShaderOutputNotConsumed): Waveform's light shaders,
        // which write colour and emission, reach the one-attachment reflection as a one-output variant of the same file
        // (a wrapper that defines the variant and includes it), while Python's one-attachment framebuffer takes both.
        const int expected = int(target->colour.size());
        if (expected == 0 && !outputs.isEmpty()) {
            *error = QStringLiteral("pass '%1' writes '%2' into target '%3', which holds a depth alone (ABI 83)")
                         .arg(name, QString::fromLatin1(outputs.first().name), QString::fromLatin1(target->name));
            return false;
        }
        bool seen[kMaxTargetColour] = {};
        for (const QShaderDescription::InOutVariable &output : outputs) {
            const bool vector = output.type == QShaderDescription::Float || output.type == QShaderDescription::Vec2
                || output.type == QShaderDescription::Vec3 || output.type == QShaderDescription::Vec4;
            if (output.location < 0 || output.location >= expected || !vector || seen[output.location]) {
                *error = QStringLiteral("pass '%1' writes '%2' at location %3: a pass on target '%4' writes one float "
                                        "vector at each of the locations 0 to %5, one per colour attachment")
                             .arg(name, QString::fromLatin1(output.name)).arg(output.location)
                             .arg(QString::fromLatin1(target->name)).arg(expected - 1);
                return false;
            }
            seen[output.location] = true;
        }
        for (int i = 0; i < expected; ++i) {
            // ABI 37 (N4.i): an attachment the pass masks ("write": false) may be left unwritten by its shader (Python's
            // passes that do not move draw with the velocity's write mask off and write no motion: the underlay, the
            // void, the trails' edges); its pipeline's write mask is empty, so nothing reaches it.
            const bool masked = i < int(pass.outputs.size()) && !pass.outputs.at(i).write;
            if (!seen[i] && !masked) {
                *error = QStringLiteral("pass '%1' writes nothing at location %2 (target '%3''s attachment '%4')")
                             .arg(name).arg(i).arg(QString::fromLatin1(target->name),
                                                   QString::fromLatin1(target->colour.at(i).name));
                return false;
            }
        }
    }
    pass.fragDepth = false;
    for (const QShaderDescription::BuiltinVariable &builtin : d.outputBuiltinVariables())
        pass.fragDepth = pass.fragDepth || builtin.type == QShaderDescription::FragDepthBuiltin;
    if (pass.fragDepth && (!target || !target->depth)) {
        *error = QStringLiteral("pass '%1' writes gl_FragDepth into a target without depth").arg(name);
        return false;
    }
    return true;
}

QRhiGraphicsPipeline::TargetBlend targetBlend(PassBlend blend)
{
    QRhiGraphicsPipeline::TargetBlend b;
    switch (blend) {
    case PassBlend::Replace:
        break; // blending off
    case PassBlend::Alpha: // straight alpha over: the target holds premultiplied colour (Spectrum's blend)
        b.enable = true;
        b.srcColor = QRhiGraphicsPipeline::SrcAlpha;
        b.dstColor = QRhiGraphicsPipeline::OneMinusSrcAlpha;
        b.srcAlpha = QRhiGraphicsPipeline::One;
        b.dstAlpha = QRhiGraphicsPipeline::OneMinusSrcAlpha;
        break;
    case PassBlend::Premultiplied:
        b.enable = true;
        b.srcColor = QRhiGraphicsPipeline::One;
        b.dstColor = QRhiGraphicsPipeline::OneMinusSrcAlpha;
        b.srcAlpha = QRhiGraphicsPipeline::One;
        b.dstAlpha = QRhiGraphicsPipeline::OneMinusSrcAlpha;
        break;
    case PassBlend::Add: // light added by its alpha; the target's alpha kept
        b.enable = true;
        b.srcColor = QRhiGraphicsPipeline::SrcAlpha;
        b.dstColor = QRhiGraphicsPipeline::One;
        b.srcAlpha = QRhiGraphicsPipeline::Zero;
        b.dstAlpha = QRhiGraphicsPipeline::One;
        break;
    case PassBlend::Additive: // N3.1: every channel added (ONE, ONE): emitted light and Bubble's ambient light
        b.enable = true;
        b.srcColor = QRhiGraphicsPipeline::One;
        b.dstColor = QRhiGraphicsPipeline::One;
        b.srcAlpha = QRhiGraphicsPipeline::One;
        b.dstAlpha = QRhiGraphicsPipeline::One;
        break;
    }
    return b;
}

bool sameBlendState(const QRhiGraphicsPipeline::TargetBlend &a, const QRhiGraphicsPipeline::TargetBlend &b)
{
    return a.enable == b.enable && a.srcColor == b.srcColor && a.dstColor == b.dstColor && a.opColor == b.opColor
        && a.srcAlpha == b.srcAlpha && a.dstAlpha == b.dstAlpha && a.opAlpha == b.opAlpha;
}

// N5.6 (ABI 47; R-256): a pass writing one attachment with blending off beside one with it on is refused on every
// backend, so a program means the same everywhere: Qt's OpenGL backend leaves the unblended attachment's blend factors
// stale (the last pipeline's), and Extruded Bubble's backdrop kept its scene's alpha 0 so. A replace beside a blend is
// declared as an enabled ONE, ZERO blend. A masked attachment writes nothing and counts as neither.
QString mixedBlendRefusal(const QList<PassOutput> &outputs, const QByteArray &pass, const char *which)
{
    int on = -1;
    int off = -1;
    for (int a = 0; a < int(outputs.size()); ++a) {
        if (!outputs.at(a).write)
            continue;
        int &first = outputBlend(outputs.at(a)).enable ? on : off;
        if (first < 0)
            first = a;
    }
    if (on < 0 || off < 0)
        return QString();
    return QStringLiteral("mixed blend: pass '%1'%2 writes attachment %3 with blending off beside attachment %4 with "
                          "it on (OpenGL draws the first with stale blend factors); declare its replace as an enabled "
                          "one, zero blend").arg(QString::fromLatin1(pass), QLatin1String(which)).arg(off).arg(on);
}

// N3.2 (D15 point 1): a blend value, a preset's name or a full declaration.
bool parseBlendValue(const QJsonValue &value, PassBlend *preset, bool *custom,
                     QRhiGraphicsPipeline::TargetBlend *state)
{
    if (value.isObject()) {
        *custom = true;
        *preset = PassBlend::Replace;
        return parseBlendObject(value, state);
    }
    *custom = false;
    return parsePassBlend(value.toString(), preset);
}

// N3.1: a pass's "attachments" ([{"write"?: bool, "blend"?: name}], one per colour attachment of its target) and
// "depth" ({"test": name, "write"?: bool}, on a target with depth); the defaults when absent.
bool parsePassTargetState(const QJsonObject &o, ModePass &pass, const QList<TargetDeclaration> &targets, QString *error)
{
    const QString label = QString::fromLatin1(pass.name);
    const TargetDeclaration *target = pass.target >= 0 ? &targets.at(pass.target) : nullptr;
    const int count = target ? int(target->colour.size()) : 1;
    pass.outputs.clear();
    for (int i = 0; i < count; ++i) {
        PassOutput output { true, pass.blend };
        output.custom = pass.customBlend;             // N3.2
        output.customBlend = pass.blendState;
        pass.outputs.append(output);
    }
    const QJsonValue attachments = o.value(QStringLiteral("attachments"));
    if (!attachments.isUndefined()) {
        const QJsonArray list = attachments.toArray();
        if (!target || !attachments.isArray() || list.size() != count) {
            *error = QStringLiteral("pass '%1': \"attachments\" is one {\"write\"?: true or false, \"blend\"?: replace, "
                                    "alpha, premultiplied or add} per colour attachment of its scene target")
                         .arg(label);
            return false;
        }
        for (int i = 0; i < count; ++i) {
            const QJsonObject a = list.at(i).toObject();
            const QJsonValue write = a.value(QStringLiteral("write"));
            const QJsonValue blend = a.value(QStringLiteral("blend"));
            int keys = 0;
            keys += write.isUndefined() ? 0 : 1;
            keys += blend.isUndefined() ? 0 : 1;
            PassOutput &output = pass.outputs[i];
            if (!list.at(i).isObject() || a.size() != keys || (!write.isUndefined() && !write.isBool())
                || (!blend.isUndefined()
                    && !parseBlendValue(blend, &output.blend, &output.custom, &output.customBlend))) {
                *error = QStringLiteral("pass '%1': attachment %2 is {\"write\"?: true or false, \"blend\"?: replace, "
                                        "alpha, premultiplied or add}").arg(label).arg(i);
                return false;
            }
            output.write = write.toBool(true);
        }
    }
    const QJsonValue depth = o.value(QStringLiteral("depth"));
    if (!depth.isUndefined()) {
        const QJsonObject d = depth.toObject();
        const QJsonValue write = d.value(QStringLiteral("write"));
        // ABI 83 (N4.h): "bias": [constant, slope], the pipeline's own (a constant in the depth format's steps, a whole
        // number, and a factor of the triangle's depth slope), on a pass that writes the depth.
        const QJsonValue bias = d.value(QStringLiteral("bias"));
        const QJsonArray biases = bias.toArray();
        const bool biasOk = bias.isUndefined()
            || (bias.isArray() && biases.size() == 2 && biases.at(0).isDouble() && biases.at(1).isDouble()
                && biases.at(0).toDouble() == std::floor(biases.at(0).toDouble())
                && std::fabs(biases.at(0).toDouble()) <= 16777216.0 && std::fabs(biases.at(1).toDouble()) <= 64.0
                && write.toBool(false));
        const bool ok = depth.isObject() && biasOk
            && d.size() == 1 + (write.isUndefined() ? 0 : 1) + (bias.isUndefined() ? 0 : 1)
            && parseDepthTest(d.value(QStringLiteral("test")).toString(), &pass.depthTest)
            && (write.isUndefined() || write.isBool());
        if (!ok || !target || !target->depth) {
            *error = QStringLiteral("pass '%1': \"depth\" is {\"test\": none, never, less, equal, less_equal, greater, "
                                    "not_equal, greater_equal or always, \"write\"?: true or false, \"bias\"?: [a whole "
                                    "number, a slope within 64] where it writes}, on a scene target with depth")
                         .arg(label);
            return false;
        }
        pass.depthWrite = write.toBool(false);
        pass.depthBias = bias.isUndefined() ? 0 : int(biases.at(0).toDouble());
        pass.depthSlopeBias = bias.isUndefined() ? 0.0f : float(biases.at(1).toDouble());
        if (pass.depthTest == DepthTest::None && pass.depthWrite) {
            *error = QStringLiteral("pass '%1' writes depth with no test (a depth write needs a test; 'always' writes "
                                    "everywhere)").arg(label);
            return false;
        }
    }
    if (target && target->depthOnly() && !pass.depthWrite) {
        *error = QStringLiteral("pass '%1' draws into target '%2', which holds a depth alone, and writes none (ABI 83)")
                     .arg(label, QString::fromLatin1(target->name));
        return false;
    }
    return true;
}

// N3.1: a sampler's scene-target texture, checked against the declared targets and marked as read; capture reads are
// checked once every capture step is known.
bool checkTargetSampler(const ModePass &pass, const PassSampler &s, QList<TargetDeclaration> &targets, QString *error)
{
    const QString label = QString::fromLatin1(pass.name);
    const qsizetype dot = s.texture.indexOf('.');
    const QByteArray targetName = s.texture.left(dot);
    const QByteArray attachment = s.texture.mid(dot + 1);
    int index = -1;
    for (int i = 0; i < int(targets.size()); ++i) {
        if (targets.at(i).name == targetName)
            index = i;
    }
    if (index < 0) {
        *error = QStringLiteral("pass '%1': the sampler '%2' reads '%3': no target '%4' is declared")
                     .arg(label, QString::fromLatin1(s.name), QString::fromLatin1(s.texture),
                          QString::fromLatin1(targetName));
        return false;
    }
    TargetDeclaration &t = targets[index];
    const bool capture = attachment == "capture_colour" || attachment == "capture_depth";
    // ABI 33: a mipped target's colour attachments have their levels (a defocus layer's are refused once the steps are
    // known: ModeProgram::fromJson); a depth, a capture and any other target's texture have none.
    // ABI 42: a cube target's attachment has its levels too (its prefilter step makes them).
    // ABI 42: a cube always holds its prefiltered chain (its colour), so only its depth refuses mips.
    if (s.mips != SamplerMips::None
        && (t.cube ? attachment == "depth" : (!t.mips || capture || attachment == "depth"))) {
        *error = QStringLiteral("pass '%1': the sampler '%2' reads mips of '%3', which has none (a scene target's colour "
                                "attachments have levels only when it is declared with \"mips\": true)")
                     .arg(label, QString::fromLatin1(s.name), QString::fromLatin1(s.texture));
        return false;
    }
    if (capture) {
        t.captureDepthRead = t.captureDepthRead || attachment == "capture_depth";
        return true;                          // checked against the capture steps after every pass
    }
    if (index == pass.target) {
        *error = QStringLiteral("pass '%1': the sampler '%2' reads '%3', an attachment of the target the pass draws "
                                "into (a capture step copies what the passes drew so far)")
                     .arg(label, QString::fromLatin1(s.name), QString::fromLatin1(s.texture));
        return false;
    }
    if (attachment == "depth") {
        if (!t.depth) {
            *error = QStringLiteral("pass '%1': the sampler '%2' reads the depth of target '%3', which has none")
                         .arg(label, QString::fromLatin1(s.name), QString::fromLatin1(targetName));
            return false;
        }
        if (s.compare != SamplerCompare::None && (t.samples != 1 || t.cube)) {
            // ABI 83: a multisampled depth is read through its nearest resolve, a colour (R32F) nothing compares.
            *error = QStringLiteral("pass '%1': the sampler '%2' compares the depth of target '%3', which is not a "
                                    "single-sampled 2D target").arg(label, QString::fromLatin1(s.name),
                                                                    QString::fromLatin1(targetName));
            return false;
        }
        t.depthRead = true;
        t.depthSampled = true;
        return true;
    }
    const int colour = t.colourIndex(attachment);
    if (colour < 0) {
        *error = QStringLiteral("pass '%1': the sampler '%2' reads '%3': target '%4' has no attachment '%5'")
                     .arg(label, QString::fromLatin1(s.name), QString::fromLatin1(s.texture),
                          QString::fromLatin1(targetName), QString::fromLatin1(attachment));
        return false;
    }
    t.colour[colour].read = true;
    return true;
}

// ------------------------------------------------------------------------------------------------- N3.2 (D15)

int inputComponents(QShaderDescription::VariableType type)
{
    switch (type) {
    case QShaderDescription::Float: return 1;
    case QShaderDescription::Vec2: return 2;
    case QShaderDescription::Vec3: return 3;
    case QShaderDescription::Vec4: return 4;
    default: return 0;
    }
}

template <typename T>
bool sameShaderDeclarations(const QList<T> &left, const QList<T> &right)
{
    return std::is_permutation(left.cbegin(), left.cend(), right.cbegin(), right.cend());
}

bool sameStorageInterface(QShaderDescription::StorageBlock left, QShaderDescription::StorageBlock right)
{
    // The block name identifies the resource; its GLSL instance alias is local to each shader. QRhi binds
    // storage by descriptor binding, not this alias. Keep every other field under Qt's deep equality.
    left.instanceName.clear();
    right.instanceName.clear();
    return left == right;
}

// Alternate packs share resource bindings and user inputs. Qt's equality includes nested member layouts,
// descriptor sets and storage qualifiers; top-level declaration order does not change the interface. Outputs
// are checked by the caller: batched vertex forms agree, whereas sorted fragments write their owner's outputs.
// Input built-ins and arbitrary shader semantics are outside this resource/interface check.
const char *shaderInterfaceDifference(const QShaderDescription &a, const QShaderDescription &b)
{
    const auto aUniforms = a.uniformBlocks();
    const auto bUniforms = b.uniformBlocks();
    if (!std::is_permutation(aUniforms.cbegin(), aUniforms.cend(), bUniforms.cbegin(), bUniforms.cend(), sameUniformInterface))
        return "uniform blocks";
    const auto aStorage = a.storageBlocks();
    const auto bStorage = b.storageBlocks();
    if (!std::is_permutation(aStorage.cbegin(), aStorage.cend(), bStorage.cbegin(), bStorage.cend(), sameStorageInterface))
        return "storage blocks";
    if (!sameShaderDeclarations(a.combinedImageSamplers(), b.combinedImageSamplers()))
        return "samplers";
    if (!sameShaderDeclarations(a.inputVariables(), b.inputVariables()))
        return "inputs";
    if (!sameShaderDeclarations(a.separateImages(), b.separateImages()))
        return "separate images";
    if (!sameShaderDeclarations(a.separateSamplers(), b.separateSamplers()))
        return "separate samplers";
    if (!sameShaderDeclarations(a.storageImages(), b.storageImages()))
        return "storage images";
    if (!sameShaderDeclarations(a.pushConstantBlocks(), b.pushConstantBlocks()))
        return "push constants";
    return nullptr;
}

const char *vertexInterfaceDifference(const QShaderDescription &a, const QShaderDescription &b)
{
    if (const char *difference = shaderInterfaceDifference(a, b))
        return difference;
    if (!sameShaderDeclarations(a.outputVariables(), b.outputVariables())
        || !sameShaderDeclarations(a.outputBuiltinVariables(), b.outputBuiltinVariables()))
        return "outputs";
    return nullptr;
}

// A geometry pass binds a union of vertex/fragment resources. Only the identities used by both stages must
// have the same interface; a resource used by one stage alone remains legal. The pack-local names above do
// not change the shared buffer layout. Admission precedes selection of either stage's layout for packing.
const char *sharedStageInterfaceDifference(const QShaderDescription &vertex, const QShaderDescription &fragment)
{
    for (const auto &a : vertex.uniformBlocks()) {
        for (const auto &b : fragment.uniformBlocks()) {
            if (a.blockName == b.blockName && !sameUniformInterface(a, b))
                return "uniform blocks";
        }
    }
    for (const auto &a : vertex.storageBlocks()) {
        for (const auto &b : fragment.storageBlocks()) {
            if (a.blockName == b.blockName && !sameStorageInterface(a, b))
                return "storage blocks";
        }
    }
    for (const auto &a : vertex.combinedImageSamplers()) {
        for (const auto &b : fragment.combinedImageSamplers()) {
            if (a.name == b.name && !(a == b))
                return "samplers";
        }
    }
    return nullptr;
}

// A pass with its own vertex stage (mode_program.h's header): the pass's block in either stage or both (the same block),
// the conventions block, samplers and storage in either stage, bound by name; the vertex stage's float inputs (bound at
// the build to its mesh's and instance source's attributes by name); the fragment's inputs carried by the vertex stage's
// outputs at the same locations; the fragment's outputs as any pass's (checkPassOutputs). ABI 95: a mesh shader pass
// without a vertex stage has the fragment's pack alone, which declares what its mesh stages read (checkMeshStages).
bool checkGeometryPass(ModePass &pass, const QList<TargetDeclaration> &targets, QString *error)
{
    const QString name = QString::fromLatin1(pass.name);
    if (pass.ownVertex()
        && (pass.vertex.stage() != QShader::VertexStage
            || (pass.vertexDrawParameters.isValid() && pass.vertexDrawParameters.stage() != QShader::VertexStage))) {
        *error = QStringLiteral("pass '%1': its vertex pack (and a batched pass's draw-parameters pack) is a vertex "
                                "shader").arg(name);
        return false;
    }
    const QShaderDescription f = pass.fragment.description();
    const QShaderDescription v = pass.ownVertex() ? pass.vertex.description() : QShaderDescription();
    if (!checkResourceDescriptors(v, name, error) || !checkResourceDescriptors(f, name, error))
        return false;
    if (const char *difference = sharedStageInterfaceDifference(v, f)) {
        *error = QStringLiteral("pass '%1': its vertex and fragment stages declare different shared %2 "
                                "(one resource layout serves both)").arg(name, QLatin1String(difference));
        return false;
    }
    if (pass.vertexDrawParameters.isValid()) {
        if (const char *difference = vertexInterfaceDifference(v, pass.vertexDrawParameters.description())) {
            *error = QStringLiteral("pass '%1': its draw-parameters pack has different %2 from its plain vertex pack "
                                    "(one interface serves both)").arg(name, QLatin1String(difference));
            return false;
        }
    }
    struct Stage
    {
        const QShaderDescription *d;
        int flag;
    };
    const Stage stages[2] = { { &v, int(QRhiShaderResourceBinding::VertexStage) },
                              { &f, int(QRhiShaderResourceBinding::FragmentStage) } };
    QByteArray own;
    int ownBinding = -1;
    int ownSize = 0;
    pass.blockStages = 0;
    pass.conventionsStages = 0;
    pass.conventions = false;
    for (const Stage &s : stages) {
        for (const QShaderDescription::UniformBlock &block : s.d->uniformBlocks()) {
            if (block.blockName == kConventionsBlock) {
                pass.conventionsStages |= s.flag;
                pass.conventions = true;
                continue;
            }
            if (block.binding < 0 || block.binding == kConventionsBinding) {
                *error = QStringLiteral("pass '%1': block '%2' is at binding %3 (17 is the conventions block's)")
                             .arg(name, QString::fromLatin1(block.blockName)).arg(block.binding);
                return false;
            }
            if (own.isEmpty()) {
                own = block.blockName;
                ownBinding = block.binding;
                ownSize = block.size;
            } else if (block.blockName != own || block.binding != ownBinding || block.size != ownSize) {
                *error = QStringLiteral("pass '%1' declares the blocks '%2' and '%3': a pass has one block of its own, "
                                        "the same in both stages").arg(name, QString::fromLatin1(own),
                                                                       QString::fromLatin1(block.blockName));
                return false;
            }
            pass.blockStages |= s.flag;
        }
        if (!s.d->separateImages().isEmpty() || !s.d->separateSamplers().isEmpty() || !s.d->storageImages().isEmpty()
            || !s.d->pushConstantBlocks().isEmpty()) {
            *error = QStringLiteral("pass '%1' declares a separate texture or sampler, a storage image or a push constant: "
                                    "that is a primitive with its own C++, not pass data").arg(name);
            return false;
        }
    }
    // Storage, read only, bound by name to a storage stream.
    for (PassStorage &st : pass.storage) {
        st.binding = -1;
        st.stages = 0;
    }
    for (const Stage &s : stages) {
        for (const QShaderDescription::StorageBlock &block : s.d->storageBlocks()) {
            if (!block.qualifierFlags.testFlag(QShaderDescription::QualifierReadOnly)) {
                *error = QStringLiteral("pass '%1': storage block '%2' is not readonly (geometry binds read-only storage)")
                             .arg(name, QString::fromLatin1(block.blockName));
                return false;
            }
            PassStorage *bound = nullptr;
            for (PassStorage &st : pass.storage) {
                if (st.name == block.blockName)
                    bound = &st;
            }
            if (!bound) {
                *error = QStringLiteral("unbound: pass '%1' reads the buffer block '%2', which its program binds to no "
                                        "storage stream").arg(name, QString::fromLatin1(block.blockName));
                return false;
            }
            if (block.binding < 0 || block.binding == kConventionsBinding || block.binding == ownBinding
                || (bound->binding >= 0 && bound->binding != block.binding)) {
                *error = QStringLiteral("pass '%1': the buffer block '%2' is at binding %3 (17 is the conventions "
                                        "block's, %4 its own block's)").arg(name, QString::fromLatin1(block.blockName))
                             .arg(block.binding).arg(ownBinding);
                return false;
            }
            bound->binding = block.binding;
            bound->stages |= s.flag;
        }
    }
    for (const PassStorage &st : pass.storage) {
        if (st.binding < 0) {
            *error = QStringLiteral("unknown: pass '%1' binds the buffer block '%2', which its shaders do not declare")
                         .arg(name, QString::fromLatin1(st.name));
            return false;
        }
        for (const PassStorage &other : pass.storage) {
            if (&other != &st && other.binding == st.binding) {
                *error = QStringLiteral("pass '%1': storage blocks '%2' and '%3' share binding %4 (doubly bound)")
                             .arg(name, QString::fromLatin1(st.name), QString::fromLatin1(other.name)).arg(st.binding);
                return false;
            }
        }
    }
    // Samplers in either stage, each bound by name once.
    for (PassSampler &smp : pass.samplers) {
        smp.binding = -1;
        smp.stages = 0;
        for (const Stage &s : stages) {
            for (const QShaderDescription::InOutVariable &image : s.d->combinedImageSamplers()) {
                if (image.name != smp.name)
                    continue;
                if ((image.type != QShaderDescription::Sampler2D && image.type != QShaderDescription::Sampler3D
                     && image.type != QShaderDescription::SamplerCube)
                    || (smp.binding >= 0 && smp.binding != image.binding)) {
                    *error = QStringLiteral("pass '%1': the sampler '%2' is not one sampler2D (or sampler3D, or "
                                            "samplerCube) at one binding").arg(name, QString::fromLatin1(smp.name));
                    return false;
                }
                smp.dimensions = samplerDimensions(image.type); // N3.3 (ABI 42: a cube), checked later
                smp.binding = image.binding;
                smp.stages |= s.flag;
            }
        }
        if (smp.binding < 0) {
            *error = QStringLiteral("unknown: pass '%1' binds the sampler '%2', which its shaders do not declare")
                         .arg(name, QString::fromLatin1(smp.name));
            return false;
        }
        bool clash = smp.binding == kConventionsBinding || smp.binding == ownBinding;
        for (const PassStorage &st : pass.storage)
            clash = clash || st.binding == smp.binding;
        for (const PassSampler &other : pass.samplers)
            clash = clash || (&other != &smp && other.binding == smp.binding);
        if (clash) {
            *error = QStringLiteral("pass '%1': the sampler '%2' shares binding %3 (doubly bound)")
                         .arg(name, QString::fromLatin1(smp.name)).arg(smp.binding);
            return false;
        }
    }
    for (const Stage &s : stages) {
        for (const QShaderDescription::InOutVariable &image : s.d->combinedImageSamplers()) {
            bool bound = false;
            for (const PassSampler &smp : pass.samplers)
                bound = bound || smp.name == image.name;
            if (!bound) {
                *error = QStringLiteral("unbound: pass '%1' samples '%2', which its program binds to no texture")
                             .arg(name, QString::fromLatin1(image.name));
                return false;
            }
        }
    }
    // The vertex stage's inputs, float vectors bound by name at the build.
    pass.inputs.clear();
    for (const QShaderDescription::InOutVariable &input : v.inputVariables()) {
        const int components = inputComponents(input.type);
        if (components == 0 || input.location < 0) {
            *error = QStringLiteral("pass '%1': the vertex input '%2' is not a float, vec2, vec3 or vec4 at a location")
                         .arg(name, QString::fromLatin1(input.name));
            return false;
        }
        pass.inputs.append(PassInput { input.name, input.location, components });
    }
    if (pass.inputs.size() > kMaxPassInputs) {
        *error = QStringLiteral("pass '%1' reads more than %2 vertex inputs").arg(name).arg(kMaxPassInputs);
        return false;
    }
    // The fragment's inputs: the vertex stage's outputs at the same locations, of the same types.
    for (const QShaderDescription::InOutVariable &in : f.inputVariables()) {
        bool carried = !pass.ownVertex();     // ABI 95: the mesh stage's, which checkMeshStages asks
        for (const QShaderDescription::InOutVariable &out : v.outputVariables())
            carried = carried || (out.location == in.location && out.type == in.type);
        if (!carried) {
            *error = QStringLiteral("pass '%1': the fragment reads '%2' at location %3, which its vertex stage does not "
                                    "write there with that type").arg(name, QString::fromLatin1(in.name)).arg(in.location);
            return false;
        }
    }
    pass.uv = PassUv::None;
    if (!checkPassOutputs(pass, targets, f, error))
        return false;
    if (!own.isEmpty()) {
        pass.block = BlockLayout::reflect((pass.blockStages & int(QRhiShaderResourceBinding::FragmentStage)) ? pass.fragment
                                                                                                           : pass.vertex,
                                          own);
    }
    if (pass.batched()) {
        const BlockMember *batch = pass.block.valid() ? pass.block.member(kBatchMember) : nullptr;
        if (!batch || batch->count != 1
            || (batch->type != QShaderDescription::Int && batch->type != QShaderDescription::Uint)) {
            *error = QStringLiteral("pass '%1' is batched: its block declares an int %2 (its plain pack's batch, D15 "
                                    "point 6)").arg(name, QLatin1String(kBatchMember));
            return false;
        }
    }
    return true;
}

// ABI 95: "depth_first": why this pass cannot draw its depth alone and then only what stood (empty: it can). The colour
// is drawn where the depth is equal, so both runs must reach the same bits, and what the depth hides must not matter.
QString depthFirstRefusal(const ModePass &pass, const MeshFragmentInfo &shaded)
{
    if ((pass.depthTest != DepthTest::Less && pass.depthTest != DepthTest::LessOrEqual) || !pass.depthWrite)
        return QStringLiteral("a depth test less or less_equal that writes");
    for (const PassOutput &output : pass.outputs) {
        if (output.write && (output.custom ? output.customBlend.enable : output.blend != PassBlend::Replace))
            return QStringLiteral("every attachment it writes replaced, not blended");
    }
    if (!pass.meshInfo.invariant)
        return QStringLiteral("a mesh stage whose gl_Position is invariant (out gl_MeshPerVertexEXT { invariant vec4 "
                              "gl_Position; } gl_MeshVerticesEXT[];)");
    if (pass.fragDepth || shaded.writesDepth || (shaded.discards && !shaded.testsEarly))
        return QStringLiteral("a fragment stage that leaves the depth alone: no gl_FragDepth, and no discard or "
                              "gl_SampleMask without early_fragment_tests");
    return QString();
}

// ABI 86 (N6.7): a pass's mesh and task stages (mesh_shader_pass.h): each the stage it is given as, reading only the
// uniform blocks, storage and (ABI 95) textures the pass's packs declare, the mesh stage writing every location the
// fragment reads, once a triangle where "per_triangle" says so and nowhere else.
bool checkMeshStages(ModePass &pass, QString *error)
{
    if (!pass.meshShader())
        return true;
    const QString label = QStringLiteral("pass '%1': ").arg(QString::fromLatin1(pass.name));
    QString why;
    MeshFragmentInfo shaded;
    if (!readMeshStage(pass.meshStage, false, &pass.meshInfo, &why)
        || (!pass.taskStage.isEmpty() && !readMeshStage(pass.taskStage, true, &pass.taskInfo, &why))
        || !readMeshFragment(pass.fragment.shader(QShaderKey(QShader::SpirvShader, QShaderVersion(100))).shader(),
                             &shaded, &why)) {
        *error = label + why;
        return false;
    }
    for (const MeshStageInfo *stage : { &pass.meshInfo, &pass.taskInfo }) {
        for (const int binding : stage->uniforms) {
            if (!(pass.block.valid() && binding == pass.block.binding())
                && !(pass.conventions && binding == kConventionsBinding)) {
                *error = label + QStringLiteral("its %1 stage reads a uniform block at binding %2, which its packs do not "
                                                "declare").arg(stage->task ? "task" : "mesh").arg(binding);
                return false;
            }
        }
        for (const int binding : stage->storage) {
            const bool declared = std::any_of(pass.storage.cbegin(), pass.storage.cend(),
                                              [binding](const PassStorage &st) { return st.binding == binding; });
            if (!declared) {
                *error = label + QStringLiteral("its %1 stage reads storage at binding %2, which its packs do not declare")
                                     .arg(stage->task ? "task" : "mesh").arg(binding);
                return false;
            }
        }
        for (const MeshTexture &texture : stage->textures) {
            const auto same = [&texture](const PassSampler &s) { return s.binding == texture.binding; };
            const auto declared = std::find_if(pass.samplers.cbegin(), pass.samplers.cend(), same);
            if (declared == pass.samplers.cend()) {
                *error = label + QStringLiteral("its %1 stage reads a texture at binding %2, which its packs do not "
                                                "declare").arg(stage->task ? "task" : "mesh").arg(texture.binding);
                return false;
            }
            if (declared->dimensions != texture.dimensions
                || (declared->compare != SamplerCompare::None) != texture.compares) {
                *error = label + QStringLiteral("its %1 stage reads the sampler '%2' as another kind than its packs do")
                                     .arg(stage->task ? "task" : "mesh").arg(QString::fromLatin1(declared->name));
                return false;
            }
        }
    }
    const QList<QShaderDescription::InOutVariable> read = pass.fragment.description().inputVariables();
    for (const QByteArray &name : std::as_const(pass.perTriangle)) {
        if (std::none_of(read.cbegin(), read.cend(), [&name](const auto &in) { return in.name == name; })) {
            *error = label + QStringLiteral("\"per_triangle\" names '%1', which its fragment does not read")
                                 .arg(QString::fromLatin1(name));
            return false;
        }
    }
    for (const QShaderDescription::InOutVariable &in : read) {
        const QString what = QString::fromLatin1(in.name);
        if (!pass.meshInfo.outputs.contains(in.location)) {
            *error = label + QStringLiteral("the fragment reads '%1' at location %2, which its mesh stage does not write")
                                 .arg(what).arg(in.location);
            return false;
        }
        // ABI 95: one value a triangle, said alike by the program, the mesh stage and the fragment.
        const bool asked = pass.perTriangle.contains(in.name);
        const bool written = pass.meshInfo.perTriangle.contains(in.location);
        const bool taken = shaded.perTriangle.contains(in.location);
        if (asked != written || asked != taken) {
            const QString stage = written == asked ? QStringLiteral("fragment") : QStringLiteral("mesh");
            *error = label + (asked ? QStringLiteral("\"per_triangle\" names '%1', and its %2 stage has it for each "
                                                     "vertex")
                                    : QStringLiteral("its %2 stage has '%1' for each triangle, and \"per_triangle\" "
                                                     "does not name it")).arg(what, stage);
            return false;
        }
    }
    if (pass.depthFirst && !(why = depthFirstRefusal(pass, shaded)).isEmpty()) {
        *error = label + QStringLiteral("\"depth_first\" needs ") + why;
        return false;
    }
    return true;
}

const char *const kTopologyNames[] = { "triangles", "triangle_strip" };
const char *const kCullNames[] = { "none", "back", "front" };

// The geometry keys of a pass (mode_program.h's header). `vertex`: the pass declared "vertex": true. ABI 95: a mesh
// shader pass without one has its triangles from its mesh stage and declares only storage, "cull" and "front_face".
bool parseGeometry(const QJsonObject &o, ModePass &pass, bool vertex, QString *error)
{
    static const QStringList keys = { QStringLiteral("topology"), QStringLiteral("vertices"), QStringLiteral("instances"),
                                      QStringLiteral("first_vertex"), QStringLiteral("mesh"),
                                      QStringLiteral("instance_from"), QStringLiteral("storage"), QStringLiteral("cull"),
                                      QStringLiteral("front_face"), QStringLiteral("indirect"),
                                      QStringLiteral("draw_count"), QStringLiteral("batches"),
                                      QStringLiteral("batch_count") };
    const QString label = QString::fromLatin1(pass.name);
    const bool alone = !vertex && pass.meshShader();
    static const QStringList aloneKeys = { QStringLiteral("storage"), QStringLiteral("cull"),
                                           QStringLiteral("front_face") };
    bool any = false;
    for (const QString &key : keys)
        any = any || (o.contains(key) && !(alone && aloneKeys.contains(key)));
    if (!vertex) {
        if (any) {
            *error = QStringLiteral("pass '%1' declares geometry without its own vertex stage (\"vertex\": true)")
                         .arg(label);
            return false;
        }
        if (!alone)
            return true;
    }
    const QString bad = QStringLiteral("pass '%1': ").arg(label);
    const int topology = nameIndex(o.value(QStringLiteral("topology")).toString(QStringLiteral("triangles")),
                                   kTopologyNames, 2);
    const int cull = nameIndex(o.value(QStringLiteral("cull")).toString(QStringLiteral("none")), kCullNames, 3);
    if (topology < 0 || cull < 0) {
        *error = bad + QStringLiteral("\"topology\" is triangles or triangle_strip (points are refused: instanced quads, "
                                      "D5.6 row 11), \"cull\" none, back or front");
        return false;
    }
    pass.topology = PassTopology(topology);
    pass.cull = PassCull(cull);
    pass.mesh = o.value(QStringLiteral("mesh")).toString().toLatin1();
    pass.instanceFrom = o.value(QStringLiteral("instance_from")).toString().toLatin1();
    if ((o.contains(QStringLiteral("mesh")) && !passName(pass.mesh))
        || (o.contains(QStringLiteral("instance_from")) && !passName(pass.instanceFrom))) {
        *error = bad + QStringLiteral("\"mesh\" and \"instance_from\" name a mesh or a stream (identifiers)");
        return false;
    }
    const QJsonValue vertices = o.value(QStringLiteral("vertices"));
    if (!alone && (vertices.isUndefined() ? pass.mesh.isEmpty()
                                          : !parseDrawCount(vertices, !pass.mesh.isEmpty(), &pass.vertices))) {
        *error = bad + QStringLiteral("\"vertices\" is a number, \"mesh\" (with a mesh) or a name the record or the "
                                     "settings fill");
        return false;
    }
    if (!alone && vertices.isUndefined())
        pass.vertices.kind = DrawCount::Kind::Mesh;
    // Instances: 1 without an instance source; with one, its count by default ("mesh": a mesh's instance stream's, or an
    // instance stream's records).
    pass.instances.number = 1;
    if (!pass.instanceFrom.isEmpty())
        pass.instances.kind = DrawCount::Kind::Mesh;
    if (o.contains(QStringLiteral("instances"))
        && !parseDrawCount(o.value(QStringLiteral("instances")), !pass.instanceFrom.isEmpty(), &pass.instances)) {
        *error = bad + QStringLiteral("\"instances\" is a number, a name the record or the settings fill, or \"mesh\" "
                                     "(the instance source's count)");
        return false;
    }
    if (o.contains(QStringLiteral("first_vertex"))) {
        DrawCount first;
        if (!parseDrawCount(o.value(QStringLiteral("first_vertex")), false, &first)
            || first.kind != DrawCount::Kind::Number) {
            *error = bad + QStringLiteral("\"first_vertex\" is a number");
            return false;
        }
        pass.firstVertex = first.number;
    }
    const QJsonValue front = o.value(QStringLiteral("front_face"));
    const QString frontText = front.toString(QStringLiteral("ccw"));
    if (frontText == QLatin1String("ccw") || frontText == QLatin1String("cw")) {
        pass.frontClockwise = frontText == QLatin1String("cw");
    } else if (!parseDrawCount(front, false, &pass.frontSelector) || pass.frontSelector.kind != DrawCount::Kind::Named) {
        *error = bad + QStringLiteral("\"front_face\" is ccw, cw or a name choosing per record (0 ccw, 1 cw)");
        return false;
    }
    const QJsonValue storage = o.value(QStringLiteral("storage"));
    if (!storage.isUndefined()) {
        if (!storage.isArray() || storage.toArray().size() > kMaxPassStorage) {
            *error = bad + QStringLiteral("\"storage\" is at most %1 {\"name\": a buffer block, \"stream\": a storage "
                                          "stream}").arg(kMaxPassStorage);
            return false;
        }
        for (const QJsonValue &entry : storage.toArray()) {
            const QJsonObject s = entry.toObject();
            PassStorage st;
            st.name = s.value(QStringLiteral("name")).toString().toLatin1();
            st.stream = s.value(QStringLiteral("stream")).toString().toLatin1();
            bool twice = false;
            for (const PassStorage &earlier : pass.storage)
                twice = twice || earlier.name == st.name;
            if (!entry.isObject() || s.size() != 2 || !shaderIdentifier(st.name) || !passName(st.stream) || twice) {
                *error = bad + QStringLiteral("a storage binding is {\"name\": a buffer block named once, \"stream\": a "
                                              "storage stream}");
                return false;
            }
            pass.storage.append(st);
        }
    }
    pass.indirect = o.value(QStringLiteral("indirect")).toString().toLatin1();
    pass.batches = o.value(QStringLiteral("batches")).toString().toLatin1();
    if (o.contains(QStringLiteral("indirect"))
        && (!passName(pass.indirect) || !parseDrawCount(o.value(QStringLiteral("draw_count")), false, &pass.drawCount))) {
        *error = bad + QStringLiteral("\"indirect\" names an indirect stream, with \"draw_count\" (a number or a name)");
        return false;
    }
    if (o.contains(QStringLiteral("batches"))
        && (!passName(pass.batches) || !parseDrawCount(o.value(QStringLiteral("batch_count")), false, &pass.batchCount)
            || pass.batchCount.kind != DrawCount::Kind::Named)) {
        *error = bad + QStringLiteral("\"batches\" names the record's u32 {first, count} pairs, with \"batch_count\" (the "
                                     "record field or setting holding how many)");
        return false;
    }
    if (o.contains(QStringLiteral("draw_count")) != o.contains(QStringLiteral("indirect"))
        || o.contains(QStringLiteral("batch_count")) != o.contains(QStringLiteral("batches"))
        || (pass.batched() && (!pass.indirect.isEmpty() || o.contains(QStringLiteral("instances"))
                               || !pass.instanceFrom.isEmpty()))) {
        *error = bad + QStringLiteral("a pass draws directly, indirectly (\"indirect\" with \"draw_count\") or batched "
                                     "(\"batches\" with \"batch_count\"; its instances come from storage, never "
                                     "\"instances\" or \"instance_from\")");
        return false;
    }
    if (pass.batched() && pass.vertices.kind == DrawCount::Kind::Mesh && pass.mesh.isEmpty()) {
        *error = bad + QStringLiteral("a batched pass's \"vertices\" is a number or a name");
        return false;
    }
    return true;
}

QJsonValue drawCountJson(const DrawCount &count)
{
    return count.toJson();
}

// ------------------------------------------------------------------------------------------------- N3.3 (D16)

// A compute entry's keys (mode_program.h's header): its trigger, its groups, its bindings; its samplers as any pass's.
bool parseComputeEntry(const QJsonObject &o, ModePass &pass, QString *error)
{
    static const QStringList allowed = { QStringLiteral("name"), QStringLiteral("compute"), QStringLiteral("trigger"),
                                         QStringLiteral("groups"), QStringLiteral("bindings"),
                                         QStringLiteral("samplers"), QStringLiteral("readback") }; // ABI 42
    const QString label = QString::fromLatin1(pass.name);
    bool known = true;
    for (auto it = o.begin(); it != o.end(); ++it)
        known = known && allowed.contains(it.key());
    if (!known || !passName(pass.name) || o.value(QStringLiteral("compute")) != QJsonValue(true)) {
        *error = QStringLiteral("compute entry '%1' is {\"name\", \"compute\": true, \"trigger\"?: \"frame\", "
                                "\"draw\" (ABI 37) or {\"field\"}, \"groups\": [x, y, z] or {\"over\": a resource}, "
                                "\"bindings\": [...], \"samplers\"?: [...]}").arg(label);
        return false;
    }
    if (o.contains(QStringLiteral("trigger")) && !parseComputeTrigger(o.value(QStringLiteral("trigger")), &pass.trigger)) {
        *error = QStringLiteral("compute entry '%1': \"trigger\" is \"frame\", \"draw\" (ABI 37), \"once\" (ABI 42) or "
                                "{\"field\": a record u32 scalar}").arg(label);
        return false;
    }
    if (o.contains(QStringLiteral("readback"))) {
        // ABI 42 (N5.6): the one named exception to "nothing in the product reads storage back": a "once" entry's
        // results buffer, read once after its dispatch (the bindings' check below: the entry writes it).
        pass.readback = o.value(QStringLiteral("readback")).toString().toLatin1();
        if (!passName(pass.readback) || pass.trigger.kind != ComputeTrigger::Kind::Once) {
            *error = QStringLiteral("compute entry '%1': \"readback\" names a storage buffer the entry writes, on an "
                                    "entry triggered \"once\" (a check, read once)").arg(label);
            return false;
        }
    }
    const QJsonValue groups = o.value(QStringLiteral("groups"));
    if (groups.isObject()) {
        const QJsonObject g = groups.toObject();
        pass.groupsOver = g.value(QStringLiteral("over")).toString().toLatin1();
        if (g.size() != 1 || !passName(pass.groupsOver)) {
            *error = QStringLiteral("compute entry '%1': \"groups\" {\"over\": a storage buffer or image}").arg(label);
            return false;
        }
    } else {
        const QJsonArray list = groups.toArray();
        bool ok = groups.isArray() && list.size() == 3;
        for (int a = 0; ok && a < 3; ++a)
            ok = parseDrawCount(list.at(a), false, &pass.groups[a]);
        if (!ok) {
            *error = QStringLiteral("compute entry '%1': \"groups\" is three counts (a number or a name the record or "
                                    "the settings fill) or {\"over\": a resource}").arg(label);
            return false;
        }
    }
    const QJsonValue bindings = o.value(QStringLiteral("bindings"));
    if (!bindings.isArray()) {
        *error = QStringLiteral("compute entry '%1': \"bindings\" is a list of {\"name\", \"buffer\" | \"image\" | "
                                "\"stream\" | \"mesh\", \"access\"}").arg(label);
        return false;
    }
    const QJsonArray storageBindings = bindings.toArray();
    if (storageBindings.size() > kMaxComputeBindings) {
        *error = QStringLiteral("compute entry '%1': at most %2 storage bindings per entry (got %3)")
                     .arg(label).arg(kMaxComputeBindings).arg(storageBindings.size());
        return false;
    }
    static const char *const kinds[] = { "buffer", "image", "stream", "mesh" };
    for (const QJsonValue &entry : storageBindings) {
        const QJsonObject b = entry.toObject();
        ComputeBinding binding;
        binding.name = b.value(QStringLiteral("name")).toString().toLatin1();
        int found = 0;
        for (int k = 0; k < 4; ++k) {
            if (b.contains(QLatin1String(kinds[k]))) {
                ++found;
                binding.kind = ComputeResource(k);
                binding.resource = b.value(QLatin1String(kinds[k])).toString().toLatin1();
            }
        }
        bool twice = false;
        for (const ComputeBinding &earlier : pass.computeBindings)
            twice = twice || earlier.name == binding.name;
        if (!entry.isObject() || b.size() != 3 || found != 1 || !shaderIdentifier(binding.name)
            || !passName(binding.resource.endsWith("@previous") ? binding.resource.chopped(9) : binding.resource)
            || twice
            || !parseStorageAccess(b.value(QStringLiteral("access")).toString(), &binding.access)) {
            *error = QStringLiteral("compute entry '%1': a binding is {\"name\": the shader's buffer block or image, named "
                                    "once, one of \"buffer\", \"image\", \"stream\" or \"mesh\": the resource, "
                                    "\"access\": read, write or read_write}").arg(label);
            return false;
        }
        if ((binding.kind == ComputeResource::Stream || binding.kind == ComputeResource::Mesh)
            && binding.access != StorageAccess::Read) {
            *error = QStringLiteral("compute entry '%1': '%2' reads a %3, which is read only (the record's and the "
                                    "owner's data)").arg(label, QString::fromLatin1(binding.name),
                                                         computeResourceName(binding.kind));
            return false;
        }
        // Checkpoint audit 5 M3: one resource bound twice with two accesses. QRhi's pass tracker keeps the first access
        // of a resource registered twice in one pass and ignores the second, so the other's barrier would be lost (a
        // write the next pass reads unbarriered on Vulkan). Bind it once, read_write, or use two resources.
        for (const ComputeBinding &earlier : pass.computeBindings) {
            if (earlier.kind == binding.kind && earlier.resource == binding.resource && earlier.access != binding.access) {
                *error = QStringLiteral("compute entry '%1' binds the %2 '%3' twice with two accesses ('%4' %5, '%6' %7): "
                                        "QRhi tracks one access a resource a pass, so one barrier would be lost; bind "
                                        "it once as read_write, or use two resources")
                             .arg(label, computeResourceName(binding.kind), QString::fromLatin1(binding.resource),
                                  QString::fromLatin1(earlier.name), storageAccessName(earlier.access),
                                  QString::fromLatin1(binding.name), storageAccessName(binding.access));
                return false;
            }
        }
        pass.computeBindings.append(binding);
    }
    if (!pass.readback.isEmpty()) {
        bool writes = false;
        for (const ComputeBinding &b : pass.computeBindings)
            writes = writes || (b.kind == ComputeResource::Buffer && b.resource == pass.readback
                                && b.access != StorageAccess::Read);
        if (!writes) {
            *error = QStringLiteral("compute entry '%1': its readback '%2' is no buffer it writes")
                         .arg(label, QString::fromLatin1(pass.readback));
            return false;
        }
    }
    return parseSamplers(o.value(QStringLiteral("samplers")), pass, error);
}

// A compute entry's pack against its declaration (mode_program.h's header, D16 points 1 to 3): one block of its own
// (not the conventions: a dispatch has no target), every buffer block and image bound by name to a declared resource of
// the right kind, the access each declares checked against the reflection (a block or image the shader can write
// declared read is refused, as is a write into one it declares read only), images of the declared dimensions and
// format, samplers as a pass's, every binding once.
bool checkComputePass(ModePass &pass, const ModeProgram &program, QString *error)
{
    const QString name = QString::fromLatin1(pass.name);
    if (!pass.computeShader.isValid() || pass.computeShader.stage() != QShader::ComputeStage) {
        *error = QStringLiteral("compute entry '%1': the pack is not a compute shader (a .qsb from tools/regen_qrc.py's "
                                "baker)").arg(name);
        return false;
    }
    const QShaderDescription d = pass.computeShader.description();
    if (!checkResourceDescriptors(d, name, error))
        return false;
    QByteArray own;
    int ownBinding = -1;
    for (const QShaderDescription::UniformBlock &block : d.uniformBlocks()) {
        if (block.blockName == kConventionsBlock || !own.isEmpty() || block.binding < 0
            || block.binding == kConventionsBinding) {
            *error = QStringLiteral("compute entry '%1': one block of its own, not at binding %2 (a dispatch has no "
                                    "target, so no SrpssConventions)").arg(name).arg(kConventionsBinding);
            return false;
        }
        own = block.blockName;
        ownBinding = block.binding;
    }
    if (!d.separateImages().isEmpty() || !d.separateSamplers().isEmpty() || !d.pushConstantBlocks().isEmpty()) {
        *error = QStringLiteral("compute entry '%1' declares a separate texture or sampler or a push constant").arg(name);
        return false;
    }
    QList<int> used;
    if (ownBinding >= 0)
        used.append(ownBinding);
    const auto claim = [&used](int binding) {
        if (binding < 0 || binding == kConventionsBinding || used.contains(binding))
            return false;
        used.append(binding);
        return true;
    };
    const auto bindingFor = [&pass](const QByteArray &shaderName) -> ComputeBinding * {
        for (ComputeBinding &b : pass.computeBindings) {
            if (b.name == shaderName)
                return &b;
        }
        return nullptr;
    };
    const auto accessFits = [](StorageAccess access, bool readOnly, bool writeOnly) {
        if (readOnly)
            return access == StorageAccess::Read;
        if (writeOnly)
            return access == StorageAccess::Write;
        return access != StorageAccess::Read; // the shader can write it: a read declaration would skip its barrier
    };
    for (ComputeBinding &b : pass.computeBindings)
        b.binding = -1;
    for (const QShaderDescription::StorageBlock &block : d.storageBlocks()) {
        ComputeBinding *b = bindingFor(block.blockName);
        if (!b || b->kind == ComputeResource::Image) {
            *error = QStringLiteral("unbound: compute entry '%1' uses the buffer block '%2', which its program binds to no "
                                    "buffer, stream or mesh").arg(name, QString::fromLatin1(block.blockName));
            return false;
        }
        const bool readOnly = block.qualifierFlags.testFlag(QShaderDescription::QualifierReadOnly);
        const bool writeOnly = block.qualifierFlags.testFlag(QShaderDescription::QualifierWriteOnly);
        if (!accessFits(b->access, readOnly, writeOnly)) {
            *error = QStringLiteral("compute entry '%1': '%2' is declared %3, but the shader's block is %4")
                         .arg(name, QString::fromLatin1(block.blockName), storageAccessName(b->access),
                              readOnly ? QStringLiteral("readonly") : writeOnly ? QStringLiteral("writeonly")
                                                                                 : QStringLiteral("read and written"));
            return false;
        }
        if (!claim(block.binding)) {
            *error = QStringLiteral("compute entry '%1': the buffer block '%2' shares binding %3")
                         .arg(name, QString::fromLatin1(block.blockName)).arg(block.binding);
            return false;
        }
        b->binding = block.binding;
    }
    for (const QShaderDescription::InOutVariable &image : d.storageImages()) {
        ComputeBinding *b = bindingFor(image.name);
        const StorageImageDeclaration *decl = b ? program.storageImage(b->resource) : nullptr;
        if (!b || b->kind != ComputeResource::Image || !decl) {
            *error = QStringLiteral("unbound: compute entry '%1' uses the image '%2', which its program binds to no "
                                    "declared storage image").arg(name, QString::fromLatin1(image.name));
            return false;
        }
        const bool dimensionsFit = (decl->dimensions == 2 && image.type == QShaderDescription::Image2D)
            || (decl->dimensions == 3 && image.type == QShaderDescription::Image3D);
        if (!dimensionsFit || int(image.imageFormat) != storageReflectedFormat(decl->format)) {
            *error = QStringLiteral("compute entry '%1': the image '%2' is not image%3D with the format %4 of storage "
                                    "image '%5'").arg(name, QString::fromLatin1(image.name)).arg(decl->dimensions)
                         .arg(storageFormatName(decl->format), QString::fromLatin1(decl->name));
            return false;
        }
        const bool readOnly = image.imageFlags.testFlag(QShaderDescription::ReadOnlyImage);
        const bool writeOnly = image.imageFlags.testFlag(QShaderDescription::WriteOnlyImage);
        if (!accessFits(b->access, readOnly, writeOnly)) {
            *error = QStringLiteral("compute entry '%1': the image '%2' is declared %3, which its qualifiers do not "
                                    "match").arg(name, QString::fromLatin1(image.name), storageAccessName(b->access));
            return false;
        }
        if (!claim(image.binding)) {
            *error = QStringLiteral("compute entry '%1': the image '%2' shares binding %3")
                         .arg(name, QString::fromLatin1(image.name)).arg(image.binding);
            return false;
        }
        b->binding = image.binding;
    }
    for (const ComputeBinding &b : pass.computeBindings) {
        if (b.binding < 0) {
            *error = QStringLiteral("unknown: compute entry '%1' binds '%2', which its shader does not declare")
                         .arg(name, QString::fromLatin1(b.name));
            return false;
        }
        bool declared = true;
        switch (b.kind) {
        case ComputeResource::Buffer: {
            // ABI 42 (D3): "<geometry>@previous" is the key a geometry buffer replaces (the rebase record's); a geometry
            // buffer is the arena's bytes, so every binding of one reads.
            const bool previous = b.resource.endsWith("@previous");
            const StorageBufferDeclaration *decl = program.storageBuffer(previous ? b.resource.chopped(9) : b.resource);
            declared = decl != nullptr && (!previous || decl->geometry);
            if (decl && decl->geometry && b.access != StorageAccess::Read) {
                *error = QStringLiteral("compute entry '%1' binds '%2' to geometry buffer '%3' for %4: a geometry buffer "
                                        "is read only (its key's bytes, uploaded once)")
                             .arg(name, QString::fromLatin1(b.name), QString::fromLatin1(b.resource),
                                  storageAccessName(b.access));
                return false;
            }
            break;
        }
        case ComputeResource::Image:
            declared = program.storageImage(b.resource) != nullptr;
            break;
        case ComputeResource::Stream: {
            declared = false;
            for (const StreamDeclaration &s : program.streams)
                declared = declared || (s.name == b.resource && s.kind == StreamKind::Storage);
            break;
        }
        case ComputeResource::Mesh:
            declared = b.resource != kBuiltinQuadMesh; // an owner's mesh, sent as data with "storage": true
            break;
        }
        if (!declared) {
            *error = QStringLiteral("compute entry '%1' binds '%2' to the %3 '%4', which the program does not declare")
                         .arg(name, QString::fromLatin1(b.name), computeResourceName(b.kind),
                              QString::fromLatin1(b.resource));
            return false;
        }
    }
    // The samplers: as a pass's (sampler2D, or sampler3D for a 3D storage image), each bound once.
    for (PassSampler &s : pass.samplers) {
        s.binding = -1;
        for (const QShaderDescription::InOutVariable &image : d.combinedImageSamplers()) {
            if (image.name != s.name)
                continue;
            if (image.type != QShaderDescription::Sampler2D && image.type != QShaderDescription::Sampler3D) {
                *error = QStringLiteral("compute entry '%1': the sampler '%2' is not a sampler2D or sampler3D")
                             .arg(name, QString::fromLatin1(s.name));
                return false;
            }
            s.dimensions = image.type == QShaderDescription::Sampler3D ? 3 : 2;
            s.binding = image.binding;
            s.stages = int(QRhiShaderResourceBinding::ComputeStage);
        }
        if (s.binding < 0 || !claim(s.binding)) {
            *error = QStringLiteral("compute entry '%1': the sampler '%2' is not declared, or shares its binding")
                         .arg(name, QString::fromLatin1(s.name));
            return false;
        }
    }
    for (const QShaderDescription::InOutVariable &image : d.combinedImageSamplers()) {
        bool bound = false;
        for (const PassSampler &s : pass.samplers)
            bound = bound || s.name == image.name;
        if (!bound) {
            *error = QStringLiteral("unbound: compute entry '%1' samples '%2', which its program binds to no texture")
                         .arg(name, QString::fromLatin1(image.name));
            return false;
        }
    }
    if (!pass.groupsOver.isEmpty() && !program.storageBuffer(pass.groupsOver) && !program.storageImage(pass.groupsOver)) {
        *error = QStringLiteral("compute entry '%1': its groups are over '%2', which is no storage buffer or image")
                     .arg(name, QString::fromLatin1(pass.groupsOver));
        return false;
    }
    const std::array<uint, 3> local = d.computeShaderLocalSize();
    for (int a = 0; a < 3; ++a)
        pass.localSize[a] = qMax(1u, quint32(local[size_t(a)]));
    pass.computeMemberOffset = -1;
    if (!own.isEmpty()) {
        pass.block = BlockLayout::reflect(pass.computeShader, own);
        const BlockMember *member = pass.block.member(kComputeMember);
        if (member) {
            if (member->type != QShaderDescription::Uint4 || member->count != 1) {
                *error = QStringLiteral("compute entry '%1': %2 is a uvec4").arg(name, QLatin1String(kComputeMember));
                return false;
            }
            pass.computeMemberOffset = member->offset;
        }
    }
    return true;
}

// ------------------------------------------------------------------------------------------------- N3.4 (D17)

int targetNamed(const QList<TargetDeclaration> &targets, const QByteArray &name)
{
    for (int t = 0; t < int(targets.size()); ++t) {
        if (targets.at(t).name == name)
            return t;
    }
    return -1;
}

QRhiGraphicsPipeline::TargetBlend blendOf(QRhiGraphicsPipeline::BlendFactor src, QRhiGraphicsPipeline::BlendFactor dst,
                                          QRhiGraphicsPipeline::BlendFactor srcAlpha,
                                          QRhiGraphicsPipeline::BlendFactor dstAlpha)
{
    QRhiGraphicsPipeline::TargetBlend b;
    b.enable = true;
    b.srcColor = src;
    b.dstColor = dst;
    b.srcAlpha = srcAlpha;
    b.dstAlpha = dstAlpha;
    return b;
}

PassOutput customOutput(const QRhiGraphicsPipeline::TargetBlend &blend)
{
    PassOutput output;
    output.write = true;
    output.custom = true;
    output.customBlend = blend;
    return output;
}

PassOutput maskedOutput()
{
    PassOutput output;
    output.write = false;
    return output;
}

// D17 point 2: a pass on a transparency target. The core fixes the accumulation's blend (ONE, ONE) and the coverage's
// (ONE, ONE_MINUS_SRC_COLOR: coverage stored inverted, choice B); a borrowed attachment takes the pass's declaration;
// the owner's depth is tested (less unless declared) and never written; the sorted pack is required (choice D). A pass
// on any other target may not ship one.
bool transparentPassState(const QJsonObject &o, ModePass &pass, const QList<TargetDeclaration> &targets, bool sorted,
                          QString *error)
{
    const QString label = QString::fromLatin1(pass.name);
    const TargetDeclaration *t = pass.target >= 0 ? &targets.at(pass.target) : nullptr;
    if (!t || !t->transparency()) {
        if (sorted) {
            *error = QStringLiteral("pass '%1' ships a sorted pack, which only a pass on a transparency target draws")
                         .arg(label);
            return false;
        }
        return true;
    }
    if (!sorted) {
        *error = QStringLiteral("pass '%1' on the transparency target '%2' ships its sorted pack (\"sorted\": true: what "
                                "a device without the stage draws, D17 choice D)")
                     .arg(label, QString::fromLatin1(t->name));
        return false;
    }
    const QJsonArray attachments = o.value(QStringLiteral("attachments")).toArray();
    for (int a = 0; a < 2 && a < int(attachments.size()); ++a) {
        if (!attachments.at(a).toObject().isEmpty()) {
            *error = QStringLiteral("pass '%1': the core sets the accumulation's and the coverage's blends (their "
                                    "\"attachments\" entries are {})").arg(label);
            return false;
        }
    }
    if (pass.outputs.size() < 2) {
        *error = QStringLiteral("pass '%1': a transparency target has its accumulation and coverage").arg(label);
        return false;
    }
    pass.outputs[0] = customOutput(blendOf(QRhiGraphicsPipeline::One, QRhiGraphicsPipeline::One,
                                           QRhiGraphicsPipeline::One, QRhiGraphicsPipeline::One));
    pass.outputs[1] = customOutput(blendOf(QRhiGraphicsPipeline::One, QRhiGraphicsPipeline::OneMinusSrcColor,
                                           QRhiGraphicsPipeline::One, QRhiGraphicsPipeline::OneMinusSrcColor));
    if (!o.contains(QStringLiteral("depth")))
        pass.depthTest = DepthTest::Less;
    if (pass.depthTest == DepthTest::None || pass.depthWrite) {
        *error = QStringLiteral("pass '%1': a transparent pass tests its owner's depth and never writes it").arg(label);
        return false;
    }
    return true;
}

// One program's parse with an item's unpacked shaders (or none): stamped at its start, trimmed at its end, whatever
// the parse's outcome.
class ProgramUnpacking
{
public:
    explicit ProgramUnpacking(UnpackedShaders *unpacked) : m_unpacked(unpacked)
    {
        if (m_unpacked)
            m_unpacked->beginProgram();
    }
    ~ProgramUnpacking()
    {
        if (m_unpacked)
            m_unpacked->endProgram();
    }
    ProgramUnpacking(const ProgramUnpacking &) = delete;
    ProgramUnpacking &operator=(const ProgramUnpacking &) = delete;
    QShader shader(const QByteArray &pack) const
    {
        return m_unpacked ? m_unpacked->shader(pack) : QShader::fromSerialized(pack);
    }

private:
    UnpackedShaders *m_unpacked;
};

// D17 choice D: the sorted pack of a pass on a transparency target binds what the OIT pack binds (one set of bindings
// serves both), writes the owner's attachments (location n the owner's n) and no depth. Its outputs on the owner:
// colour 0 premultiplied over, a borrowed attachment as the pass declared it, every other one masked.
bool checkSortedPack(ModePass &pass, const QShader &sorted, const QList<TargetDeclaration> &targets, QString *error)
{
    const QString label = QString::fromLatin1(pass.name);
    const TargetDeclaration &t = targets.at(pass.target);
    if (!sorted.isValid() || sorted.stage() != QShader::FragmentStage) {
        *error = QStringLiteral("pass '%1': its sorted pack does not load as a fragment shader").arg(label);
        return false;
    }
    const QShaderDescription a = pass.fragment.description();
    const QShaderDescription b = sorted.description();
    if (const char *difference = shaderInterfaceDifference(a, b)) {
        *error = QStringLiteral("pass '%1': its sorted pack has different %2 from its transparency pack "
                                "(one set of bindings serves both)").arg(label, QLatin1String(difference));
        return false;
    }
    ModePass fallback;
    fallback.name = pass.name;
    fallback.target = t.owner;
    if (!checkPassOutputs(fallback, targets, b, error))
        return false;
    if (fallback.fragDepth) {
        *error = QStringLiteral("pass '%1': its sorted pack writes gl_FragDepth (a transparent pass never writes depth)")
                     .arg(label);
        return false;
    }
    const TargetDeclaration &owner = targets.at(t.owner);
    pass.sorted = sorted;
    pass.sortedOutputs.clear();
    for (int j = 0; j < int(owner.colour.size()); ++j) {
        if (j == 0) {
            pass.sortedOutputs.append(customOutput(blendOf(QRhiGraphicsPipeline::One, QRhiGraphicsPipeline::OneMinusSrcAlpha,
                                                           QRhiGraphicsPipeline::One,
                                                           QRhiGraphicsPipeline::OneMinusSrcAlpha)));
            continue;
        }
        PassOutput output = maskedOutput();
        for (int k = 2; k < int(t.colour.size()) && k < int(pass.outputs.size()); ++k) {
            if (t.colour.at(k).borrowed && t.colour.at(k).ownerColour == j)
                output = pass.outputs.at(k);
        }
        pass.sortedOutputs.append(output);
    }
    const QString mixed = mixedBlendRefusal(pass.sortedOutputs, pass.name, "'s sorted pack"); // ABI 47 (R-256)
    if (!mixed.isEmpty()) {
        *error = mixed;
        return false;
    }
    return true;
}

// D17: a resolve step, a bloom step or a defocus step ({"name", <kind>: ..., ...}, an empty pack; post_stages.h).
// ABI 70 (the whole-scene upscale, P2.1): an upscale step (ModePass::upscale's form) with an empty pack, after the passes
// that drew its inputs. Its out is a target a pass drew into before, or (ABI 96) one the step writes whole: one
// attachment, no depth, no levels. Marks the inputs read and the out's attachment load/store.
bool parseUpscaleStep(const QJsonObject &o, int index, const QByteArray &pack, ModeProgram &program, const bool *drawn,
                      ModePass &pass, QString *error)
{
    const QString label = QString::fromLatin1(pass.name);
    const QStringList allowed { QStringLiteral("name"), QStringLiteral("upscale"), QStringLiteral("colour"),
                                QStringLiteral("depth"), QStringLiteral("motion"), QStringLiteral("out"),
                                QStringLiteral("jitter"), QStringLiteral("jitter_sign"), QStringLiteral("quality"),
                                QStringLiteral("camera"), QStringLiteral("model") };
    for (auto it = o.begin(); it != o.end(); ++it) {
        if (!allowed.contains(it.key())) {
            *error = QStringLiteral("upscale step '%1': unknown key '%2'").arg(label, it.key());
            return false;
        }
    }
    const QString method = o.value(QStringLiteral("upscale")).toString();
    if (!pack.isEmpty() || (method != QLatin1String("dlss") && method != QLatin1String("fsr"))) {
        *error = QStringLiteral("pass %1 is an upscale step {\"name\", \"upscale\": \"dlss\" or \"fsr\", \"colour\", "
                                "\"depth\", \"motion\", \"out\", \"jitter\"} with an empty pack").arg(index);
        return false;
    }
    pass.upscaleMethod = method == QLatin1String("fsr") ? UpscaleMethod::Fsr : UpscaleMethod::Dlss;
    if (program.upscaleStep >= 0) {
        *error = QStringLiteral("upscale step '%1': a program has one upscale step").arg(label);
        return false;
    }
    // "<target>.<attachment>" of a declared target: its index and the attachment's (-2 for "depth").
    const auto texture = [&](const char *key, int *target, int *attachment) {
        const QByteArray name = o.value(QLatin1String(key)).toString().toLatin1();
        const qsizetype dot = name.indexOf('.');
        *target = -1;
        if (targetTextureName(name)) {
            for (int t = 0; t < int(program.targets.size()); ++t) {
                if (program.targets.at(t).name == name.left(dot))
                    *target = t;
            }
        }
        if (*target < 0) {
            *error = QStringLiteral("upscale step '%1': \"%2\" is no declared target's texture").arg(label,
                                                                                                QLatin1String(key));
            return false;
        }
        const QByteArray a = name.mid(dot + 1);
        *attachment = a == "depth" ? -2 : program.targets.at(*target).colourIndex(a);
        if (*attachment == -1 || (*attachment == -2 && !program.targets.at(*target).depth)) {
            *error = QStringLiteral("upscale step '%1': target '%2' has no attachment '%3'")
                         .arg(label, QString::fromLatin1(program.targets.at(*target).name), QString::fromLatin1(a));
            return false;
        }
        const TargetDeclaration &named = program.targets.at(*target);
        const bool writtenWhole = QLatin1String(key) == QLatin1String("out") && named.colour.size() == 1
            && !named.depth && !named.mips;
        if (!drawn[*target] && !writtenWhole) {
            *error = QStringLiteral("upscale step '%1' reads or writes target '%2' before any pass drew into it")
                         .arg(label, QString::fromLatin1(program.targets.at(*target).name));
            return false;
        }
        return true;
    };
    int depthTarget = -1;
    int depthAttachment = -1;
    int outTarget = -1;
    if (!texture("colour", &pass.upscaleColour, &pass.upscaleColourAttachment)
        || !texture("depth", &depthTarget, &depthAttachment) || !texture("motion", &pass.upscaleMotion,
                                                                      &pass.upscaleMotionAttachment)
        || !texture("out", &outTarget, &pass.upscaleOutAttachment))
        return false;
    TargetDeclaration &colour = program.targets[pass.upscaleColour];
    TargetDeclaration &motion = program.targets[pass.upscaleMotion];
    TargetDeclaration &out = program.targets[outTarget];
    const auto rgba16f = [](const TargetDeclaration &t, int a) {
        return a >= 0 && t.colour.at(a).format == TargetFormat::RGBA16F && !t.colour.at(a).borrowed;
    };
    if (depthTarget != pass.upscaleColour || depthAttachment != -2 || pass.upscaleColourAttachment < 0
        || pass.upscaleMotionAttachment < 0 || pass.upscaleOutAttachment < 0 || !colour.scaled() || !motion.scaled()
        || colour.samples != 1 || motion.samples != 1 || colour.cube || motion.cube
        || !rgba16f(colour, pass.upscaleColourAttachment) || !rgba16f(motion, pass.upscaleMotionAttachment)) {
        *error = QStringLiteral("upscale step '%1': its colour and depth are one scaled target's (one sample, RGBA16F "
                                "colour), its motion a scaled target's RGBA16F attachment").arg(label);
        return false;
    }
    if (outTarget == pass.upscaleColour || outTarget == pass.upscaleMotion || out.scaled() || !out.surfaceSized()
        || out.samples != 1 || out.cube || out.transparency() || !rgba16f(out, pass.upscaleOutAttachment)) {
        *error = QStringLiteral("upscale step '%1': its out is an unscaled surface-sized target's RGBA16F attachment "
                                "(one sample)").arg(label);
        return false;
    }
    const QJsonArray jitter = o.value(QStringLiteral("jitter")).toArray();
    if (jitter.size() > 32) {
        *error = QStringLiteral("upscale step '%1': at most 32 jitter entries").arg(label);
        return false;
    }
    for (const QJsonValue &v : jitter) {
        const QJsonArray e = v.toArray();
        UpscaleJitter j;
        j.member = e.size() == 4 ? e.at(0).toString().toLatin1() : QByteArray();
        j.x = e.at(1).toInt(-1);
        j.y = e.at(2).toInt(-1);
        j.sign = e.at(3).toDouble(0.0);
        if (j.member.isEmpty() || j.x < 0 || j.x > 15 || j.y < 0 || j.y > 15 || j.x == j.y
            || (j.sign != 1.0 && j.sign != -1.0)) {
            *error = QStringLiteral("upscale step '%1': a jitter entry is [member, x float, y float, sign 1 or -1] "
                                    "(floats 0 to 15, apart)").arg(label);
            return false;
        }
        pass.upscaleJitter.append(j);
    }
    if (o.contains(QStringLiteral("jitter_sign"))) {
        const QJsonArray s = o.value(QStringLiteral("jitter_sign")).toArray();
        const double sx = s.at(0).toDouble(0.0);
        const double sy = s.at(1).toDouble(0.0);
        if (s.size() != 2 || (sx != 1.0 && sx != -1.0) || (sy != 1.0 && sy != -1.0)) {
            *error = QStringLiteral("upscale step '%1': \"jitter_sign\" is [1 or -1, 1 or -1]").arg(label);
            return false;
        }
        pass.upscaleJitterSign = QPointF(sx, sy);
    }
    if (o.contains(QStringLiteral("camera")) || pass.upscaleMethod == UpscaleMethod::Fsr) {
        // ABI 79 (P4): FSR's camera, an earlier pass's mat4 projection, read each frame (FSR needs near, far, field).
        const QByteArray camera = o.value(QStringLiteral("camera")).toString().toLatin1();
        const qsizetype dot = camera.indexOf('.');
        const QByteArray passName = dot > 0 ? camera.left(dot) : QByteArray();
        const QByteArray member = dot > 0 ? camera.mid(dot + 1) : QByteArray();
        for (int p = 0; p < int(program.passes.size()); ++p) {
            if (program.passes.at(p).name == passName)
                pass.upscaleCameraPass = p;
        }
        const BlockMember *m = pass.upscaleCameraPass >= 0 && program.passes.at(pass.upscaleCameraPass).block.valid()
            ? program.passes.at(pass.upscaleCameraPass).block.member(member) : nullptr;
        if (!m || m->size != 64 || m->matrixIsRowMajor || m->count != 1) {
            *error = QStringLiteral("upscale step '%1': \"camera\" is \"<pass>.<member>\", an earlier pass's column-major "
                                    "mat4 projection (FSR reads the camera's near, far and field from it)").arg(label);
            return false;
        }
        pass.upscaleCameraMember = member;
    }
    if (o.contains(QStringLiteral("quality"))) {       // ABI 75: DLSS's quality, the scaled target's scale its own
        const QString quality = o.value(QStringLiteral("quality")).toString();
        if (quality == QLatin1String("quality")) {
            pass.upscaleQuality = 2;
        } else if (quality == QLatin1String("balanced")) {
            pass.upscaleQuality = 1;
        } else {
            *error = QStringLiteral("upscale step '%1': \"quality\" is \"quality\" or \"balanced\"").arg(label);
            return false;
        }
    }
    if (o.contains(QStringLiteral("model"))) {         // ABI 97: any letter; one the library lacks draws with its default
        const QString model = o.value(QStringLiteral("model")).toString();
        if (pass.upscaleMethod != UpscaleMethod::Dlss || model.size() != 1 || model.at(0) < QLatin1Char('a')
            || model.at(0) > QLatin1Char('z')) {
            *error = QStringLiteral("upscale step '%1': \"model\" is the letter of a DLSS model, \"a\" to \"z\"").arg(label);
            return false;
        }
        pass.upscaleModel = model.at(0).unicode() - 'a' + 1;
    }
    colour.colour[pass.upscaleColourAttachment].read = true;
    colour.depthRead = true;
    colour.depthSampled = true;
    motion.colour[pass.upscaleMotionAttachment].read = true;
    out.colour[pass.upscaleOutAttachment].loadStore = true;
    pass.upscale = true;
    pass.target = outTarget;
    program.upscaleStep = int(program.passes.size());
    return true;
}

bool parseStageStep(const QJsonObject &o, int index, const QByteArray &pack, ModeProgram &program, bool *drawn,
                    QList<QByteArray> *bloomSteps, int *defocusSteps, ModePass &pass, QString *error)
{
    const QString label = QString::fromLatin1(pass.name);
    QList<TargetDeclaration> &targets = program.targets;
    const bool resolve = o.contains(QStringLiteral("transparency_resolve"));
    const bool bloom = o.contains(QStringLiteral("bloom"));
    const bool defocus = o.contains(QStringLiteral("defocus"));
    if (int(resolve) + int(bloom) + int(defocus) != 1 || !passName(pass.name) || !pack.isEmpty()) {
        *error = QStringLiteral("pass %1 is one stage step (transparency_resolve, bloom or defocus) named by an "
                                "identifier, with an empty pack").arg(index);
        return false;
    }
    if (resolve) {
        const QJsonValue alpha = o.value(QStringLiteral("alpha"));
        const int t = targetNamed(targets, o.value(QStringLiteral("transparency_resolve")).toString().toLatin1());
        if (o.size() != (alpha.isUndefined() ? 2 : 3) || t < 0 || !targets.at(t).transparency()
            || (!alpha.isUndefined() && alpha.toString() != QLatin1String("coverage")
                && alpha.toString() != QLatin1String("keep"))) {
            *error = QStringLiteral("pass %1 is a resolve step {\"name\", \"transparency_resolve\": a transparency "
                                    "target, \"alpha\"?: coverage or keep}").arg(index);
            return false;
        }
        if (!drawn[t]) {
            *error = QStringLiteral("resolve step '%1': no pass drew into '%2' before it")
                         .arg(label, QString::fromLatin1(targets.at(t).name));
            return false;
        }
        pass.stage = StageKind::TransparencyResolve;
        pass.stageSource = t;
        pass.target = targets.at(t).owner;
        pass.conventions = true;               // fragTexel (shaders/scene_oit_resolve*.frag)
        // Python's: colour ONE, ONE_MINUS_SRC_ALPHA; alpha ONE for an overlay (its alpha is coverage), else ZERO.
        pass.coverageAlpha = alpha.isUndefined() || alpha.toString() == QLatin1String("coverage");
        pass.outputs.clear();
        for (int a = 0; a < int(targets.at(pass.target).colour.size()); ++a) {
            pass.outputs.append(a == 0 ? customOutput(blendOf(QRhiGraphicsPipeline::One,
                                                              QRhiGraphicsPipeline::OneMinusSrcAlpha,
                                                              pass.coverageAlpha ? QRhiGraphicsPipeline::One
                                                                                 : QRhiGraphicsPipeline::Zero,
                                                              QRhiGraphicsPipeline::OneMinusSrcAlpha))
                                       : maskedOutput());
        }
        drawn[pass.target] = true;
        return true;
    }
    if (bloom) {
        const QByteArray source = o.value(QStringLiteral("bloom")).toString().toLatin1();
        const qsizetype dot = source.indexOf('.');
        const int t = targetTextureName(source) ? targetNamed(targets, source.left(dot)) : -1;
        const int a = t >= 0 ? targets.at(t).colourIndex(source.mid(dot + 1)) : -1;
        if (o.size() != 2 || t < 0 || a < 0 || targets.at(t).transparency() || targets.at(t).colour.at(a).nearest) {
            *error = QStringLiteral("pass %1 is a bloom step {\"name\", \"bloom\": \"<target>.<attachment>\" (a scene "
                                    "target's averaged attachment)}").arg(index);
            return false;
        }
        if (!drawn[t]) {
            *error = QStringLiteral("bloom step '%1': no pass drew into '%2' before it")
                         .arg(label, QString::fromLatin1(targets.at(t).name));
            return false;
        }
        if (targetNamed(targets, pass.name) >= 0 || bloomSteps->contains(pass.name)
            || bloomSteps->size() >= kMaxBloomStages) {
            *error = QStringLiteral("bloom step '%1': at most %2 bloom steps, each named apart from every target (its "
                                    "glow is \"%1.glow\")").arg(label).arg(kMaxBloomStages);
            return false;
        }
        targets[t].colour[a].read = true;      // its resolve when multisampled (D14 point 8)
        pass.stage = StageKind::Bloom;
        pass.stageSource = t;
        pass.stageAttachment = a;
        pass.target = -1;
        bloomSteps->append(pass.name);
        return true;
    }
    const int near = targetNamed(targets, o.value(QStringLiteral("defocus")).toString().toLatin1());
    const int onto = targetNamed(targets, o.value(QStringLiteral("onto")).toString().toLatin1());
    if (o.size() != 3 || near < 0 || onto < 0 || near == onto) {
        *error = QStringLiteral("pass %1 is a defocus step {\"name\", \"defocus\": a mipped target, \"onto\": a scene "
                                "target}").arg(index);
        return false;
    }
    const TargetDeclaration &layer = targets.at(near);
    const TargetDeclaration &scene = targets.at(onto);
    if (!layer.mips || layer.colour.size() < 2 || layer.colour.at(0).format != TargetFormat::RGBA16F
        || layer.colour.at(1).format != TargetFormat::RGBA16F) {
        *error = QStringLiteral("defocus step '%1': its layer '%2' is a mipped target with two RGBA16F attachments (the "
                                "premultiplied light, then the circle)").arg(label, QString::fromLatin1(layer.name));
        return false;
    }
    if (!layer.surfaceSized() || layer.exact || layer.depth) {
        // ABI 33: D17 choices G and H (its levels from even sizes, its read level capped): the layer shares the scene's
        // bucketed allocation and has no depth (a drawable mipped target may have both; it is not a defocus layer).
        *error = QStringLiteral("defocus step '%1': its layer '%2' is surface-sized, bucket-allocated and without depth "
                                "(D17 choices G and H)").arg(label, QString::fromLatin1(layer.name));
        return false;
    }
    if (scene.transparency() || scene.mips || !scene.surfaceSized()) {
        *error = QStringLiteral("defocus step '%1': it draws onto a surface-sized scene target (the layer's allocation "
                                "is its)").arg(label);
        return false;
    }
    if (!drawn[near] || !drawn[onto]) {
        *error = QStringLiteral("defocus step '%1': passes draw into '%2' and '%3' before it")
                     .arg(label, QString::fromLatin1(layer.name), QString::fromLatin1(scene.name));
        return false;
    }
    if (*defocusSteps >= kMaxDefocusStages) {
        *error = QStringLiteral("a program has at most %1 defocus steps").arg(kMaxDefocusStages);
        return false;
    }
    pass.stage = StageKind::Defocus;
    pass.stageSource = near;
    pass.target = onto;
    // Its block (u_defocus_radius, u_defocus_highlight, u_defocus_level), filled by the one rule, as the gather's
    // shader declares it (the clip's and the sprites' declare the same).
    pass.fragment = defocusShader(DefocusShader::Gather);
    pass.block = BlockLayout::reflect(pass.fragment, QByteArray(kDefocusBlock));
    pass.conventions = true;
    const BlockMember *level = pass.block.valid() ? pass.block.member(QByteArray(kDefocusLevelMember)) : nullptr;
    if (!level || level->type != QShaderDescription::Int || level->count != 1) {
        *error = QStringLiteral("defocus step '%1': the core's defocus shader does not load").arg(label);
        return false;
    }
    pass.outputs.clear();
    for (int a = 0; a < int(scene.colour.size()); ++a)
        pass.outputs.append(a == 0 ? customOutput(blendOf(QRhiGraphicsPipeline::One, QRhiGraphicsPipeline::OneMinusSrcAlpha,
                                                          QRhiGraphicsPipeline::One, QRhiGraphicsPipeline::OneMinusSrcAlpha))
                                   : maskedOutput());
    ++*defocusSteps;
    return true;
}

// D17 point 2: each transparency target's passes all precede its one resolve step; between its first pass and the
// resolve nothing samples or captures the owner or blooms from it, sampling its capture excepted (ABI 47; the owner's
// borrowed attachments are resolved by the owner's run that the resolve step is).
bool checkTransparencyOrder(const ModeProgram &program, QString *error)
{
    for (int t = 0; t < int(program.targets.size()); ++t) {
        const TargetDeclaration &target = program.targets.at(t);
        if (!target.transparency())
            continue;
        int first = -1;
        int last = -1;
        int resolve = -1;
        int resolves = 0;
        for (int i = 0; i < int(program.passes.size()); ++i) {
            const ModePass &pass = program.passes.at(i);
            if (pass.stage == StageKind::None && !pass.capture && !pass.compute && pass.target == t) {
                first = first < 0 ? i : first;
                last = i;
            }
            if (pass.stage == StageKind::TransparencyResolve && pass.stageSource == t) {
                ++resolves;
                resolve = i;
            }
        }
        if (first < 0 && resolves == 0)
            continue;                          // declared, never drawn: nothing allocated beyond it
        if (resolves != 1 || resolve < last) {
            *error = QStringLiteral("transparency target '%1': its passes are followed by exactly one resolve step")
                         .arg(QString::fromLatin1(target.name));
            return false;
        }
        const QByteArray owner = program.targets.at(target.owner).name;
        for (int i = first + 1; i < resolve; ++i) {
            const ModePass &pass = program.passes.at(i);
            bool reads = (pass.capture && pass.target == target.owner)
                || (pass.stage == StageKind::Bloom && pass.stageSource == target.owner)
                || (pass.stage == StageKind::Defocus && pass.target == target.owner)
                || (pass.depthClear && pass.target == target.owner); // ABI 49: the depth its passes test
            // ABI 47: the owner's capture (``<owner>.capture_colour`` / ``capture_depth``) is its own texture, copied
            // before the first pass (no capture of the owner follows it here), so every pass may sample it, as the
            // first pass does: Extruded Bubble's glass passes each read the background behind them.
            for (const PassSampler &s : pass.samplers) {
                const bool captured = s.texture == owner + ".capture_colour" || s.texture == owner + ".capture_depth";
                reads = reads || (s.texture.startsWith(owner + '.') && !captured);
            }
            if (reads) {
                *error = QStringLiteral("pass '%1' reads '%2' between its transparency target's first pass and the "
                                        "resolve step").arg(QString::fromLatin1(pass.name), QString::fromLatin1(owner));
                return false;
            }
        }
    }
    return true;
}

} // namespace

bool passName(const QByteArray &name)
{
    if (name.isEmpty() || name.size() > 64)
        return false;
    for (const char c : name) {
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_'))
            return false;
    }
    return true;
}

// N3.1: a sampler's scene-target texture, "<target>.<attachment>" (two identifiers).
bool targetTextureName(const QByteArray &name)
{
    const qsizetype dot = name.indexOf('.');
    return dot > 0 && name.count('.') == 1 && passName(name.left(dot)) && passName(name.mid(dot + 1));
}

QRhiGraphicsPipeline::CompareOp rhiCompare(DepthTest test)
{
    switch (test) {
    case DepthTest::Never:
        return QRhiGraphicsPipeline::Never;
    case DepthTest::Equal:
        return QRhiGraphicsPipeline::Equal;
    case DepthTest::LessOrEqual:
        return QRhiGraphicsPipeline::LessOrEqual;
    case DepthTest::Greater:
        return QRhiGraphicsPipeline::Greater;
    case DepthTest::NotEqual:
        return QRhiGraphicsPipeline::NotEqual;
    case DepthTest::GreaterOrEqual:
        return QRhiGraphicsPipeline::GreaterOrEqual;
    case DepthTest::Always:
        return QRhiGraphicsPipeline::Always;
    case DepthTest::None:
    case DepthTest::Less:
        break;
    }
    return QRhiGraphicsPipeline::Less;
}

// ABI 83: a declared sampler's compare operation on the object QRhi makes for it (Never: an ordinary read).
void applyCompare(QRhiSampler *sampler, SamplerCompare compare)
{
    switch (compare) {
    case SamplerCompare::None: return;
    case SamplerCompare::Less: sampler->setTextureCompareOp(QRhiSampler::Less); return;
    case SamplerCompare::LessOrEqual: sampler->setTextureCompareOp(QRhiSampler::LessOrEqual); return;
    case SamplerCompare::Greater: sampler->setTextureCompareOp(QRhiSampler::Greater); return;
    case SamplerCompare::GreaterOrEqual: sampler->setTextureCompareOp(QRhiSampler::GreaterOrEqual); return;
    }
}

// N3.1: one attachment's write mask and blend (N3.2: a full declaration where the pass gave one).
QRhiGraphicsPipeline::TargetBlend outputBlend(const PassOutput &output)
{
    QRhiGraphicsPipeline::TargetBlend b = output.custom ? output.customBlend : targetBlend(output.blend);
    if (!output.write) {
        b.enable = false;
        b.colorWrite = QRhiGraphicsPipeline::ColorMask();
    }
    return b;
}

bool sameOutput(const PassOutput &a, const PassOutput &b)
{
    if (a.write != b.write)
        return false;
    if (!a.write)
        return true;
    if (a.custom || b.custom)
        return a.custom == b.custom && sameBlendState(a.customBlend, b.customBlend); // N3.2
    return a.blend == b.blend;
}

bool parseDepthTest(const QString &text, DepthTest *out)
{
    for (int i = 0; i < 9; ++i) {
        if (text == QLatin1String(kDepthTestNames[i])) {
            *out = DepthTest(i);
            return true;
        }
    }
    return false;
}

QString depthTestName(DepthTest test)
{
    return QLatin1String(kDepthTestNames[qBound(0, int(test), 8)]);
}

bool isModeCoreMember(const QByteArray &name)
{
    // ABI 70: a prev_<name> member is the core's (the previous accepted frame's value of <name>; packFrame's extras).
    return coreMember(name) != nullptr || (name.startsWith("prev_") && name.size() > 5);
}

bool modeCoreValues(const QByteArray &name, const ModeCard &card, const QSize &target, double *out, int *count)
{
    const ModeCoreMember *member = coreMember(name);
    if (!member || !member->values)
        return false;                         // never zeros for a name the table does not fill (L6)
    *count = coreValues(*member, card, target, out);
    return true;
}

// ------------------------------------------------------------------------------------------------- the card

bool ModeCard::fromJson(const QByteArray &json, ModeCard *out, QString *error)
{
    QJsonParseError parse;
    const QJsonDocument document = QJsonDocument::fromJson(json, &parse);
    if (parse.error != QJsonParseError::NoError || !document.isObject()) {
        *error = QStringLiteral("a mode's card is a JSON object (rendering/native/mode.py mode_card)");
        return false;
    }
    const QJsonObject o = document.object();
    const QStringList keys = { QStringLiteral("quarters"), QStringLiteral("item_size"), QStringLiteral("oriented_size"),
                               QStringLiteral("dpr"), QStringLiteral("content_fade"), QStringLiteral("border_width"),
                               QStringLiteral("window_from_target"), QStringLiteral("item_from_window"),
                               QStringLiteral("scene_item"), QStringLiteral("scene_oriented"),
                               QStringLiteral("scene_from_window") };
    for (auto it = o.begin(); it != o.end(); ++it) {
        if (!keys.contains(it.key())) {
            *error = QStringLiteral("unknown card key '%1' (%2)").arg(it.key(), keys.join(QStringLiteral(", ")));
            return false;
        }
    }
    ModeCard c;
    const int quarters = o.value(QStringLiteral("quarters")).toInt(-1);
    if (!o.value(QStringLiteral("quarters")).isDouble() || quarters < 0 || quarters > 3) {
        *error = QStringLiteral("'quarters' is 0, 1, 2 or 3");
        return false;
    }
    c.quarters = quarters;
    if (!readNumbers(o, "item_size", c.itemSize, 2, error) || !readNumbers(o, "oriented_size", c.orientedSize, 2, error)
        || !readNumbers(o, "dpr", &c.dpr, 1, error) || !readNumbers(o, "content_fade", &c.contentFade, 1, error)
        || !readNumbers(o, "border_width", &c.borderWidth, 1, error)
        || !readNumbers(o, "window_from_target", c.windowFromTarget, 6, error)
        || !readNumbers(o, "item_from_window", c.itemFromWindow, 6, error))
        return false;
    // ABI 28 (checkpoint audit 10, M2): the item's cover in the target's pixels, Python's own item_pixel_rect carried
    // by the card (one owner); optional: without it the item covers its target (a harness card on the item's rect).
    if (o.contains(QStringLiteral("scene_item"))) {
        if (!readNumbers(o, "scene_item", c.sceneItem, 4, error))
            return false;
        for (int i = 0; i < 4; ++i) {
            if (c.sceneItem[i] != std::floor(c.sceneItem[i]) || (i >= 2 && c.sceneItem[i] < 1.0)) {
                *error = QStringLiteral("'scene_item' is whole pixels (left, top, width, height), its size at least 1");
                return false;
            }
        }
        c.hasSceneItem = true;
    }
    // ABI 35: Python's oriented scene frame (both keys, or neither): its rect in whole pixels and its map exact (a signed
    // permutation with whole offsets: a quarter turn of the output viewport).
    const bool oriented = o.contains(QStringLiteral("scene_oriented"));
    if (oriented != o.contains(QStringLiteral("scene_from_window"))) {
        *error = QStringLiteral("'scene_oriented' and 'scene_from_window' come together (Python's oriented scene frame)");
        return false;
    }
    if (oriented) {
        if (!readNumbers(o, "scene_oriented", c.sceneOriented, 4, error)
            || !readNumbers(o, "scene_from_window", c.sceneFromWindow, 6, error))
            return false;
        for (int i = 0; i < 4; ++i) {
            if (c.sceneOriented[i] != std::floor(c.sceneOriented[i]) || (i >= 2 && c.sceneOriented[i] < 1.0)) {
                *error = QStringLiteral("'scene_oriented' is whole pixels (left, bottom, width, height), its size at "
                                        "least 1");
                return false;
            }
        }
        const double *s = c.sceneFromWindow;
        const bool unit = [&] {
            for (int i : { 0, 1, 3, 4 }) {
                if (s[i] != 0.0 && s[i] != 1.0 && s[i] != -1.0)
                    return false;
            }
            return std::abs(s[0] * s[4] - s[1] * s[3]) == 1.0 && s[2] == std::floor(s[2]) && s[5] == std::floor(s[5]);
        }();
        if (!unit) {
            *error = QStringLiteral("'scene_from_window' is a quarter turn: a signed permutation with whole offsets");
            return false;
        }
        c.hasSceneOriented = true;
    }
    c.valid = true;
    *out = c;
    return true;
}

QJsonObject ModeCard::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("valid"), valid);
    o.insert(QStringLiteral("quarters"), quarters);
    o.insert(QStringLiteral("item_size"), numbersJson(itemSize, 2));
    o.insert(QStringLiteral("oriented_size"), numbersJson(orientedSize, 2));
    o.insert(QStringLiteral("dpr"), dpr);
    o.insert(QStringLiteral("content_fade"), contentFade);
    o.insert(QStringLiteral("border_width"), borderWidth);
    o.insert(QStringLiteral("window_from_target"), numbersJson(windowFromTarget, 6));
    o.insert(QStringLiteral("item_from_window"), numbersJson(itemFromWindow, 6));
    if (hasSceneItem)
        o.insert(QStringLiteral("scene_item"), numbersJson(sceneItem, 4));
    if (hasSceneOriented) {                   // ABI 35
        o.insert(QStringLiteral("scene_oriented"), numbersJson(sceneOriented, 4));
        o.insert(QStringLiteral("scene_from_window"), numbersJson(sceneFromWindow, 6));
    }
    return o;
}

bool ModeCard::operator==(const ModeCard &o) const
{
    return valid == o.valid && quarters == o.quarters && dpr == o.dpr && contentFade == o.contentFade
        && borderWidth == o.borderWidth && std::memcmp(itemSize, o.itemSize, sizeof itemSize) == 0
        && std::memcmp(orientedSize, o.orientedSize, sizeof orientedSize) == 0
        && std::memcmp(windowFromTarget, o.windowFromTarget, sizeof windowFromTarget) == 0
        && std::memcmp(itemFromWindow, o.itemFromWindow, sizeof itemFromWindow) == 0
        && hasSceneItem == o.hasSceneItem && std::memcmp(sceneItem, o.sceneItem, sizeof sceneItem) == 0
        && hasSceneOriented == o.hasSceneOriented && std::memcmp(sceneOriented, o.sceneOriented, sizeof sceneOriented) == 0
        && std::memcmp(sceneFromWindow, o.sceneFromWindow, sizeof sceneFromWindow) == 0
        && orientedFrame == o.orientedFrame;
}

// ------------------------------------------------------------------------------------------------- blends

bool parsePassBlend(const QString &text, PassBlend *out)
{
    static const char *names[] = { "replace", "alpha", "premultiplied", "add", "additive" };
    for (int i = 0; i < 5; ++i) {
        if (text == QLatin1String(names[i])) {
            *out = PassBlend(i);
            return true;
        }
    }
    return false;
}

QString passBlendName(PassBlend blend)
{
    static const char *names[] = { "replace", "alpha", "premultiplied", "add", "additive" };
    return QLatin1String(names[qBound(0, int(blend), 4)]);
}

QString passUvName(PassUv uv)
{
    return uv == PassUv::Down ? QLatin1String(kUvDownName) : uv == PassUv::Up ? QLatin1String(kUvUpName) : QString();
}

PassUv fragmentUv(const QShaderDescription &fragment)
{
    PassUv uv = PassUv::None;
    for (const QShaderDescription::InOutVariable &input : fragment.inputVariables()) {
        if (input.name == kUvUpName)
            uv = PassUv::Up;
        else if (input.name == kUvDownName)
            uv = PassUv::Down;
    }
    return uv;
}

QJsonObject PassSampler::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("name"), QString::fromLatin1(name));
    o.insert(QStringLiteral("texture"), QString::fromLatin1(texture));
    o.insert(QStringLiteral("binding"), binding);
    o.insert(QStringLiteral("filter"), QLatin1String(kFilterNames[int(filter)]));
    o.insert(QStringLiteral("wrap"), QLatin1String(kWrapNames[int(wrap)]));
    o.insert(QStringLiteral("mips"), QLatin1String(kMipsNames[int(mips)]));
    if (compare != SamplerCompare::None)
        o.insert(QStringLiteral("compare"), QLatin1String(kCompareNames[int(compare)])); // ABI 83
    return o;
}

// ------------------------------------------------------------------------------------------------- the textures (N4.a)

namespace {

struct AheadSet
{
    QMutex mutex;
    QSet<QByteArray> asked;             // the packs of the program it is for
    int programs = 0;                   // the programs still to take from it
    QHash<QByteArray, QShader> shaders; // those unpacked so far
    quint64 round = 0;                  // another set, or none: an unpack under way ends
};

AheadSet &aheadSet()
{
    static AheadSet *const set = new AheadSet; // never destroyed: a pool thread may outlive the statics
    return *set;
}

} // namespace

int ShadersAhead::unpack(const QList<QByteArray> &packs)
{
    AheadSet &set = aheadSet();
    const QSet<QByteArray> asked(packs.begin(), packs.end());
    QHash<QByteArray, QShader> dropped; // ends outside the lock
    quint64 round = 0;
    {
        QMutexLocker lock(&set.mutex);
        if (set.asked == asked) {
            ++set.programs; // another display's, for the same mode: whoever unpacks them goes on
            return 0;
        }
        round = ++set.round;
        set.asked = asked;
        set.programs = 1;
        dropped.swap(set.shaders);
    }
    int made = 0;
    for (const QByteArray &pack : asked) {
        // A mesh shader's stages come as SPIR-V (its magic number first), read by no QShader.
        if (pack.isEmpty() || pack.startsWith(QByteArrayView("\x03\x02\x23\x07", 4)))
            continue;
        const QShader shader = QShader::fromSerialized(pack);
        ++made;
        QMutexLocker lock(&set.mutex);
        if (set.round != round)
            break;
        if (shader.isValid()) // else the program that is given it says so, with its pass's name
            set.shaders.insert(pack, shader);
    }
    return made;
}

void ShadersAhead::taken()
{
    AheadSet &set = aheadSet();
    QHash<QByteArray, QShader> dropped; // ends outside the lock
    QMutexLocker lock(&set.mutex);
    if (set.programs == 0 || --set.programs > 0)
        return;
    ++set.round;
    set.asked.clear();
    dropped.swap(set.shaders);
}

QShader ShadersAhead::find(const QByteArray &pack)
{
    AheadSet &set = aheadSet();
    QMutexLocker lock(&set.mutex);
    return set.shaders.value(pack);
}

qsizetype ShadersAhead::size()
{
    AheadSet &set = aheadSet();
    QMutexLocker lock(&set.mutex);
    return set.shaders.size();
}

void UnpackedShaders::endProgram()
{
    if (std::exchange(m_tookAhead, false))
        ShadersAhead::taken();
    for (auto it = m_shaders.begin(); it != m_shaders.end();) {
        if (it->used + 1 < m_program)
            it = m_shaders.erase(it);
        else
            ++it;
    }
}

QShader UnpackedShaders::shader(const QByteArray &pack)
{
    const auto it = m_shaders.find(pack);
    if (it != m_shaders.end()) {
        it->used = m_program;
        return it->shader;
    }
    QShader shader = ShadersAhead::find(pack); // ABI 99
    if (shader.isValid()) {
        m_tookAhead = true;
    } else {
        shader = QShader::fromSerialized(pack);
        ++m_unpacked;
    }
    if (shader.isValid())
        m_shaders.insert(pack, Entry { shader, m_program });
    return shader;
}

bool ModeProgram::fromJson(const QByteArray &json, const QList<QByteArray> &packs, ModeProgram *out, QString *error,
                           UnpackedShaders *unpacked)
{
    static QAtomicInteger<quint64> generations { 0 };
    const ProgramUnpacking unpacking(unpacked);
    QJsonParseError parse;
    const QJsonDocument document = QJsonDocument::fromJson(json, &parse);
    const QJsonObject root = document.object();
    const QJsonArray declared = root.value(QStringLiteral("passes")).toArray();
    const bool withTargets = root.contains(QStringLiteral("targets")); // N3.1
    const bool withStreams = root.contains(QStringLiteral("streams")); // N3.2
    const bool withBuffers = root.contains(QStringLiteral("buffers")); // N3.3
    const bool withImages = root.contains(QStringLiteral("images"));   // N3.3
    const bool withUnread = root.contains(QStringLiteral("unread"));   // ABI 26
    if (parse.error != QJsonParseError::NoError || !document.isObject()
        || root.size() != 1 + (withTargets ? 1 : 0) + (withStreams ? 1 : 0) + (withBuffers ? 1 : 0) + (withImages ? 1 : 0)
                              + (withUnread ? 1 : 0)
        || declared.isEmpty() || declared.size() > kMaxModePasses) {
        *error = QStringLiteral("a mode's program is {\"passes\": [{\"name\", \"blend\"}, ...], \"targets\" (optional): "
                                "[...]} with 1 to %1 passes").arg(kMaxModePasses);
        return false;
    }
    // N3.2: a pass with its own vertex stage takes its vertex pack after its fragment's, and a batched one its
    // draw-parameters pack (empty: none) after that.
    qsizetype expectedPacks = 0;
    for (const QJsonValue &entry : declared) {
        const QJsonObject e = entry.toObject();
        const bool vertex = e.value(QStringLiteral("vertex")).toBool(false);
        const QJsonObject mesh = e.value(QStringLiteral("mesh_shader")).toObject(); // ABI 86: its stages' SPIR-V
        expectedPacks += 1 + (vertex ? 1 : 0) + (vertex && e.contains(QStringLiteral("batches")) ? 1 : 0)
            + (!mesh.isEmpty() ? 1 + (mesh.value(QStringLiteral("task")).toBool(false) ? 1 : 0) : 0)
            + (e.value(QStringLiteral("sorted")).toBool(false) ? 1 : 0); // N3.4: a transparent pass's sorted pack
    }
    if (packs.size() != expectedPacks) {
        *error = QStringLiteral("%1 pass(es) declared, %2 pack(s) given, %3 expected (a fragment pack a pass; a vertex "
                                "pack after it for a pass with \"vertex\": true, a draw-parameters pack after that for "
                                "a batched one, a mesh shader's stages, and a sorted pack last for a transparent one)").arg(declared.size())
                     .arg(packs.size()).arg(expectedPacks);
        return false;
    }
    qsizetype packIndex = 0;
    ModeProgram program;
    // ABI 26: the record's fields this program reads nowhere (checked against the record in check()).
    if (withUnread) {
        const QJsonValue unread = root.value(QStringLiteral("unread"));
        if (!unread.isArray() || unread.toArray().size() > kMaxModeUnread) {
            *error = QStringLiteral("\"unread\" is a list of at most %1 record field names").arg(kMaxModeUnread);
            return false;
        }
        for (const QJsonValue &entry : unread.toArray()) {
            const QByteArray name = entry.toString().toLatin1();
            if (!entry.isString() || name.isEmpty() || program.unread.contains(name)) {
                *error = QStringLiteral("\"unread\" names each record field once, by its name");
                return false;
            }
            program.unread.append(name);
        }
    }
    // N3.2: the streams (a record field each), before the passes that bind them.
    if (withStreams) {
        const QJsonValue streams = root.value(QStringLiteral("streams"));
        if (!streams.isArray() || streams.toArray().size() > kMaxModeStreams) {
            *error = QStringLiteral("\"streams\" is a list of at most %1 streams").arg(kMaxModeStreams);
            return false;
        }
        for (const QJsonValue &entry : streams.toArray()) {
            StreamDeclaration stream;
            if (!parseStreamDeclaration(entry, &stream, error))
                return false;
            for (const StreamDeclaration &earlier : program.streams) {
                if (earlier.name == stream.name || earlier.field == stream.field) {
                    *error = QStringLiteral("two streams share the name '%1' or the field '%2'")
                                 .arg(QString::fromLatin1(stream.name), QString::fromLatin1(stream.field));
                    return false;
                }
            }
            program.streams.append(stream);
        }
    }
    // N3.3 (D16 point 2): the storage buffers and images, before the passes that bind them; names are unique across
    // the streams, the buffers and the images (a draw's "storage", "instance_from" and "indirect" name either).
    const auto storageNameTaken = [&program](const QByteArray &name) {
        for (const StreamDeclaration &s : program.streams) {
            if (s.name == name)
                return true;
        }
        return program.storageBuffer(name) != nullptr || program.storageImage(name) != nullptr;
    };
    if (withBuffers) {
        const QJsonValue buffers = root.value(QStringLiteral("buffers"));
        if (!buffers.isArray() || buffers.toArray().size() > kMaxStorageBuffers) {
            *error = QStringLiteral("\"buffers\" is a list of at most %1 storage buffers").arg(kMaxStorageBuffers);
            return false;
        }
        for (const QJsonValue &entry : buffers.toArray()) {
            StorageBufferDeclaration buffer;
            if (!parseStorageBuffer(entry, &buffer, error))
                return false;
            if (storageNameTaken(buffer.name)) {
                *error = QStringLiteral("the storage buffer '%1' shares its name with a stream, buffer or image")
                             .arg(QString::fromLatin1(buffer.name));
                return false;
            }
            program.buffers.append(buffer);
        }
    }
    if (withImages) {
        const QJsonValue images = root.value(QStringLiteral("images"));
        if (!images.isArray() || images.toArray().size() > kMaxStorageImages) {
            *error = QStringLiteral("\"images\" is a list of at most %1 storage images").arg(kMaxStorageImages);
            return false;
        }
        for (const QJsonValue &entry : images.toArray()) {
            StorageImageDeclaration image;
            if (!parseStorageImage(entry, &image, error))
                return false;
            if (storageNameTaken(image.name)) {
                *error = QStringLiteral("the storage image '%1' shares its name with a stream, buffer or image")
                             .arg(QString::fromLatin1(image.name));
                return false;
            }
            program.images.append(image);
        }
    }
    // N3.1: the scene targets, before the passes that name them.
    if (withTargets) {
        const QJsonValue targets = root.value(QStringLiteral("targets"));
        if (!targets.isArray() || targets.toArray().size() > kMaxSceneTargets) {
            *error = QStringLiteral("\"targets\" is a list of at most %1 targets").arg(kMaxSceneTargets);
            return false;
        }
        for (const QJsonValue &entry : targets.toArray()) {
            TargetDeclaration target;
            if (!parseTargetDeclaration(entry, &target, error))
                return false;
            for (const TargetDeclaration &earlier : program.targets) {
                if (earlier.name == target.name) {
                    *error = QStringLiteral("two targets are named '%1'").arg(QString::fromLatin1(target.name));
                    return false;
                }
            }
            program.targets.append(target);
        }
        // N3.4 (D17 point 2): each transparency target's owner, borrowed attachments and derived layout.
        if (!deriveTransparencyTargets(program.targets, error))
            return false;
        // ABI 69: every scaled target of a program has one scale (one scaled card).
        int scaleNum = 0;
        int scaleDen = 0;
        for (const TargetDeclaration &t : program.targets) {
            if (!t.scaled())
                continue;
            if (scaleNum && (t.scaleNum != scaleNum || t.scaleDen != scaleDen)) {
                *error = QStringLiteral("every scaled target of a program has one scale ('%1' differs)")
                             .arg(QString::fromLatin1(t.name));
                return false;
            }
            scaleNum = t.scaleNum;
            scaleDen = t.scaleDen;
        }
    }
    const auto targetIndex = [&program](const QString &name) {
        for (int t = 0; t < int(program.targets.size()); ++t) {
            if (program.targets.at(t).name == name.toLatin1())
                return t;
        }
        return -1;
    };
    bool drawn[kMaxSceneTargets] = {};       // a pass drew into the target before (a capture copies what was drawn)
    QList<QByteArray> bloomSteps;            // N3.4: the bloom steps so far (a later sampler reads "<step>.glow")
    int defocusSteps = 0;
    const auto glowOf = [&bloomSteps](const QByteArray &texture) {
        const qsizetype dot = texture.indexOf('.');
        return dot > 0 && texture.mid(dot + 1) == kGlowAttachment && bloomSteps.contains(texture.left(dot));
    };
    // N5.2c: the environment steps so far (a later sampler reads "<step>.environment", with mips).
    QList<QByteArray> environmentSteps;
    const auto environmentOf = [&environmentSteps](const QByteArray &texture) {
        const qsizetype dot = texture.indexOf('.');
        return dot > 0 && texture.mid(dot + 1) == kEnvironmentAttachment && environmentSteps.contains(texture.left(dot));
    };
    for (int i = 0; i < declared.size(); ++i) {
        QJsonObject o = declared.at(i).toObject();
        ModePass pass;
        pass.name = o.value(QStringLiteral("name")).toString().toLatin1();
        if (o.contains(QStringLiteral("when"))) {
            // ABI 42 (N5.6): the entry's own parser never sees it (each holds its exact keys).
            pass.when = o.value(QStringLiteral("when")).toString().toLatin1();
            o.remove(QStringLiteral("when"));
            if (!passName(pass.when)) {
                *error = QStringLiteral("pass %1: \"when\" names a record u32 scalar (the entry records only at a "
                                        "record where it is not 0)").arg(i);
                return false;
            }
        }
        const QByteArray fragmentPack = packs.at(packIndex++);
        const bool vertex = o.value(QStringLiteral("vertex")).toBool(false); // N3.2
        const QByteArray vertexPack = vertex ? packs.at(packIndex++) : QByteArray();
        const QByteArray drawParametersPack = vertex && o.contains(QStringLiteral("batches")) ? packs.at(packIndex++)
                                                                                              : QByteArray();
        const QJsonObject meshShader = o.value(QStringLiteral("mesh_shader")).toObject(); // ABI 86
        if (!meshShader.isEmpty()) {
            pass.meshStage = packs.at(packIndex++);
            if (meshShader.value(QStringLiteral("task")).toBool(false))
                pass.taskStage = packs.at(packIndex++);
        }
        // N3.4 (D17 choice D): a transparent pass's sorted pack, last.
        const QByteArray sortedPack = o.value(QStringLiteral("sorted")).toBool(false) ? packs.at(packIndex++)
                                                                                     : QByteArray();
        QShader coreFragment;                 // N3.4: a composite step's fragment is the core's
        if (o.contains(QStringLiteral("composite"))) {
            // N3.4 (D17 point 5): a surface pass whose fragment is the core's, its samplers named by the step.
            CompositeForm form = CompositeForm::Overlay;
            const QJsonValue scene = o.value(QStringLiteral("scene"));
            const QJsonValue glow = o.value(QStringLiteral("glow"));
            const bool withGlow = o.contains(QStringLiteral("glow"));
            // ABI 29: the scene's frame, when declared ("window": Python's scene drawn through Quick's window, unturned;
            // ABI 35: "oriented": drawn in the content's orientation, Python's orient_visualizer_scene_frame).
            const bool withFrame = o.contains(QStringLiteral("scene_frame"));
            const QJsonValue frame = o.value(QStringLiteral("scene_frame"));
            // ABI 48 (N5.5): "shafts": "<target>.<attachment>" (overlay_glow only): a shaft level, its red the rays'
            // light, read at the glow's uv, times the mode's u_shaft_colour and the scene's coverage, added into the
            // glow; without a "glow" the shafts alone (Python's composite where Glow is 0).
            const bool withShafts = o.contains(QStringLiteral("shafts"));
            const QJsonValue shafts = o.value(QStringLiteral("shafts"));
            const QByteArray shaftTexture = shafts.toString().toLatin1();
            // ABI 49 (N5.3): "fade": "none" (overlay and overlay_glow only, the forms that read u_fade): the composite's
            // u_fade is a constant 1, for a program whose own passes already carry the content fade (Sphere's
            // per-fragment fade over its translucent shells); without it the composite applies the fade as before.
            const bool withFade = o.contains(QStringLiteral("fade"));
            const QJsonValue fade = o.value(QStringLiteral("fade"));
            const bool parsed = parseCompositeForm(o.value(QStringLiteral("composite")).toString(), &form);
            const bool glowForm = form == CompositeForm::OverlayGlow || form == CompositeForm::OpaqueGlow; // N5.2c
            const bool glowNeeded = glowForm && !withShafts;
            if (!parsed
                || o.size() != 3 + (withGlow ? 1 : 0) + (withFrame ? 1 : 0) + (withShafts ? 1 : 0)
                                   + (withFade ? 1 : 0)
                || (withFade && (fade != QJsonValue(QStringLiteral("none"))
                                 || (form != CompositeForm::Overlay && form != CompositeForm::OverlayGlow)))
                || !passName(pass.name)
                || !fragmentPack.isEmpty() || !scene.isString() || !targetTextureName(scene.toString().toLatin1())
                || (withGlow && !glowForm) || (glowNeeded && !withGlow)
                || (withGlow && !glowOf(glow.toString().toLatin1()))
                || (withShafts && (form != CompositeForm::OverlayGlow || !shafts.isString()
                                   || !targetTextureName(shaftTexture) || glowOf(shaftTexture)
                                   || environmentOf(shaftTexture)))
                || (withFrame && frame != QJsonValue(QStringLiteral("window"))
                    && frame != QJsonValue(QStringLiteral("oriented")))) {
                *error = QStringLiteral("pass %1 is a composite step {\"name\", \"composite\": overlay, overlay_glow, "
                                        "opaque_glow or opaque, \"scene\": \"<target>.<attachment>\", \"glow\": \"<bloom "
                                        "step>.glow\" (the glow forms only, a bloom step before it), \"shafts\"?: "
                                        "\"<target>.<attachment>\" (overlay_glow only; its glow then optional), "
                                        "\"scene_frame\"?: \"window\" or \"oriented\", \"fade\"?: \"none\" "
                                        "(overlay and overlay_glow only)} "
                                        "with an empty pack").arg(i);
                return false;
            }
            pass.compositeFadeNone = withFade;                                                      // ABI 49
            pass.sceneFrameWindow = withFrame && frame == QJsonValue(QStringLiteral("window"));
            pass.sceneFrameOriented = withFrame && frame == QJsonValue(QStringLiteral("oriented")); // ABI 35
            pass.compositeShafts = withShafts;                                                      // ABI 48
            pass.compositeGlow = withGlow;
            coreFragment = withShafts ? compositeShaftsShader(withGlow) : compositeShader(form);
            QJsonArray samplers;
            samplers.append(QJsonObject { { QStringLiteral("name"), QStringLiteral("uScene") },
                                          { QStringLiteral("texture"), scene.toString() },
                                          { QStringLiteral("filter"), QStringLiteral("nearest") },
                                          { QStringLiteral("wrap"), QStringLiteral("clamp") },
                                          { QStringLiteral("mips"), QStringLiteral("none") } });
            if (withGlow) {
                samplers.append(QJsonObject { { QStringLiteral("name"), QStringLiteral("uBloom") },
                                              { QStringLiteral("texture"), glow.toString() },
                                              { QStringLiteral("filter"), QStringLiteral("linear") },
                                              { QStringLiteral("wrap"), QStringLiteral("clamp") },
                                              { QStringLiteral("mips"), QStringLiteral("none") } });
            }
            if (withShafts) {                 // ABI 48: half the allocation, read linear at the glow's uv (Python's)
                samplers.append(QJsonObject { { QStringLiteral("name"), QLatin1String(kShaftsSampler) },
                                              { QStringLiteral("texture"), shafts.toString() },
                                              { QStringLiteral("filter"), QStringLiteral("linear") },
                                              { QStringLiteral("wrap"), QStringLiteral("clamp") },
                                              { QStringLiteral("mips"), QStringLiteral("none") } });
            }
            const char *blend = form == CompositeForm::Overlay ? "alpha"
                : form == CompositeForm::OverlayGlow           ? "premultiplied"
                                                               : "replace";
            o = QJsonObject { { QStringLiteral("name"), QString::fromLatin1(pass.name) },
                              { QStringLiteral("blend"), QLatin1String(blend) },
                              { QStringLiteral("samplers"), samplers } };
            pass.stage = StageKind::Composite;
            pass.compositeForm = form;
        }
        if (o.contains(QStringLiteral("environment"))) {
            // N5.2c (N4.j): a photo environment step (post_stages.h) with an empty pack: an item texture (never a
            // target's) copied into a mipped texture of the declared size, read later as "<step>.environment".
            const QJsonValue source = o.value(QStringLiteral("environment"));
            const QJsonValue size = o.value(QStringLiteral("size"));
            const QByteArray texture = source.toString().toLatin1();
            const QJsonArray sides = size.toArray();
            const bool sized = size.isArray() && sides.size() == 2 && sides.at(0).isDouble() && sides.at(1).isDouble()
                && sides.at(0).toDouble() == std::floor(sides.at(0).toDouble())
                && sides.at(1).toDouble() == std::floor(sides.at(1).toDouble())
                && sides.at(0).toDouble() >= 1.0 && sides.at(1).toDouble() >= 1.0
                && sides.at(0).toDouble() <= double(kMaxEnvironmentSide)
                && sides.at(1).toDouble() <= double(kMaxEnvironmentSide);
            if (o.size() != 3 || !passName(pass.name) || !fragmentPack.isEmpty() || !source.isString()
                || !passName(texture) || targetTextureName(texture) || !sized) {
                *error = QStringLiteral("pass %1 is an environment step {\"name\", \"environment\": an item texture, "
                                        "\"size\": [w, h] (1 to %2)} with an empty pack").arg(i).arg(kMaxEnvironmentSide);
                return false;
            }
            if (targetIndex(QString::fromLatin1(pass.name)) >= 0 || bloomSteps.contains(pass.name)
                || environmentSteps.contains(pass.name) || environmentSteps.size() >= kMaxEnvironmentStages) {
                *error = QStringLiteral("environment step '%1': at most %2 environment steps, each named apart from every "
                                        "target and step (its texture is \"%1.environment\")")
                             .arg(QString::fromLatin1(pass.name)).arg(kMaxEnvironmentStages);
                return false;
            }
            pass.stage = StageKind::Environment;
            pass.target = -1;
            pass.environmentSource = texture;
            pass.environmentSize = QSize(int(sides.at(0).toDouble()), int(sides.at(1).toDouble()));
            // Its photograph, as the program's other samplers name theirs: the program waits for it (sampledTextures).
            PassSampler photo;
            photo.name = QByteArrayLiteral("uPhoto");
            photo.texture = texture;
            photo.binding = 1;
            pass.samplers.append(photo);
            environmentSteps.append(pass.name);
        } else if (o.contains(QStringLiteral("transparency_resolve")) || o.contains(QStringLiteral("bloom"))
            || o.contains(QStringLiteral("defocus"))) {
            // N3.4 (D17): a stage step with an empty pack (its shaders are the core's).
            if (!parseStageStep(o, i, fragmentPack, program, drawn, &bloomSteps, &defocusSteps, pass, error))
                return false;
        } else if (o.contains(QStringLiteral("clear_depth"))) {
            // ABI 49 (N5.3): a depth-clear entry with an empty pack: the target's depth to the far value (every sample,
            // the whole texture), its colour kept, before the draw pass that follows it (Sphere's silhouette masks,
            // Python's glClear(GL_DEPTH_BUFFER_BIT) between its layers). Never a cube or transparency target (a cube's
            // faces clear at their runs; a transparency target's depth is its owner's).
            pass.depthClear = true;
            pass.target = targetIndex(o.value(QStringLiteral("clear_depth")).toString());
            if (o.size() != 2 || !passName(pass.name) || pass.target < 0 || !fragmentPack.isEmpty()
                || !program.targets.at(pass.target).depth || program.targets.at(pass.target).cube
                || program.targets.at(pass.target).transparency()) {
                *error = QStringLiteral("pass %1 is a depth-clear entry {\"name\": an identifier, \"clear_depth\": a "
                                        "declared target with depth (not a cube or transparency target)} with an empty "
                                        "pack").arg(i);
                return false;
            }
            if (!drawn[pass.target]) {
                *error = QStringLiteral("depth clear '%1' clears target '%2' before any pass drew into it (its first run "
                                        "clears it)")
                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(program.targets.at(pass.target).name));
                return false;
            }
            program.targets[pass.target].depthClear = true;
        } else if (o.contains(QStringLiteral("upscale"))) {
            // ABI 70 (the whole-scene upscale, P2.1): DLSS from the scaled scene into its out, an empty pack.
            if (!parseUpscaleStep(o, i, fragmentPack, program, drawn, pass, error))
                return false;
            drawn[pass.target] = true;        // ABI 96: what follows may read what the step wrote
        } else if (o.contains(QStringLiteral("prefilter"))) {
            // ABI 42 (N5.6): a cube target's prefilter step (cube_prefilter.h) with an empty pack: every level of every
            // face from the level above, after the passes that drew its faces this record.
            pass.prefilter = true;
            pass.target = targetIndex(o.value(QStringLiteral("prefilter")).toString());
            pass.prefilterEvery = !o.contains(QStringLiteral("deepest"));
            if (o.size() != (pass.prefilterEvery ? 2 : 3) || !passName(pass.name) || pass.target < 0
                || !fragmentPack.isEmpty() || !program.targets.at(pass.target).cube
                || (!pass.prefilterEvery
                    && !parseDrawCount(o.value(QStringLiteral("deepest")), false, &pass.prefilterDeepest))) {
                *error = QStringLiteral("pass %1 is a prefilter step {\"name\": an identifier, \"prefilter\": a declared "
                                        "cube target, \"deepest\"?: a level, or the record u32 or setting naming it} with "
                                        "an empty pack").arg(i);
                return false;
            }
            if (!drawn[pass.target]) {
                *error = QStringLiteral("prefilter '%1' filters cube '%2' before any pass drew a face of it")
                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(program.targets.at(pass.target).name));
                return false;
            }
        } else if (o.contains(QStringLiteral("capture"))) {
            // N3.1: a capture step of a target (D14 point 5), no fragment of its own.
            pass.capture = true;
            pass.target = targetIndex(o.value(QStringLiteral("capture")).toString());
            if (o.size() != 2 || !passName(pass.name) || pass.target < 0 || !fragmentPack.isEmpty()) {
                *error = QStringLiteral("pass %1 is a capture step {\"name\": an identifier, \"capture\": a declared "
                                        "target} with an empty pack").arg(i);
                return false;
            }
            if (!drawn[pass.target]) {
                *error = QStringLiteral("capture '%1' copies target '%2' before any pass drew into it")
                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(program.targets.at(pass.target).name));
                return false;
            }
            if (program.targets.at(pass.target).transparency() || program.targets.at(pass.target).mips
                || program.targets.at(pass.target).cube || program.targets.at(pass.target).depthOnly()) {
                *error = QStringLiteral("capture '%1': a transparency, mipped, cube or depth-only target has no capture "
                                        "(N3.4, ABI 42, ABI 83)").arg(QString::fromLatin1(pass.name));
                return false;
            }
            TargetDeclaration &target = program.targets[pass.target];
            target.capture = true;
            target.colour[0].read = true;
        } else if (o.contains(QStringLiteral("compute"))) {
            // N3.3 (D16 point 1): a compute entry, its one pack a compute shader.
            pass.compute = true;
            if (!parseComputeEntry(o, pass, error))
                return false;
            pass.computeShader = unpacking.shader(fragmentPack);
            if (!checkComputePass(pass, program, error) || !checkComparing(pass, { &pass.computeShader }, error))
                return false;
            for (const PassSampler &s : pass.samplers) {
                if (!targetTextureName(s.texture))
                    continue;
                if (!checkTargetSampler(pass, s, program.targets, error))
                    return false;
                const qsizetype dot = s.texture.indexOf('.');
                const int t = targetIndex(QString::fromLatin1(s.texture.left(dot)));
                const QByteArray attachment = s.texture.mid(dot + 1);
                if (t >= 0 && !drawn[t] && attachment != "capture_colour" && attachment != "capture_depth"
                    && !program.targets.at(t).previousFrame) {
                    *error = QStringLiteral("compute entry '%1': the sampler '%2' reads '%3' before any pass of the frame "
                                            "drew it (a target read as the frame before declares \"previous_frame\": "
                                            "true)").arg(QString::fromLatin1(pass.name), QString::fromLatin1(s.name),
                                                         QString::fromLatin1(s.texture));
                    return false;
                }
            }
        } else {
            static const QStringList allowed = { QStringLiteral("name"), QStringLiteral("blend"),
                                                 QStringLiteral("samplers"), QStringLiteral("target"),
                                                 QStringLiteral("attachments"), QStringLiteral("depth"),
                                                 // N3.2 (D15): its own vertex stage and geometry
                                                 QStringLiteral("vertex"), QStringLiteral("topology"),
                                                 QStringLiteral("vertices"), QStringLiteral("instances"),
                                                 QStringLiteral("first_vertex"), QStringLiteral("mesh"),
                                                 QStringLiteral("instance_from"), QStringLiteral("storage"),
                                                 QStringLiteral("cull"), QStringLiteral("front_face"),
                                                 QStringLiteral("indirect"), QStringLiteral("draw_count"),
                                                 QStringLiteral("batches"), QStringLiteral("batch_count"),
                                                 QStringLiteral("sorted"), QStringLiteral("face"), // N3.4; ABI 42
                                                 QStringLiteral("viewport"), // ABI 37: "content" or "allocation"
                                                 QStringLiteral("shading_rate"), // ABI 66: "2x2"
                                                 QStringLiteral("mesh_shader") };
            bool known = true;
            for (auto it = o.begin(); it != o.end(); ++it)
                known = known && allowed.contains(it.key());
            if (!known || !passName(pass.name)
                || (o.contains(QStringLiteral("vertex")) && !o.value(QStringLiteral("vertex")).isBool())
                || !parseBlendValue(o.value(QStringLiteral("blend")), &pass.blend, &pass.customBlend, &pass.blendState)) {
                *error = QStringLiteral("pass %1 is {\"name\": an identifier, \"blend\": replace, alpha, premultiplied or "
                                        "add, \"samplers\" (optional): [...], \"target\", \"attachments\", \"depth\" "
                                        "(optional, N3.1)}").arg(i);
                return false;
            }
            if (o.contains(QStringLiteral("target"))) {
                pass.target = targetIndex(o.value(QStringLiteral("target")).toString());
                if (pass.target < 0) {
                    *error = QStringLiteral("pass '%1' draws into '%2', which is no declared target")
                                 .arg(QString::fromLatin1(pass.name), o.value(QStringLiteral("target")).toString());
                    return false;
                }
            }
            if (!parseGeometry(o, pass, vertex, error) // N3.2, before the outputs take the pass's blend
                || !parseSamplers(o.value(QStringLiteral("samplers")), pass, error)
                || !parsePassTargetState(o, pass, program.targets, error)
                || !transparentPassState(o, pass, program.targets, !sortedPack.isEmpty(), error)) // N3.4
                return false;
            const QString mixed = mixedBlendRefusal(pass.outputs, pass.name, ""); // ABI 47 (R-256)
            if (!mixed.isEmpty()) {
                *error = mixed;
                return false;
            }
            if (o.contains(QStringLiteral("mesh_shader"))) {
                // ABI 86 (N6.7): a mesh stage, for a plain draw into a scene target.
                static const QStringList meshKeys = { QStringLiteral("groups"), QStringLiteral("task"),
                                                      QStringLiteral("depth_first"), QStringLiteral("per_triangle") };
                const QJsonArray groups = meshShader.value(QStringLiteral("groups")).toArray();
                const QJsonValue perTriangle = meshShader.value(QStringLiteral("per_triangle"));
                bool ok = groups.size() == 3 && !pass.meshStage.isEmpty() && pass.target >= 0
                    && !program.targets.at(pass.target).transparency() && !pass.batched() && pass.indirect.isEmpty()
                    && pass.frontSelector.kind != DrawCount::Kind::Named && sortedPack.isEmpty()
                    && !o.contains(QStringLiteral("shading_rate")) && !o.contains(QStringLiteral("face"))
                    && (perTriangle.isUndefined() || perTriangle.isArray());
                for (auto it = meshShader.begin(); it != meshShader.end(); ++it)
                    ok = ok && meshKeys.contains(it.key());
                for (const QString &key : { QStringLiteral("task"), QStringLiteral("depth_first") })
                    ok = ok && (!meshShader.contains(key) || meshShader.value(key).isBool());
                for (int a = 0; ok && a < 3; ++a)
                    ok = parseDrawCount(groups.at(a), false, &pass.groups[a]);
                pass.depthFirst = meshShader.value(QStringLiteral("depth_first")).toBool(false); // ABI 95
                for (const QJsonValue &entry : perTriangle.toArray()) {
                    const QByteArray name = entry.toString().toLatin1();
                    ok = ok && shaderIdentifier(name) && !pass.perTriangle.contains(name);
                    pass.perTriangle.append(name);
                }
                if (!ok) {
                    *error = QStringLiteral("pass '%1': \"mesh_shader\" is {\"groups\": [x, y, z] (numbers or names), "
                                            "\"task\"?: true, \"depth_first\"?: true, \"per_triangle\"?: [names]} with "
                                            "its SPIR-V packs, on a plain draw into a scene target (not batched, "
                                            "indirect, transparent, a cube's or at a coarse rate)")
                                 .arg(QString::fromLatin1(pass.name));
                    return false;
                }
                if (vertex && !pass.perTriangle.isEmpty()) {
                    *error = QStringLiteral("pass '%1': \"per_triangle\" is a pass's that stands on its mesh stage "
                                            "alone: its vertex stage has no value for a triangle")
                                 .arg(QString::fromLatin1(pass.name));
                    return false;
                }
            }
            if (o.contains(QStringLiteral("viewport"))) {
                // ABI 37 (N4.i): "allocation" draws the core's triangle over the scene target's whole allocation (its
                // viewport and scissor), as Python draws a post pass over its SceneTarget's allocation (the trails'
                // edges, trails.py: what lands in the slack is what Python's motion blur gather reads there); the
                // default "content" is the content viewport every pass on a target draws over.
                const QJsonValue viewport = o.value(QStringLiteral("viewport"));
                const bool allocation = viewport == QJsonValue(QStringLiteral("allocation"));
                if ((!allocation && viewport != QJsonValue(QStringLiteral("content")))
                    || (allocation && (pass.target < 0 || vertex || pass.meshShader()
                                       || program.targets.at(pass.target).transparency()))) {
                    *error = QStringLiteral("pass '%1': \"viewport\" is \"content\" or \"allocation\" (the latter only "
                                            "for a pass on the core's triangle into a scene target that is not a "
                                            "transparency target)").arg(QString::fromLatin1(pass.name));
                    return false;
                }
                pass.allocationViewport = allocation;
            }
            if (o.contains(QStringLiteral("shading_rate"))) {
                // ABI 66 (Small_Changes box 2.2): a coarse per-draw shading rate, "<width>x<height>" in pixels per
                // fragment invocation, one of QRhi's coarse rates; the build admits it only where the device supports
                // it at the pass's sample count.
                static const QStringList rates = { QStringLiteral("1x2"), QStringLiteral("2x1"), QStringLiteral("2x2"),
                                                   QStringLiteral("2x4"), QStringLiteral("4x2"), QStringLiteral("4x4") };
                const QString rate = o.value(QStringLiteral("shading_rate")).toString();
                if (!rates.contains(rate)) {
                    *error = QStringLiteral("pass '%1': \"shading_rate\" is one of %2")
                                 .arg(QString::fromLatin1(pass.name), rates.join(QStringLiteral(", ")));
                    return false;
                }
                pass.shadingRate = QSize(rate.section(QLatin1Char('x'), 0, 0).toInt(),
                                         rate.section(QLatin1Char('x'), 1, 1).toInt());
            }
            // ABI 42 (N5.6): a pass into a cube target draws one face ("face": 0..5, OpenGL's order), as probe.py's
            // capture calls its draw per face (a face's view is the pass's own: its settings, "<member>@<pass>"); it
            // draws rows up (the cube-map convention) and so may not cull (rule 4's front face is the unflipped one's).
            const bool cubeTarget = pass.target >= 0 && program.targets.at(pass.target).cube;
            const QJsonValue face = o.value(QStringLiteral("face"));
            if (cubeTarget != o.contains(QStringLiteral("face"))
                || (cubeTarget && (!face.isDouble() || face.toDouble() != std::floor(face.toDouble())
                                   || face.toDouble() < 0.0 || face.toDouble() >= double(kCubeFaces)
                                   || pass.cull != PassCull::None || !pass.frontSelector.name.isEmpty()
                                   || pass.allocationViewport))) {
                *error = QStringLiteral("pass '%1': a pass into a cube target declares its \"face\" (0 to 5) and draws "
                                        "unculled over its content viewport; no other pass declares a face")
                             .arg(QString::fromLatin1(pass.name));
                return false;
            }
            pass.face = cubeTarget ? int(face.toDouble()) : -1;
            for (const PassSampler &s : pass.samplers) {
                if (!targetTextureName(s.texture))
                    continue;
                if (glowOf(s.texture))
                    continue;                 // N3.4: a bloom step's glow (the core's), made before this pass
                if (environmentOf(s.texture))
                    continue;                 // N5.2c: an environment step's copy (the core's, mipped), made before it
                const int read = targetIndex(QString::fromLatin1(s.texture.left(s.texture.indexOf('.'))));
                if (read >= 0 && program.targets.at(read).transparency()) {
                    *error = QStringLiteral("pass '%1': the sampler '%2' reads the transparency target '%3', which only "
                                            "its resolve step reads (N3.4)").arg(QString::fromLatin1(pass.name),
                                                                                 QString::fromLatin1(s.name),
                                                                                 QString::fromLatin1(s.texture));
                    return false;
                }
                if (!checkTargetSampler(pass, s, program.targets, error))
                    return false;
                // Audit 2, M4: a target read before any pass of the frame drew it holds the frame before (and, at
                // more than one sample, resolves nothing wrote): only where the target declares that it is read so.
                const qsizetype dot = s.texture.indexOf('.');
                const QByteArray attachment = s.texture.mid(dot + 1);
                const int t = targetIndex(QString::fromLatin1(s.texture.left(dot)));
                if (t >= 0 && !drawn[t] && attachment != "capture_colour" && attachment != "capture_depth"
                    && !program.targets.at(t).previousFrame) {
                    *error = QStringLiteral("pass '%1': the sampler '%2' reads '%3' before any pass of the frame drew "
                                            "target '%4' (a target read as the frame before declares "
                                            "\"previous_frame\": true)")
                                 .arg(QString::fromLatin1(pass.name), QString::fromLatin1(s.name),
                                      QString::fromLatin1(s.texture),
                                      QString::fromLatin1(program.targets.at(t).name));
                    return false;
                }
            }
        }
        for (const ModePass &earlier : program.passes) {
            if (earlier.name == pass.name) {
                *error = QStringLiteral("two passes are named '%1'").arg(QString::fromLatin1(pass.name));
                return false;
            }
        }
        if (!pass.capture && !pass.compute && !pass.prefilter && !pass.depthClear // ABI 49
            && !pass.upscale                                                       // ABI 70
            && pass.stage != StageKind::TransparencyResolve
            && pass.stage != StageKind::Bloom && pass.stage != StageKind::Defocus
            && pass.stage != StageKind::Environment) {
            pass.fragment = coreFragment.isValid() ? coreFragment : unpacking.shader(fragmentPack); // N3.4
            if (!pass.fragment.isValid()) {
                *error = QStringLiteral("pass '%1': the fragment pack does not load (a .qsb from tools/regen_qrc.py's "
                                        "baker)").arg(QString::fromLatin1(pass.name));
                return false;
            }
            if (vertex) {
                // N3.2: its vertex pack (and a batched pass's draw-parameters pack, when given).
                pass.vertex = unpacking.shader(vertexPack);
                for (const QShaderDescription::BuiltinVariable &v : pass.vertex.description().inputBuiltinVariables())
                    pass.readsVertexIndex = pass.readsVertexIndex || v.type == QShaderDescription::VertexIndexBuiltin;
                if (!drawParametersPack.isEmpty())
                    pass.vertexDrawParameters = unpacking.shader(drawParametersPack);
                if (!pass.vertex.isValid() || (!drawParametersPack.isEmpty() && !pass.vertexDrawParameters.isValid())) {
                    *error = QStringLiteral("pass '%1': its vertex pack does not load").arg(QString::fromLatin1(pass.name));
                    return false;
                }
            }
            if (!checkPass(pass, program.targets, error)
                || !checkComparing(pass, { &pass.fragment, &pass.vertex }, error) // ABI 83
                || !checkMeshStages(pass, error))                                 // ABI 86
                return false;
            if (!sortedPack.isEmpty()                                                          // N3.4
                && !checkSortedPack(pass, unpacking.shader(sortedPack), program.targets, error))
                return false;
            if (pass.target >= 0)
                drawn[pass.target] = true;
        }
        program.passes.append(pass);
    }
    // ABI 70: every prev_<name> member follows a member <name> of some pass, of its type and size (never another prev_).
    for (const ModePass &pass : program.passes) {
        if (!pass.block.valid())
            continue;
        for (const BlockMember &member : pass.block.members()) {
            if (!member.name.startsWith("prev_") || member.name.size() <= 5)
                continue;
            const QByteArray followed = member.name.mid(5);
            const BlockMember *found = nullptr;
            for (const ModePass &other : program.passes) {
                if (other.block.valid() && (found = other.block.member(followed)))
                    break;
            }
            if (!found || followed.startsWith("prev_") || found->type != member.type || found->size != member.size
                || found->count != member.count) {
                *error = QStringLiteral("pass '%1': '%2' follows no member '%3' of the program's passes of its type and "
                                        "size").arg(QString::fromLatin1(pass.name), QString::fromLatin1(member.name),
                                                    QString::fromLatin1(followed));
                return false;
            }
            if (!program.prevNames.contains(followed))
                program.prevNames.append(followed);
        }
    }
    // N3.4 (D17 point 2): every pass on a transparency target precedes its one resolve step, and nothing samples or
    // captures the owner, or blooms from it, between the target's first pass and its resolve.
    if (!checkTransparencyOrder(program, error))
        return false;
    // ABI 42 (N5.6): "when" skips a draw pass (a resolve and a composite among them) or a defocus step, whose work
    // adds onto a target only (skipped, it adds nothing). Never a compute entry (its trigger says when it has work), a
    // capture, a cube face or a prefilter (a cube is whole every record), a bloom or an environment step (what they
    // make is read later: skipped, the last record's would be), or (ABI 49) a depth clear (its draw pass's own "when"
    // says whether that draws).
    for (const ModePass &pass : program.passes) {
        if (!pass.when.isEmpty() && (pass.compute || pass.capture || pass.face >= 0 || pass.prefilter || pass.depthClear
                                     || pass.upscale                                           // ABI 70
                                     || pass.stage == StageKind::Bloom || pass.stage == StageKind::Environment)) {
            *error = QStringLiteral("pass '%1': \"when\" is a draw pass's or a defocus step's (not a compute "
                                    "entry, capture, cube face, prefilter, depth clear, bloom or environment step)")
                         .arg(QString::fromLatin1(pass.name));
            return false;
        }
    }
    // ABI 49 (N5.3): a depth clear is followed at once by a draw pass on its target (the run it begins).
    for (int p = 0; p < int(program.passes.size()); ++p) {
        const ModePass &pass = program.passes.at(p);
        if (!pass.depthClear)
            continue;
        const ModePass *next = p + 1 < int(program.passes.size()) ? &program.passes.at(p + 1) : nullptr;
        if (!next || next->stage != StageKind::None || next->capture || next->compute || next->stepOfItsOwn()
            || next->target != pass.target) {
            *error = QStringLiteral("depth clear '%1': the entry after it is a draw pass on target '%2'")
                         .arg(QString::fromLatin1(pass.name), QString::fromLatin1(program.targets.at(pass.target).name));
            return false;
        }
    }
    // ABI 60 (8.W): a persistent target is drawn by draw passes alone (no step, depth clear or transparency target
    // onto it), at least one, consecutive (one run a record) and without "when" (its key keeps or draws its run whole).
    for (int t = 0; t < int(program.targets.size()); ++t) {
        if (!program.targets.at(t).persistent)
            continue;
        int first = -1;
        int previous = -1;
        bool plain = true;
        for (int p = 0; p < int(program.passes.size()); ++p) {
            const ModePass &pass = program.passes.at(p);
            if (pass.target != t || pass.capture)
                continue;                     // a capture reads it (what it holds)
            plain = plain && pass.stage == StageKind::None && !pass.compute && !pass.stepOfItsOwn() && pass.face < 0
                && pass.when.isEmpty() && (first < 0 || p == previous + 1);
            if (first < 0)
                first = p;
            previous = p;
        }
        bool owned = false;
        for (const TargetDeclaration &other : program.targets)
            owned = owned || other.owner == t;
        if (!plain || first < 0 || owned) {
            *error = QStringLiteral("persistent target '%1': its passes are draw passes without \"when\", at least "
                                    "one, consecutive, and no transparency target is of it")
                         .arg(QString::fromLatin1(program.targets.at(t).name));
            return false;
        }
    }
    // ABI 42 (N5.6): at most one check entry ("readback") a program, its buffer not a geometry buffer.
    int checks = 0;
    for (const ModePass &pass : program.passes) {
        if (pass.readback.isEmpty())
            continue;
        const StorageBufferDeclaration *results = program.storageBuffer(pass.readback);
        if (++checks > 1 || !results || results->geometry) {
            *error = QStringLiteral("compute entry '%1': one check entry a program, its readback a declared storage "
                                    "buffer (not a geometry buffer)").arg(QString::fromLatin1(pass.name));
            return false;
        }
    }
    // ABI 42 (N5.6): a cube target's six faces are each drawn by a pass, and one prefilter step follows every pass that
    // draws it (its levels are made from what the faces hold), before any pass reads it.
    for (int t = 0; t < int(program.targets.size()); ++t) {
        if (!program.targets.at(t).cube)
            continue;
        bool faces[kCubeFaces] = {};
        int prefilters = 0;
        int lastDraw = -1;
        int filtered = -1;
        int firstRead = -1;
        for (int p = 0; p < int(program.passes.size()); ++p) {
            const ModePass &pass = program.passes.at(p);
            if (pass.target == t && pass.face >= 0) {
                faces[pass.face] = true;
                lastDraw = p;
            }
            if (pass.prefilter && pass.target == t) {
                ++prefilters;
                filtered = p;
            }
            for (const PassSampler &s : pass.samplers) {
                if (firstRead < 0 && s.texture.startsWith(program.targets.at(t).name + '.'))
                    firstRead = p;
            }
        }
        bool all = true;
        for (const bool f : faces)
            all = all && f;
        if (!all || prefilters != 1 || filtered < lastDraw || (firstRead >= 0 && firstRead < filtered)) {
            *error = QStringLiteral("cube target '%1': each of its six faces is drawn by a pass, then one prefilter step "
                                    "follows them before any pass reads it")
                         .arg(QString::fromLatin1(program.targets.at(t).name));
            return false;
        }
    }
    // Audit 2, M4: a target read as the frame before is one a pass of the frame draws (else nothing ever writes it).
    for (int t = 0; t < int(program.targets.size()); ++t) {
        if (program.targets.at(t).previousFrame && !drawn[t]) {
            *error = QStringLiteral("target '%1' is read as the frame before, but no pass draws into it")
                         .arg(QString::fromLatin1(program.targets.at(t).name));
            return false;
        }
    }
    // ABI 33 (N5.4): a mipped target no defocus step reads is drawable and makes its own chains after each run on it
    // (selfMips); a sampler reads the levels of no defocus layer (its levels are its step's, made where it reads them).
    for (int t = 0; t < int(program.targets.size()); ++t) {
        TargetDeclaration &target = program.targets[t];
        bool layer = false;
        for (const ModePass &pass : program.passes)
            layer = layer || (pass.stage == StageKind::Defocus && pass.stageSource == t);
        target.selfMips = target.mips && !layer;
        if (target.mips && !layer && !drawn[t]) {
            *error = QStringLiteral("mipped target '%1': no pass draws into it and no defocus step reads it")
                         .arg(QString::fromLatin1(target.name));
            return false;
        }
    }
    for (const ModePass &pass : program.passes) {
        for (const PassSampler &s : pass.samplers) {
            if (s.mips == SamplerMips::None || !targetTextureName(s.texture) || environmentOf(s.texture))
                continue;                     // N5.2c: an environment step's copy holds its levels (the box kernel's)
            const int t = targetIndex(QString::fromLatin1(s.texture.left(s.texture.indexOf('.'))));
            // ABI 42: a cube target's levels are its prefilter step's (never a defocus layer's).
            if (t >= 0 && !program.targets.at(t).selfMips && !program.targets.at(t).cube) {
                *error = QStringLiteral("pass '%1': the sampler '%2' reads mips of the defocus layer '%3' (its levels "
                                        "are its defocus step's)").arg(QString::fromLatin1(pass.name),
                                                                       QString::fromLatin1(s.name),
                                                                       QString::fromLatin1(program.targets.at(t).name));
                return false;
            }
            if (t < 0) {
                *error = QStringLiteral("pass '%1': the sampler '%2' reads mips of '%3', which has none")
                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(s.name),
                                  QString::fromLatin1(s.texture));
                return false;                 // a bloom step's glow is one level
            }
            // ABI 33: the attachment's chain is the core's box kernel's (RGBA16F images: scene_targets.h).
            TargetDeclaration &read = program.targets[t];
            const int colour = read.colourIndex(s.texture.mid(s.texture.indexOf('.') + 1));
            if (colour < 0 || read.colour.at(colour).format != TargetFormat::RGBA16F) {
                *error = QStringLiteral("pass '%1': the sampler '%2' reads mips of '%3': a self-mipped target's levels "
                                        "are made for an rgba16f attachment only (the core's box kernel)")
                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(s.name),
                                  QString::fromLatin1(s.texture));
                return false;
            }
            read.colour[colour].mipsRead = true;
        }
    }
    // A capture whose depth a pass samples reads its target's (the parse of every sampler is done here).
    for (TargetDeclaration &target : program.targets)
        target.depthRead = target.depthRead || (target.capture && target.captureDepthRead && target.depth);
    // N3.1: a capture is read only after a capture step of its target made it in the same record.
    bool captured[kMaxSceneTargets] = {};
    for (const ModePass &pass : program.passes) {
        if (pass.capture) {
            captured[pass.target] = true;
            continue;
        }
        for (const PassSampler &s : pass.samplers) {
            if (!targetTextureName(s.texture))
                continue;
            const qsizetype dot = s.texture.indexOf('.');
            const QByteArray attachment = s.texture.mid(dot + 1);
            const int t = targetIndex(QString::fromLatin1(s.texture.left(dot)));
            if ((attachment == "capture_colour" || attachment == "capture_depth") && t >= 0 && !captured[t]) {
                *error = QStringLiteral("pass '%1': the sampler '%2' reads '%3' before a capture step of its target "
                                        "makes it").arg(QString::fromLatin1(pass.name), QString::fromLatin1(s.name),
                                                       QString::fromLatin1(s.texture));
                return false;
            }
        }
    }
    // N3.2: what a pass binds is declared: its storage and indirect streams by kind; an instance source that is a stream
    // is an instance stream (any other name is a mesh, sent as data).
    const auto stream = [&program](const QByteArray &name) -> const StreamDeclaration * {
        for (const StreamDeclaration &s : program.streams) {
            if (s.name == name)
                return &s;
        }
        return nullptr;
    };
    for (ModePass &pass : program.passes) {
        const QString label = QString::fromLatin1(pass.name);
        // N3.3 (D16 point 2): a storage buffer serves as a draw's storage, its per-instance input (with "vertex" in its
        // usage) or its indirect commands (with "indirect"); a sampler reads a storage image of its own dimensions.
        for (const PassStorage &st : pass.storage) {
            const StreamDeclaration *s = stream(st.stream);
            if ((!s || s->kind != StreamKind::Storage) && !program.storageBuffer(st.stream)) {
                *error = QStringLiteral("pass '%1' binds '%2' to '%3', which is no storage stream or storage buffer")
                             .arg(label, QString::fromLatin1(st.name), QString::fromLatin1(st.stream));
                return false;
            }
        }
        const StorageBufferDeclaration *indirectBuffer = pass.indirect.isEmpty() ? nullptr
                                                                                 : program.storageBuffer(pass.indirect);
        if (!pass.indirect.isEmpty() && (!stream(pass.indirect) || stream(pass.indirect)->kind != StreamKind::Indirect)
            && !(indirectBuffer && indirectBuffer->indirect)) {
            *error = QStringLiteral("pass '%1' draws from '%2', which is no indirect stream or storage buffer with "
                                    "\"indirect\" usage").arg(label, QString::fromLatin1(pass.indirect));
            return false;
        }
        const StorageBufferDeclaration *instanceBuffer = pass.instanceFrom.isEmpty()
            ? nullptr : program.storageBuffer(pass.instanceFrom);
        if (instanceBuffer && !instanceBuffer->vertex) {
            *error = QStringLiteral("pass '%1' takes its instances from the storage buffer '%2', which has no \"vertex\" "
                                    "usage").arg(label, QString::fromLatin1(pass.instanceFrom));
            return false;
        }
        for (PassSampler &s : pass.samplers) {
            const StorageImageDeclaration *image = program.storageImage(s.texture);
            // ABI 42: a cube target's attachment is read by a samplerCube, and only by one (6: samplerDimensions).
            const qsizetype dot = s.texture.indexOf('.');
            const int read = dot > 0 ? targetNamed(program.targets, s.texture.left(dot)) : -1;
            const bool cube = read >= 0 && program.targets.at(read).cube;
            const int expected = image ? image->dimensions : cube ? kCubeSamplerDimensions : 2;
            if (expected != s.dimensions) {
                *error = QStringLiteral("pass '%1': the sampler '%2' (%3) reads '%4', a %5 texture")
                             .arg(label, QString::fromLatin1(s.name),
                                  s.dimensions == kCubeSamplerDimensions ? QStringLiteral("samplerCube")
                                                                         : QStringLiteral("sampler%1D").arg(s.dimensions),
                                  QString::fromLatin1(s.texture),
                                  expected == kCubeSamplerDimensions ? QStringLiteral("cube")
                                                                     : QStringLiteral("%1D").arg(expected));
                return false;
            }
            if (image && s.mips != SamplerMips::None) {
                *error = QStringLiteral("pass '%1': the sampler '%2' reads a storage image, which has no mips")
                             .arg(label, QString::fromLatin1(s.name));
                return false;
            }
        }
        const StreamDeclaration *source = pass.instanceFrom.isEmpty() ? nullptr : stream(pass.instanceFrom);
        if (source && source->kind != StreamKind::Instance) {
            *error = QStringLiteral("pass '%1' takes its instances from '%2', which is no instance stream")
                         .arg(label, QString::fromLatin1(pass.instanceFrom));
            return false;
        }
        if ((!pass.mesh.isEmpty() && (stream(pass.mesh) || program.storageBuffer(pass.mesh) || program.storageImage(pass.mesh)))
            || pass.instanceFrom == kBuiltinQuadMesh) {
            *error = QStringLiteral("pass '%1': its mesh '%2' names a stream, or its instances the built-in quad")
                         .arg(label, QString::fromLatin1(pass.mesh));
            return false;
        }
    }
    // ABI 82: which colour attachments each pass and step reads (a capture's own copy is not the attachment). A target
    // read by anything this does not name resolves at every run.
    for (ModePass &pass : program.passes) {
        for (const PassSampler &s : pass.samplers) {
            const qsizetype dot = s.texture.indexOf('.');
            const int t = dot > 0 ? targetNamed(program.targets, s.texture.left(dot)) : -1;
            const int a = t >= 0 ? program.targets.at(t).colourIndex(s.texture.mid(dot + 1)) : -1;
            if (a < 0)
                continue;
            const TargetAttachment &read = program.targets.at(t).colour.at(a);
            if (read.borrowed)
                pass.colourReads[program.targets.at(t).owner] |= quint8(1u << read.ownerColour);
            else
                pass.colourReads[t] |= quint8(1u << a);
        }
        if (pass.capture && pass.target >= 0)
            pass.colourReads[pass.target] |= 1u;
        if (pass.stage == StageKind::Bloom && pass.stageSource >= 0)
            pass.colourReads[pass.stageSource] |= quint8(1u << pass.stageAttachment);
    }
    for (int t = 0; t < int(program.targets.size()); ++t) {
        quint32 named = 0;
        for (const ModePass &pass : std::as_const(program.passes))
            named |= pass.colourReads[t];
        TargetDeclaration &target = program.targets[t];
        target.resolveEachRun = false;
        for (int a = 0; a < int(target.colour.size()); ++a)
            target.resolveEachRun = target.resolveEachRun || (target.colour.at(a).read && !(named & (1u << a)));
    }
    program.generation = generations.fetchAndAddRelaxed(1) + 1;
    *out = program;
    return true;
}

QJsonObject ModeProgram::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("generation"), double(generation));
    QJsonArray list;
    for (const ModePass &pass : passes) {
        QJsonObject p;
        p.insert(QStringLiteral("name"), QString::fromLatin1(pass.name));
        p.insert(QStringLiteral("blend"), passBlendName(pass.blend));
        p.insert(QStringLiteral("block"), pass.block.valid() ? QJsonValue(pass.block.toJson()) : QJsonValue());
        p.insert(QStringLiteral("conventions"), pass.conventions);
        p.insert(QStringLiteral("uv"), passUvName(pass.uv));
        QJsonArray samplers;
        for (const PassSampler &s : pass.samplers)
            samplers.append(s.toJson());
        p.insert(QStringLiteral("samplers"), samplers);
        // N3.1
        p.insert(QStringLiteral("target"), pass.target >= 0 ? QJsonValue(QString::fromLatin1(targets.at(pass.target).name))
                                                            : QJsonValue(QStringLiteral("surface")));
        p.insert(QStringLiteral("capture"), pass.capture);
        if (pass.face >= 0)
            p.insert(QStringLiteral("face"), pass.face);         // ABI 42
        if (pass.prefilter)
            p.insert(QStringLiteral("prefilter"), pass.prefilterEvery ? QJsonValue(true)    // ABI 42, 82
                                                                    : pass.prefilterDeepest.toJson());
        if (pass.upscale) {                                     // ABI 70
            const auto name = [this](int t, int a) {
                return QString::fromLatin1(targets.at(t).name + '.'
                                           + (a == -2 ? QByteArray("depth") : targets.at(t).colour.at(a).name));
            };
            QJsonArray jitter;
            for (const UpscaleJitter &j : pass.upscaleJitter)
                jitter.append(QJsonArray { QString::fromLatin1(j.member), j.x, j.y, j.sign });
            p.insert(QStringLiteral("upscale"), QJsonObject {
                { QStringLiteral("method"), upscaleMethodName(pass.upscaleMethod) },
                { QStringLiteral("colour"), name(pass.upscaleColour, pass.upscaleColourAttachment) },
                { QStringLiteral("depth"), name(pass.upscaleColour, -2) },
                { QStringLiteral("motion"), name(pass.upscaleMotion, pass.upscaleMotionAttachment) },
                { QStringLiteral("out"), name(pass.target, pass.upscaleOutAttachment) },
                { QStringLiteral("jitter"), jitter },
                { QStringLiteral("jitter_sign"), QJsonArray { pass.upscaleJitterSign.x(), pass.upscaleJitterSign.y() } },
                { QStringLiteral("camera"), pass.upscaleCameraPass >= 0
                      ? QJsonValue(QStringLiteral("%1.%2").arg(QString::fromLatin1(passes.at(pass.upscaleCameraPass).name),
                                                               QString::fromLatin1(pass.upscaleCameraMember)))
                      : QJsonValue() },
                { QStringLiteral("quality"),
                  pass.upscaleQuality == 1 ? QStringLiteral("balanced") : QStringLiteral("quality") },
                { QStringLiteral("model"), pass.upscaleModel
                      ? QString(QChar('a' - 1 + pass.upscaleModel)) : QString() } });
        }
        if (pass.depthClear)
            p.insert(QStringLiteral("clear_depth"), true);       // ABI 49
        // N3.4 (D17): a stage entry.
        p.insert(QStringLiteral("stage"), stageKindName(pass.stage));
        if (pass.stage == StageKind::TransparencyResolve || pass.stage == StageKind::Bloom
            || pass.stage == StageKind::Defocus) {
            p.insert(QStringLiteral("stage_source"), QString::fromLatin1(targets.at(pass.stageSource).name));
        }
        if (pass.stage == StageKind::TransparencyResolve)
            p.insert(QStringLiteral("alpha"), pass.coverageAlpha ? QStringLiteral("coverage") : QStringLiteral("keep"));
        if (pass.stage == StageKind::Bloom)
            p.insert(QStringLiteral("stage_attachment"),
                     QString::fromLatin1(targets.at(pass.stageSource).colour.at(pass.stageAttachment).name));
        if (pass.stage == StageKind::Composite) {
            p.insert(QStringLiteral("composite"), compositeFormName(pass.compositeForm));
            if (pass.compositeShafts) // ABI 48: the shafts' composite (with the glow, or the shafts alone)
                p.insert(QStringLiteral("shafts"), pass.compositeGlow ? QStringLiteral("with_glow")
                                                                     : QStringLiteral("alone"));
            if (pass.compositeFadeNone) // ABI 49 (N5.3): its u_fade a constant 1
                p.insert(QStringLiteral("fade"), QStringLiteral("none"));
        }
        if (pass.stage == StageKind::Environment) { // N5.2c
            p.insert(QStringLiteral("environment"), QString::fromLatin1(pass.environmentSource));
            p.insert(QStringLiteral("size"), QJsonArray { pass.environmentSize.width(), pass.environmentSize.height() });
        }
        if (pass.sceneFrameWindow)
            p.insert(QStringLiteral("scene_frame"), QStringLiteral("window")); // ABI 29
        if (pass.sceneFrameOriented)
            p.insert(QStringLiteral("scene_frame"), QStringLiteral("oriented")); // ABI 35
        if (pass.allocationViewport)
            p.insert(QStringLiteral("viewport"), QStringLiteral("allocation")); // ABI 37
        if (!pass.shadingRate.isEmpty()) // ABI 66
            p.insert(QStringLiteral("shading_rate"),
                     QStringLiteral("%1x%2").arg(pass.shadingRate.width()).arg(pass.shadingRate.height()));
        p.insert(QStringLiteral("sorted_pack"), pass.sorted.isValid());
        QJsonArray outputs;
        for (const PassOutput &output : pass.outputs)
            outputs.append(QJsonObject { { QStringLiteral("write"), output.write },
                                         { QStringLiteral("blend"), passBlendName(output.blend) } });
        p.insert(QStringLiteral("attachments"), outputs);
        p.insert(QStringLiteral("depth"), QJsonObject { { QStringLiteral("test"), depthTestName(pass.depthTest) },
                                                        { QStringLiteral("write"), pass.depthWrite } });
        if (pass.depthBias != 0 || pass.depthSlopeBias != 0.0f) // ABI 83
            p.insert(QStringLiteral("depth_bias"), QJsonArray { pass.depthBias, double(pass.depthSlopeBias) });
        p.insert(QStringLiteral("frag_depth"), pass.fragDepth);
        if (pass.customBlend)
            p.insert(QStringLiteral("blend_state"), blendJson(pass.blendState)); // N3.2
        if (pass.ownGeometry()) {
            // N3.2 (D15): its own vertex stage and geometry (ABI 95: "vertex": false, its mesh stage's alone).
            QJsonObject g;
            g.insert(QStringLiteral("vertex"), pass.ownVertex());
            g.insert(QStringLiteral("topology"), QLatin1String(kTopologyNames[int(pass.topology)]));
            g.insert(QStringLiteral("vertices"), drawCountJson(pass.vertices));
            g.insert(QStringLiteral("instances"), drawCountJson(pass.instances));
            g.insert(QStringLiteral("first_vertex"), double(pass.firstVertex));
            g.insert(QStringLiteral("mesh"), QString::fromLatin1(pass.mesh));
            g.insert(QStringLiteral("instance_from"), QString::fromLatin1(pass.instanceFrom));
            QJsonArray inputs;
            for (const PassInput &in : pass.inputs)
                inputs.append(QJsonObject { { QStringLiteral("name"), QString::fromLatin1(in.name) },
                                            { QStringLiteral("location"), in.location },
                                            { QStringLiteral("components"), in.components } });
            g.insert(QStringLiteral("inputs"), inputs);
            QJsonArray storage;
            for (const PassStorage &st : pass.storage)
                storage.append(QJsonObject { { QStringLiteral("name"), QString::fromLatin1(st.name) },
                                             { QStringLiteral("stream"), QString::fromLatin1(st.stream) },
                                             { QStringLiteral("binding"), st.binding } });
            g.insert(QStringLiteral("storage"), storage);
            g.insert(QStringLiteral("cull"), QLatin1String(kCullNames[int(pass.cull)]));
            g.insert(QStringLiteral("front_face"), pass.frontSelector.kind == DrawCount::Kind::Named
                         ? drawCountJson(pass.frontSelector)
                         : QJsonValue(pass.frontClockwise ? QStringLiteral("cw") : QStringLiteral("ccw")));
            g.insert(QStringLiteral("indirect"), QString::fromLatin1(pass.indirect));
            g.insert(QStringLiteral("draw_count"), drawCountJson(pass.drawCount));
            g.insert(QStringLiteral("batches"), QString::fromLatin1(pass.batches));
            g.insert(QStringLiteral("batch_count"), drawCountJson(pass.batchCount));
            g.insert(QStringLiteral("draw_parameters_pack"), pass.vertexDrawParameters.isValid());
            if (pass.meshShader()) {
                // ABI 86 (N6.7)
                QJsonObject ms { { QStringLiteral("groups"), QJsonArray { drawCountJson(pass.groups[0]),
                                                                          drawCountJson(pass.groups[1]),
                                                                          drawCountJson(pass.groups[2]) } },
                                 { QStringLiteral("mesh"), pass.meshInfo.toJson() } };
                if (pass.taskInfo.valid)
                    ms.insert(QStringLiteral("task"), pass.taskInfo.toJson());
                if (pass.depthFirst)          // ABI 95
                    ms.insert(QStringLiteral("depth_first"), true);
                QJsonArray perTriangle;
                for (const QByteArray &name : pass.perTriangle)
                    perTriangle.append(QString::fromLatin1(name));
                if (!perTriangle.isEmpty())
                    ms.insert(QStringLiteral("per_triangle"), perTriangle);
                g.insert(QStringLiteral("mesh_shader"), ms);
            }
            p.insert(QStringLiteral("geometry"), g);
        }
        if (!pass.when.isEmpty())
            p.insert(QStringLiteral("when"), QString::fromLatin1(pass.when)); // ABI 42 (N5.6)
        if (pass.compute) {
            // N3.3 (D16): a compute entry.
            QJsonObject c;
            c.insert(QStringLiteral("trigger"), pass.trigger.toJson());
            if (!pass.readback.isEmpty())
                c.insert(QStringLiteral("readback"), QString::fromLatin1(pass.readback)); // ABI 42
            if (!pass.groupsOver.isEmpty()) {
                c.insert(QStringLiteral("groups"), QJsonObject { { QStringLiteral("over"),
                                                                    QString::fromLatin1(pass.groupsOver) } });
            } else {
                c.insert(QStringLiteral("groups"), QJsonArray { drawCountJson(pass.groups[0]), drawCountJson(pass.groups[1]),
                                                                drawCountJson(pass.groups[2]) });
            }
            QJsonArray bindings;
            for (const ComputeBinding &b : pass.computeBindings)
                bindings.append(b.toJson());
            c.insert(QStringLiteral("bindings"), bindings);
            c.insert(QStringLiteral("local_size"), QJsonArray { double(pass.localSize[0]), double(pass.localSize[1]),
                                                                double(pass.localSize[2]) });
            c.insert(QStringLiteral("compute_member"), pass.computeMemberOffset >= 0);
            p.insert(QStringLiteral("compute"), c);
        }
        list.append(p);
    }
    o.insert(QStringLiteral("passes"), list);
    QJsonArray declaredBuffers; // N3.3
    for (const StorageBufferDeclaration &b : buffers)
        declaredBuffers.append(b.toJson());
    o.insert(QStringLiteral("buffers"), declaredBuffers);
    QJsonArray declaredImages;
    for (const StorageImageDeclaration &i : images)
        declaredImages.append(i.toJson());
    o.insert(QStringLiteral("images"), declaredImages);
    QJsonArray declaredStreams;
    for (const StreamDeclaration &s : streams)
        declaredStreams.append(s.toJson());
    o.insert(QStringLiteral("streams"), declaredStreams);
    QJsonArray declaredTargets;
    for (const TargetDeclaration &target : targets)
        declaredTargets.append(target.toJson());
    o.insert(QStringLiteral("targets"), declaredTargets);
    QJsonArray declaredUnread; // ABI 26
    for (const QByteArray &name : unread)
        declaredUnread.append(QString::fromLatin1(name));
    o.insert(QStringLiteral("unread"), declaredUnread);
    return o;
}

QList<QByteArray> ModeProgram::sampledTextures() const
{
    // The item's textures only (N3.1: a scene target's "<target>.<attachment>" is the core's own, never sent; N3.3: so
    // is a storage image).
    QList<QByteArray> names;
    for (const ModePass &pass : passes) {
        for (const PassSampler &s : pass.samplers) {
            if (!targetTextureName(s.texture) && !storageImage(s.texture) && !names.contains(s.texture))
                names.append(s.texture);
        }
    }
    return names;
}

const StorageBufferDeclaration *ModeProgram::storageBuffer(const QByteArray &name) const
{
    for (const StorageBufferDeclaration &b : buffers) {
        if (b.name == name)
            return &b;
    }
    return nullptr;
}

const StorageImageDeclaration *ModeProgram::storageImage(const QByteArray &name) const
{
    for (const StorageImageDeclaration &i : images) {
        if (i.name == name)
            return &i;
    }
    return nullptr;
}

bool ModeProgram::hasCompute() const
{
    for (const ModePass &pass : passes) {
        if (pass.compute)
            return true;
    }
    return false;
}

bool ModeProgram::computeOnDrawOnly() const
{
    for (const ModePass &pass : passes) {
        if (pass.compute && pass.trigger.kind != ComputeTrigger::Kind::Draw)
            return false;
    }
    return true;
}

void ModeProgram::passTargetSizes(const QSize &surface, const QList<TargetDeclaration> *sized,
                                  QList<QSize> *out, const QSize &scene, const QSize &scaledScene) const
{
    const QList<TargetDeclaration> &list = sized && sized->size() == targets.size() ? *sized : targets;
    out->resize(passes.size());               // in place: no allocation once the capacity holds the passes
    for (qsizetype p = 0; p < passes.size(); ++p) {
        const ModePass &pass = passes.at(p);
        const TargetDeclaration *target = pass.target >= 0 ? &list.at(pass.target) : nullptr;
        (*out)[p] = !target ? surface
                  : !target->surfaceSized() ? target->size
                  : target->scaled() && !scaledScene.isEmpty() ? scaledScene
                  : scene.isEmpty() ? surface : scene;
    }
}

bool ModeProgram::drawsScaledScene(int p) const
{
    if (p < 0 || p >= int(passes.size()))
        return false;
    const int t = passes.at(p).target;
    return t >= 0 && t < int(targets.size()) && targets.at(t).surfaceSized() && targets.at(t).scaled();
}

bool ModeProgram::sceneScale(int *num, int *den) const
{
    for (const TargetDeclaration &t : targets) {
        if (t.scaled()) {
            *num = t.scaleNum;
            *den = t.scaleDen;
            return true;
        }
    }
    return false;
}

bool ModeProgram::drawsSurfaceSizedScene(int p) const
{
    if (p < 0 || p >= int(passes.size()))
        return false;
    const int t = passes.at(p).target;
    return t >= 0 && t < int(targets.size()) && targets.at(t).surfaceSized();
}

bool ModeProgram::sceneFrameWindow() const
{
    bool composite = false;
    for (const ModePass &pass : passes) {
        if (pass.stage != StageKind::Composite)
            continue;
        if (!pass.sceneFrameWindow)
            return false;
        composite = true;
    }
    return composite;
}

bool ModeProgram::sceneFrameOriented() const
{
    bool composite = false;
    for (const ModePass &pass : passes) {
        if (pass.stage != StageKind::Composite)
            continue;
        if (!pass.sceneFrameOriented)
            return false;
        composite = true;
    }
    return composite;
}

QString ModeProgram::turnedStagesRefusal(const ModeCard &card) const
{
    if (!card.valid || (card.quarters & 3) == 0 || sceneFrameWindow())
        return QString();
    if (sceneFrameOriented()) {
        if (card.hasSceneOriented)
            return QString();                 // ABI 35: Python's oriented SceneTarget (sceneAnchor)
        return QStringLiteral("refused: a turned card (quarters %1) of a program drawn in the content's orientation "
                              "(\"scene_frame\": \"oriented\") carries no scene_oriented and scene_from_window "
                              "(Python's oriented scene frame, rendering/native/mode.py mode_card; ABI 35)")
            .arg(card.quarters);
    }
    for (const ModePass &pass : passes) {
        if (pass.stage == StageKind::Bloom || pass.stage == StageKind::Composite) {
            return QStringLiteral("refused: pass '%1' is a %2 step under a turned card (quarters %3); a turned card's "
                                  "surface is turned against Python's SceneTarget, so the item-anchored bloom and composite "
                                  "are anchored only for a program whose composite steps declare the scene's frame "
                                  "(\"scene_frame\": \"window\": Python's scene drawn through Quick's window, unturned; "
                                  "checkpoint audit 10, M3; ABI 29)")
                .arg(QString::fromLatin1(pass.name), stageKindName(pass.stage)).arg(card.quarters);
        }
    }
    return QString();
}

QString ModeProgram::textureFits(const QByteArray &texture, bool mips) const
{
    for (const ModePass &pass : passes) {
        for (const PassSampler &s : pass.samplers) {
            if (s.texture == texture && s.mips != SamplerMips::None && !mips) {
                return QStringLiteral("pass '%1': the sampler '%2' reads the mips of texture '%3', which is set without "
                                      "them").arg(QString::fromLatin1(pass.name), QString::fromLatin1(s.name),
                                                  QString::fromLatin1(texture));
            }
        }
    }
    return QString();
}

bool ModeProgram::declares(const QByteArray &member) const
{
    for (const ModePass &pass : passes) {
        if (pass.block.valid() && pass.block.member(member))
            return true;
    }
    return false;
}

bool ModeProgram::drawNames(const QByteArray &name) const
{
    const auto named = [&name](const DrawCount &c) { return c.kind == DrawCount::Kind::Named && c.name == name; };
    for (const ModePass &pass : passes) {
        if (named(pass.vertices) || named(pass.instances) || named(pass.drawCount) || named(pass.batchCount)
            || named(pass.frontSelector) || named(pass.prefilterDeepest) || (pass.batched() && pass.batches == name))
            return true;
        // N3.3: a compute entry's group counts and its field trigger.
        if (pass.meshShader() && (named(pass.groups[0]) || named(pass.groups[1]) || named(pass.groups[2])))
            return true;                      // ABI 86
        if (pass.compute && (named(pass.groups[0]) || named(pass.groups[1]) || named(pass.groups[2])
                             || (pass.trigger.kind == ComputeTrigger::Kind::Field && pass.trigger.field == name)))
            return true;
    }
    // N3.3: a storage buffer's size (a setting's: the check refuses a record field).
    for (const StorageBufferDeclaration &b : buffers) {
        if (named(b.bytes))
            return true;
    }
    return false;
}

bool ModeProgram::coreReads(const QByteArray &field) const
{
    // ABI 42 (N5.6): a pass's "when" and a geometry buffer's key: the core reads them (their shapes checked below).
    for (const ModePass &pass : passes) {
        if (pass.when == field)
            return true;
    }
    for (const StorageBufferDeclaration &b : buffers) {
        if (b.geometry && b.geometryKey == field)
            return true;
    }
    // ABI 60 (8.W): a persistent target's key (its shape checked below).
    for (const TargetDeclaration &t : targets) {
        if (t.persistent && t.persistentKey == field)
            return true;
    }
    return false;
}

bool ModeProgram::streamReads(const QByteArray &field) const
{
    for (const StreamDeclaration &s : streams) {
        if (s.field == field || s.used == field)  // the data and its used length (D15 point 4): the stream's
            return true;
    }
    return false;
}

QList<QByteArray> ModeProgram::drawnMeshes() const
{
    QList<QByteArray> names;
    const auto isStream = [this](const QByteArray &name) {
        for (const StreamDeclaration &s : streams) {
            if (s.name == name)
                return true;
        }
        return storageBuffer(name) != nullptr; // N3.3: a storage buffer is the core's own, never sent
    };
    for (const ModePass &pass : passes) {
        for (const QByteArray &name : { pass.mesh, pass.instanceFrom }) {
            if (!name.isEmpty() && name != kBuiltinQuadMesh && !isStream(name) && !names.contains(name))
                names.append(name);
        }
        for (const ComputeBinding &b : pass.computeBindings) { // N3.3: a mesh a compute entry reads
            if (b.kind == ComputeResource::Mesh && !names.contains(b.resource))
                names.append(b.resource);
        }
    }
    return names;
}

namespace {

// N5.6 (28 Nov): the program's names once, for a settings call. `declares` and `drawNames` scan every pass for one
// name, and the check, the pack and the draw numbers asked them for each of Extruded Bubble's 937 settings over its 38
// passes (9 ms a call under the GIL). Each set holds exactly the names its scan finds.
struct ProgramNames
{
    QSet<QByteArray> declared;                 // `declares`: a member of some pass's block
    QSet<QByteArray> drawn;                    // `drawNames`: a draw's, a compute entry's or a buffer size's name
    QSet<QByteArray> triggers;                 // a compute entry's field trigger
    QHash<QByteArray, QList<int>> owners;      // a member's passes (a valid block declaring it), in pass order
};

ProgramNames programNames(const ModeProgram &program)
{
    ProgramNames names;
    const auto add = [&names](const DrawCount &c) {
        if (c.kind == DrawCount::Kind::Named)
            names.drawn.insert(c.name);
    };
    for (int i = 0; i < program.passes.size(); ++i) {
        const ModePass &pass = program.passes.at(i);
        if (pass.block.valid()) {
            for (const BlockMember &member : pass.block.members()) {
                names.declared.insert(member.name);
                QList<int> &owners = names.owners[member.name];
                if (owners.isEmpty() || owners.last() != i)
                    owners.append(i);
            }
        }
        add(pass.vertices);
        add(pass.instances);
        add(pass.drawCount);
        add(pass.batchCount);
        add(pass.frontSelector);
        add(pass.prefilterDeepest);
        if (pass.batched())
            names.drawn.insert(pass.batches);
        for (int a = 0; (pass.compute || pass.meshShader()) && a < 3; ++a)
            add(pass.groups[a]);
        if (pass.compute) {
            if (pass.trigger.kind == ComputeTrigger::Kind::Field) {
                names.drawn.insert(pass.trigger.field);
                names.triggers.insert(pass.trigger.field);
            }
        }
    }
    for (const StorageBufferDeclaration &b : program.buffers)
        add(b.bytes);
    return names;
}

} // namespace

bool SettingValues::fromJson(const QJsonObject &settings, SettingValues *out, QString *error)
{
    SettingValues made;
    made.names.reserve(settings.size());
    made.given.reserve(settings.size());
    made.numbers.reserve(settings.size());
    // The object's keys are in order (QJsonObject::keys): Python counts on it to hand over the numbers alone.
    for (auto it = settings.begin(); it != settings.end(); ++it) {
        const QJsonValue value = it.value();
        double number = 0.0;
        if (settingNumber(value, &number)) { // a boolean as 0 or 1; a negative zero arrives as "-0"
            made.given.append(kPlain);
            made.numbers.append(number);
        } else if (value.isArray()) {
            const QJsonArray items = value.toArray();
            for (const QJsonValue &item : items) {
                if (!settingNumber(item, &number)) {
                    *error = QStringLiteral("'%1' holds a value that is not a number").arg(it.key());
                    return false;
                }
                made.numbers.append(number);
            }
            made.given.append(int(items.size()));
        } else {
            *error = QStringLiteral("'%1' is not a number or a list of numbers").arg(it.key());
            return false;
        }
        made.names.append(it.key().toLatin1());
    }
    *out = made;
    return true;
}

QJsonObject SettingValues::toJson() const
{
    const auto written = [](double number) { // as it came (settingNumber)
        return number == 0.0 && std::signbit(number) ? QJsonValue(QStringLiteral("-0")) : QJsonValue(number);
    };
    QJsonObject o;
    int first = 0;
    for (int i = 0; i < int(names.size()); ++i) {
        const QString name = QString::fromLatin1(names.at(i));
        if (given.at(i) == kPlain) {
            o.insert(name, written(numbers.at(first)));
        } else {
            QJsonArray list;
            for (int k = 0; k < given.at(i); ++k)
                list.append(written(numbers.at(first + k)));
            o.insert(name, list);
        }
        first += count(i);
    }
    return o;
}

bool SettingValues::holds(const double *other) const
{
    return numbers.isEmpty() || std::memcmp(numbers.constData(), other, size_t(numbers.size()) * sizeof(double)) == 0;
}

namespace {

// N3.2: item pixels (the item's own unrotated coordinates, y down; a pass with its own vertex stage) to the drawn
// target's clip space in OpenGL form, column-major: the oriented coordinate of the item pixel (the Oscilloscope's
// physicalPoint inverted), the target pixel of that oriented coordinate (the card's item_from_window after
// window_from_target, inverted), and the target's clip space (its top row at +1). With no card: target pixels.
void itemClipMatrix(const ModeCard &card, const QSize &target, const float *correction, double *out)
{
    // phys -> oriented: o = R p + t (2x2 and translation).
    double r[4] = { 1, 0, 0, 1 };
    double t[2] = { 0, 0 };
    double a[6] = { 1, 0, 0, 0, 1, 0 }; // oriented <- target pixel (rows x, y)
    if (card.valid) {
        const double ox = card.orientedSize[0];
        const double oy = card.orientedSize[1];
        switch (card.quarters & 3) {
        case 1: // p = (oy - o.y, o.x): o.x = p.y, o.y = oy - p.x
            r[0] = 0; r[1] = 1; r[2] = -1; r[3] = 0; t[0] = 0; t[1] = oy;
            break;
        case 2:
            r[0] = -1; r[1] = 0; r[2] = 0; r[3] = -1; t[0] = ox; t[1] = oy;
            break;
        case 3: // p = (o.y, ox - o.x): o.y = p.x, o.x = ox - p.y
            r[0] = 0; r[1] = -1; r[2] = 1; r[3] = 0; t[0] = ox; t[1] = 0;
            break;
        default:
            break;
        }
        const double *w = card.windowFromTarget;
        const double *m = card.itemFromWindow;
        // a = m * w (both 2x3 affine rows)
        a[0] = m[0] * w[0] + m[1] * w[3];
        a[1] = m[0] * w[1] + m[1] * w[4];
        a[2] = m[0] * w[2] + m[1] * w[5] + m[2];
        a[3] = m[3] * w[0] + m[4] * w[3];
        a[4] = m[3] * w[1] + m[4] * w[4];
        a[5] = m[3] * w[2] + m[4] * w[5] + m[5];
    }
    // target pixel <- oriented: the inverse of a.
    const double det = a[0] * a[4] - a[1] * a[3];
    double inv[6] = { 1, 0, 0, 0, 1, 0 };
    if (det != 0.0) {
        inv[0] = a[4] / det;
        inv[1] = -a[1] / det;
        inv[3] = -a[3] / det;
        inv[4] = a[0] / det;
        inv[2] = -(inv[0] * a[2] + inv[1] * a[5]);
        inv[5] = -(inv[3] * a[2] + inv[4] * a[5]);
    }
    // target pixel <- phys: inv * (R p + t)
    const double px[3] = { inv[0] * r[0] + inv[1] * r[2], inv[0] * r[1] + inv[1] * r[3],
                           inv[0] * t[0] + inv[1] * t[1] + inv[2] };
    const double py[3] = { inv[3] * r[0] + inv[4] * r[2], inv[3] * r[1] + inv[4] * r[3],
                           inv[3] * t[0] + inv[4] * t[1] + inv[5] };
    const double w = target.width() > 0 ? double(target.width()) : 1.0;
    const double h = target.height() > 0 ? double(target.height()) : 1.0;
    // clip (OpenGL form): x = 2 tx / W - 1, y = 1 - 2 ty / H; z and w pass through. Row-major m[row][col].
    double m[4][4] = { { 2.0 / w * px[0], 2.0 / w * px[1], 0.0, 2.0 / w * px[2] - 1.0 },
                       { -2.0 / h * py[0], -2.0 / h * py[1], 0.0, 1.0 - 2.0 / h * py[2] },
                       { 0.0, 0.0, 1.0, 0.0 },
                       { 0.0, 0.0, 0.0, 1.0 } };
    if (correction) {
        // conventions.h rule 1: corrected exactly once, here (correction is column-major).
        double c[4][4];
        for (int row = 0; row < 4; ++row) {
            for (int col = 0; col < 4; ++col)
                c[row][col] = double(correction[col * 4 + row]);
        }
        double product[4][4] = {};
        for (int row = 0; row < 4; ++row) {
            for (int col = 0; col < 4; ++col) {
                for (int k = 0; k < 4; ++k)
                    product[row][col] += c[row][k] * m[k][col];
            }
        }
        std::memcpy(m, product, sizeof(m));
    }
    for (int col = 0; col < 4; ++col) {
        for (int row = 0; row < 4; ++row)
            out[col * 4 + row] = m[row][col];
    }
}

} // namespace

bool ModeProgram::needsCard() const
{
    for (const ModePass &pass : passes) {
        if (!pass.block.valid())
            continue;
        for (const BlockMember &member : pass.block.members()) {
            const ModeCoreMember *core = coreMember(member.name);
            if (core && core->fromCard)
                return true;
        }
    }
    return false;
}

bool ModeProgram::check(const fa::Schema *schema, const SettingValues *settings, bool *ready, QString *error) const
{
    *ready = false;
    // A core member declared at another size than the core fills it is refused once, here, not per frame.
    for (const ModePass &pass : passes) {
        // Audit 4 L4: D15 point 3's limit on the blocks a pass binds at dynamic offsets (its block and the conventions).
        if (int(pass.block.valid()) + int(pass.conventions) > kMaxDynamicOffsetBlocks) {
            *error = QStringLiteral("pass '%1' binds more than %2 blocks at dynamic offsets")
                         .arg(QString::fromLatin1(pass.name)).arg(kMaxDynamicOffsetBlocks);
            return false;
        }
        if (!pass.block.valid())
            continue;
        for (const BlockMember &member : pass.block.members()) {
            const ModeCoreMember *core = coreMember(member.name);
            if (core && member.components() * member.count != core->components) {
                *error = QStringLiteral("pass '%1' declares the core member '%2' with %3 number(s); the core fills %4")
                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(member.name))
                             .arg(member.components() * member.count).arg(core->components);
                return false;
            }
        }
    }
    const ProgramNames names = programNames(*this);
    const auto declaresName = [&names](const QByteArray &name) { return names.declared.contains(name); };
    const auto drawsName = [&names](const QByteArray &name) { return names.drawn.contains(name); };
    // N5.6: the record's field names once, not a scan of them for every setting and member (937 settings and 1776
    // members under Extruded Bubble, over its 137 fields).
    QHash<QByteArray, const fa::Field *> fieldNames;
    for (quint32 i = 0; schema && i < schema->fieldCount; ++i)
        fieldNames.insert(QByteArray(schema->fields[i].name), &schema->fields[i]);
    if (schema) {
        // ABI 26: each unread name is a field of the record that the program reads nowhere (never a way to leave a read
        // field unchecked, never a name the record lacks).
        for (const QByteArray &name : unread) {
            bool field = false;
            for (quint32 i = 0; i < schema->fieldCount && !field; ++i)
                field = name == schema->fields[i].name;
            if (!field) {
                *error = QStringLiteral("unknown: the program leaves '%1' unread, which is no field of the record")
                             .arg(QString::fromLatin1(name));
                return false;
            }
            if (declaresName(name) || drawsName(name) || streamReads(name) || coreReads(name)) {
                *error = QStringLiteral("the program leaves the record's field '%1' unread, yet a pass, draw or stream "
                                        "reads it").arg(QString::fromLatin1(name));
                return false;
            }
        }
        for (quint32 i = 0; i < schema->fieldCount; ++i) {
            const fa::Field &field = schema->fields[i];
            const QByteArray name(field.name);
            if (isModeCoreMember(name)) {
                *error = QStringLiteral("the record's field '%1' is a core member: one owner per member")
                             .arg(QString::fromLatin1(name));
                return false;
            }
            if (unread.contains(name))
                continue;                     // read by no pass of this program, by its declaration (checked above)
            if (!declaresName(name) && !drawsName(name) && !streamReads(name) && !coreReads(name)) {
                *error = QStringLiteral("unknown: the record's field '%1' is no pass's member, draw count or stream "
                                        "(an unknown name is refused)").arg(QString::fromLatin1(name));
                return false;
            }
            // N3.2: one owner a field: a block member, a draw's name or a stream. A batched pass's batch table is the one
            // field two readers share: the core reads its counts, the shader its bases (as a storage stream).
            bool batchTable = false;
            for (const ModePass &pass : passes)
                batchTable = batchTable || (pass.batched() && pass.batches == name);
            if (int(declaresName(name)) + int(drawsName(name) && !batchTable) + int(streamReads(name))
                    + int(coreReads(name)) > 1
                || (batchTable && declaresName(name))) {
                *error = QStringLiteral("the record's field '%1' fills two of a block member, a draw count and a stream: "
                                        "one owner a name").arg(QString::fromLatin1(name));
                return false;
            }
            if (drawsName(name)) {
                bool batches = false;
                for (const ModePass &pass : passes)
                    batches = batches || (pass.batched() && pass.batches == name);
                // Audit 4 L4: a batch table holds at most kMaxBatches pairs (the arena's copies and the commands).
                const bool fits = batches ? (field.kind == fa::FieldKind::U32 && field.count >= 2 && field.count % 2 == 0
                                             && field.count / 2 <= quint32(kMaxBatches))
                                          : (field.kind == fa::FieldKind::U32 && field.count == 1);
                if (!fits) {
                    *error = QStringLiteral("the record's field '%1' is a draw's %2").arg(QString::fromLatin1(name),
                        batches
                            ? QStringLiteral("batch table: a u32 array of 1 to %1 {first, count} pairs").arg(kMaxBatches)
                            : QStringLiteral("count or selector: a u32 scalar"));
                    return false;
                }
                // N3.3: a storage buffer is sized by a number or a setting, never per record; a compute entry's group
                // count from the record is bounded (an at_most rule within the device's smallest group limit, 65535).
                for (const StorageBufferDeclaration &b : buffers) {
                    if (b.bytes.kind == DrawCount::Kind::Named && b.bytes.name == name) {
                        *error = QStringLiteral("the record's field '%1' sizes the storage buffer '%2': a buffer's size "
                                                "is a number or a setting").arg(QString::fromLatin1(name),
                                                                                QString::fromLatin1(b.name));
                        return false;
                    }
                }
                for (const ModePass &pass : passes) {
                    bool group = false;
                    for (int a = 0; (pass.compute || pass.meshShader()) && a < 3; ++a)
                        group = group || (pass.groups[a].kind == DrawCount::Kind::Named && pass.groups[a].name == name);
                    if (group && (field.check != fa::FieldCheck::AtMost || field.limit > 65535u)) {
                        *error = QStringLiteral("the record's field '%1' is entry '%2''s group count: a u32 "
                                                "under an at_most rule of at most 65535")
                                     .arg(QString::fromLatin1(name), QString::fromLatin1(pass.name));
                        return false;
                    }
                }
            }
            for (const StreamDeclaration &stream : streams) {
                QString fits = stream.field == name ? streamFieldFits(stream, field) : QString();
                if (fits.isEmpty() && stream.field == name) {
                    // D15 point 4: an f32 stream's used length, a u32 scalar under an at_most rule within its count.
                    const fa::Field *used = nullptr;
                    for (quint32 u = 0; !stream.used.isEmpty() && u < schema->fieldCount; ++u) {
                        if (stream.used == schema->fields[u].name)
                            used = &schema->fields[u];
                    }
                    fits = streamUsedFits(stream, field, used);
                }
                if (!fits.isEmpty()) {
                    *error = fits;
                    return false;
                }
            }
            const QList<int> owners = names.owners.value(name);
            for (int p : owners) {
                const ModePass &pass = passes.at(p);
                const QString fits = recordFieldFits(*pass.block.member(name), field);
                if (!fits.isEmpty()) {
                    *error = QStringLiteral("pass '%1' %2").arg(QString::fromLatin1(pass.name), fits);
                    return false;
                }
            }
        }
    }
    // The settings' names (each as given, scoped ones whole), for the unfilled part's lookups.
    QSet<QByteArray> settingNames;
    if (settings) {
        settingNames.reserve(settings->names.size());
        for (int s = 0; s < int(settings->names.size()); ++s) {
            QByteArray name = settings->names.at(s);
            const QString key = QString::fromLatin1(name);
            settingNames.insert(name);
            // ABI 37 (N4.i): "<member>@<pass>" fills that member of that one pass's block over the unscoped setting
            // (the motion trails' ghosts: one pass per ghost, each at its own moment and fade, from one pack).
            const qsizetype at = name.indexOf('@');
            if (at >= 0) {
                const QByteArray member = name.left(at);
                const QByteArray scope = name.mid(at + 1);
                const ModePass *scoped = nullptr;
                for (const ModePass &pass : passes) {
                    if (pass.name == scope)
                        scoped = &pass;
                }
                if (!scoped || !scoped->block.valid() || !scoped->block.member(member)) {
                    *error = QStringLiteral("'%1' scopes a setting to pass '%2', which %3 (a scoped setting is "
                                            "\"<member>@<pass>\" of a member that pass's block declares)")
                                 .arg(key, QString::fromLatin1(scope),
                                      scoped ? QStringLiteral("does not declare '%1'").arg(QString::fromLatin1(member))
                                             : QStringLiteral("is no pass of the program"));
                    return false;
                }
                name = member;                // the member's owner rules below (never a core member or a field)
            }
            if (isModeCoreMember(name)) {
                *error = QStringLiteral("'%1' is a core member, filled by the core: a setting may not name it")
                             .arg(key);
                return false;
            }
            if (fieldNames.contains(name)) {
                *error = QStringLiteral("'%1' is the record's field: a setting may not name it").arg(key);
                return false;
            }
            if (!declaresName(name) && !drawsName(name)) {
                *error = QStringLiteral("'%1' is no pass's member or draw count (an unknown name is refused)")
                             .arg(key);
                return false;
            }
            if (declaresName(name) && drawsName(name)) {
                *error = QStringLiteral("'%1' is both a block member and a draw count: one owner a name").arg(key);
                return false;
            }
            if (drawsName(name) && settings->given.at(s) != SettingValues::kPlain) {
                *error = QStringLiteral("'%1' is a draw's count, a selector or a buffer's size: one number, not a list")
                             .arg(key);
                return false;
            }
            for (const ModePass &pass : passes) { // N3.3: new work comes with the record, never with a setting
                if (!names.triggers.contains(name))
                    break;
                if (pass.compute && pass.trigger.kind == ComputeTrigger::Kind::Field && pass.trigger.field == name) {
                    *error = QStringLiteral("'%1' is compute entry '%2''s trigger: a record field, never a setting")
                                 .arg(key, QString::fromLatin1(pass.name));
                    return false;
                }
            }
        }
    }
    if (!schema)
        return true;                         // the rest is checked when the stream is bound
    // Unfilled: a member none of the three sources fills.
    QStringList waiting;
    // N3.2: a stream's field missing from the record, and a draw's name neither the record nor the settings fill.
    for (const StreamDeclaration &stream : streams) {
        bool field = false;
        for (quint32 i = 0; i < schema->fieldCount && !field; ++i)
            field = stream.field == schema->fields[i].name;
        if (!field) {
            *error = QStringLiteral("unfilled: stream '%1' reads the record's field '%2', which the record does not hold")
                         .arg(QString::fromLatin1(stream.name), QString::fromLatin1(stream.field));
            return false;
        }
    }
    for (const ModePass &pass : passes) {
        for (const DrawCount *count : { &pass.vertices, &pass.instances, &pass.drawCount, &pass.batchCount,
                                        &pass.frontSelector }) {
            if (count->kind != DrawCount::Kind::Named)
                continue;
            const bool field = fieldNames.contains(count->name);
            if (!field && !settingNames.contains(count->name))
                waiting.append(QStringLiteral("%1.%2").arg(QString::fromLatin1(pass.name), QString::fromLatin1(count->name)));
        }
        if (pass.batched()) {
            bool field = false;
            for (quint32 i = 0; i < schema->fieldCount && !field; ++i)
                field = pass.batches == schema->fields[i].name;
            if (!field)
                waiting.append(QStringLiteral("%1.%2").arg(QString::fromLatin1(pass.name), QString::fromLatin1(pass.batches)));
        }
        // ABI 42 (N5.6): a pass's "when" is a u32 scalar of the record.
        if (!pass.when.isEmpty()) {
            const fa::Field *when = nullptr;
            for (quint32 i = 0; i < schema->fieldCount; ++i) {
                if (pass.when == schema->fields[i].name)
                    when = &schema->fields[i];
            }
            if (!when || when->kind != fa::FieldKind::U32 || when->count != 1) {
                *error = QStringLiteral("pass '%1''s \"when\" '%2' is not a u32 scalar of the record")
                             .arg(QString::fromLatin1(pass.name), QString::fromLatin1(pass.when));
                return false;
            }
        }
        if (pass.compute) {
            // N3.3: its group counts (the record or the settings) and its field trigger (the record only).
            for (const DrawCount &count : pass.groups) {
                if (count.kind != DrawCount::Kind::Named)
                    continue;
                const bool field = fieldNames.contains(count.name);
                if (!field && !settingNames.contains(count.name))
                    waiting.append(QStringLiteral("%1.%2").arg(QString::fromLatin1(pass.name),
                                                               QString::fromLatin1(count.name)));
            }
            if (pass.trigger.kind == ComputeTrigger::Kind::Field) {
                const fa::Field *trigger = nullptr;
                for (quint32 i = 0; i < schema->fieldCount; ++i) {
                    if (pass.trigger.field == schema->fields[i].name)
                        trigger = &schema->fields[i];
                }
                if (!trigger) {
                    *error = QStringLiteral("unfilled: compute entry '%1''s trigger '%2' is no field of the record")
                                 .arg(QString::fromLatin1(pass.name), QString::fromLatin1(pass.trigger.field));
                    return false;
                }
            }
        }
    }
    for (const StorageBufferDeclaration &b : buffers) { // N3.3: a buffer sized by a setting waits for it
        if (b.bytes.kind == DrawCount::Kind::Named && !settingNames.contains(b.bytes.name))
            waiting.append(QStringLiteral("buffers.%1").arg(QString::fromLatin1(b.bytes.name)));
        if (!b.geometry)
            continue;
        // ABI 42 (D3): a geometry buffer's key is the record's u32 array of kGeometryKeyWords (geometry_arena.h).
        const fa::Field *key = nullptr;
        for (quint32 i = 0; i < schema->fieldCount; ++i) {
            if (b.geometryKey == schema->fields[i].name)
                key = &schema->fields[i];
        }
        if (!key || key->kind != fa::FieldKind::U32 || key->count != quint32(kGeometryKeyWords)) {
            *error = QStringLiteral("geometry buffer '%1''s key '%2' is not the record's u32 array of %3 words")
                         .arg(QString::fromLatin1(b.name), QString::fromLatin1(b.geometryKey)).arg(kGeometryKeyWords);
            return false;
        }
    }
    // ABI 60 (8.W): a persistent target's key is a u32 scalar of the record.
    for (const TargetDeclaration &t : targets) {
        if (!t.persistent)
            continue;
        const fa::Field *key = nullptr;
        for (quint32 i = 0; i < schema->fieldCount; ++i) {
            if (t.persistentKey == schema->fields[i].name)
                key = &schema->fields[i];
        }
        if (!key || key->kind != fa::FieldKind::U32 || key->count != 1) {
            *error = QStringLiteral("persistent target '%1''s key '%2' is not a u32 scalar of the record")
                         .arg(QString::fromLatin1(t.name), QString::fromLatin1(t.persistentKey));
            return false;
        }
    }
    for (const ModePass &pass : passes) {
        if (!pass.block.valid())
            continue;
        for (const BlockMember &member : pass.block.members()) {
            if (isModeCoreMember(member.name))
                continue;
            if (fieldNames.contains(member.name) || settingNames.contains(member.name))
                continue;
            // ABI 37: or by its pass's scoped setting ("<member>@<pass>").
            if (settingNames.contains(member.name + '@' + pass.name))
                continue;
            waiting.append(QStringLiteral("%1.%2").arg(QString::fromLatin1(pass.name),
                                                       QString::fromLatin1(member.name)));
        }
    }
    if (!waiting.isEmpty()) {
        if (settings) {
            *error = QStringLiteral("unfilled: %1 filled by no core member, setting or record field")
                         .arg(waiting.join(QStringLiteral(", ")));
            return false;
        }
        return true;                         // waiting for its settings
    }
    *ready = true;
    return true;
}

SettingPlaces ModeProgram::settingPlaces(const SettingValues &settings) const
{
    const ProgramNames names = programNames(*this);
    // ABI 37 (N4.i): "<member>@<pass>" fills that member of its one pass, where the unscoped setting is then only
    // checked: one setting fills a member, so numbers can be put one by one and in any order.
    QSet<QByteArray> scoped;
    for (const QByteArray &name : settings.names) {
        if (name.contains('@'))
            scoped.insert(name);
    }
    SettingPlaces places;
    int first = 0;
    for (int i = 0; i < int(settings.names.size()); ++i) {
        const QByteArray &key = settings.names.at(i);
        const int count = settings.count(i);
        const qsizetype at = key.indexOf('@');
        const QByteArray name = at >= 0 ? key.left(at) : key;
        const QByteArray scope = at >= 0 ? key.mid(at + 1) : QByteArray();
        const QList<int> owners = names.owners.value(name);
        for (int p : owners) {
            const ModePass &pass = passes.at(p);
            if (at >= 0 && pass.name != scope)
                continue;
            const bool overridden = at < 0 && scoped.contains(name + '@' + pass.name);
            const bool build = !overridden && pass.stage == StageKind::Defocus && name == kDefocusLevelMember;
            places.members.append(SettingPlaces::Member { first, count, p, pass.block.memberIndex(name), overridden,
                                                          build });
        }
        if (names.drawn.contains(key)) {      // one number (check)
            bool build = false;
            for (const StorageBufferDeclaration &b : buffers)
                build = build || (b.bytes.kind == DrawCount::Kind::Named && b.bytes.name == key);
            places.drawn.append(SettingPlaces::Drawn { first, key, build });
        }
        first += count;
    }
    return places;
}

bool PackedSettings::put(const double *numbers, const double *before, bool *build, QString *error)
{
    const auto differs = [numbers, before](int first, int count) {
        return !before || std::memcmp(numbers + first, before + first, size_t(count) * sizeof(double)) != 0;
    };
    bool built = false;
    for (const SettingPlaces::Member &at : std::as_const(places.members)) {
        if (!differs(at.first, at.count))
            continue;
        const double *const values = numbers + at.first;
        const bool fits = at.overridden ? blocks.at(at.pass).takesAt(at.member, values, at.count, error)
                                        : blocks[at.pass].setAt(at.member, values, at.count, error);
        if (!fits)
            return false;
        built = built || at.build;
    }
    for (const SettingPlaces::Drawn &at : std::as_const(places.drawn)) {
        if (!differs(at.number, 1))
            continue;
        if (!std::isfinite(numbers[at.number])) {
            *error = QStringLiteral("'%1' is not a finite number").arg(QString::fromLatin1(at.name));
            return false;
        }
        drawn.insert(at.name, numbers[at.number]);
        built = built || at.build;
    }
    if (build)
        *build = built;
    return true;
}

bool ModeProgram::packSettings(const SettingValues &settings, PackedSettings *out, QString *error) const
{
    PackedSettings made;
    for (const ModePass &pass : passes)
        made.blocks.append(pass.block.valid() ? BlockValues(pass.block) : BlockValues());
    made.places = settingPlaces(settings);
    if (!made.put(settings.numbers.constData(), nullptr, nullptr, error))
        return false;
    *out = made;
    return true;
}

bool ModeProgram::planFrame(const fa::Schema &schema, FramePlan *plan, QString *error) const
{
    FramePlan made;
    for (int p = 0; p < passes.size(); ++p) {
        const ModePass &pass = passes.at(p);
        FramePlan::Pass steps;
        const QList<BlockMember> members = pass.block.valid() ? pass.block.members() : QList<BlockMember>();
        for (quint32 i = 0; !members.isEmpty() && i < schema.fieldCount; ++i) {
            const QByteArray name(schema.fields[i].name);
            const int member = pass.block.memberIndex(name);
            if (member < 0 || streamReads(name))
                continue;
            const QString fits = recordFieldFits(members.at(member), schema.fields[i]);
            if (!fits.isEmpty()) {
                *error = fits;
                return false;
            }
            steps.fields.append({ i, member });
        }
        for (int m = 0; m < int(members.size()); ++m) {
            const BlockMember &member = members.at(m);
            const ModeCoreMember *core = coreMember(member.name);
            if (pass.ownGeometry() && member.name == "uMatrix") {
                steps.core.append({ nullptr, m, false });
            } else if (core && core->values) {
                // ABI 49 (N5.3): a composite declared "fade": "none" draws at a constant 1 (its program's own passes
                // carry the content fade); every other pass reads the content fade as before.
                const bool one = pass.compositeFadeNone && pass.stage == StageKind::Composite && member.name == "u_fade";
                steps.core.append({ core, m, one });
            }
            if (member.name == "u_upscale_jitter")
                steps.jitter = m;
            if (!prevNames.isEmpty() && member.name.startsWith("prev_") && member.name.size() > 5)
                steps.prev.append({ m, member.name.mid(5) });
        }
        if (upscaleStep >= 0 && pass.block.valid() && drawsScaledScene(p)) {
            const QList<UpscaleJitter> &entries = passes.at(upscaleStep).upscaleJitter;
            for (int j = 0; j < int(entries.size()); ++j) {
                const int member = pass.block.memberIndex(entries.at(j).member);
                if (member >= 0)
                    steps.jittered.append({ j, member });
            }
        }
        made.passes.append(steps);
    }
    for (const QByteArray &name : prevNames) {
        for (int p = 0; p < passes.size(); ++p) {
            const int member = passes.at(p).block.valid() ? passes.at(p).block.memberIndex(name) : -1;
            if (member < 0)
                continue;
            made.followed.append({ name, p, member });
            break;
        }
    }
    *plan = made;
    return true;
}

bool ModeProgram::packFrame(const fa::Schema &schema, const FramePlan &plan, const QByteArray &record,
                            const ModeCard &card, const QSize &surfaceTarget, QList<BlockValues> &blocks, QString *error,
                            const QList<QSize> *passTargets, const float *clipCorrection,
                            const ModeCard *sceneCard, const ModeCard *scaledCard, const PackExtras *extras) const
{
    const QString turned = turnedStagesRefusal(card);
    if (!turned.isEmpty()) {
        *error = turned;                      // M3: fail closed, reported once per run of refusals
        return false;
    }
    // ABI 35: the surface's passes (the composite) read the card under the program's scene frame (a copy on the stack,
    // nothing allocated).
    ModeCard surfaceCard = card;
    surfaceCard.orientedFrame = sceneFrameOriented();
    if (quint32(record.size()) != schema.recordBytes) {
        *error = QStringLiteral("a %1-byte record is not schema 0x%2's %3").arg(record.size())
                     .arg(schema.schemaId, 0, 16).arg(schema.recordBytes);
        return false;
    }
    if (blocks.size() != passes.size()) {
        *error = QStringLiteral("no settings for this program");
        return false;
    }
    if (plan.passes.size() != passes.size()) {
        *error = QStringLiteral("no plan for this program");
        return false;
    }
    double values[16];
    for (int p = 0; p < passes.size(); ++p) {
        const ModePass &pass = passes.at(p);
        if (!pass.block.valid())
            continue;
        const QSize target = passTargets && p < passTargets->size() ? passTargets->at(p) : surfaceTarget;
        // ABI 28: a pass into a surface-sized scene target draws under the scene's card (sceneAnchor).
        const ModeCard &passCard = scaledCard && drawsScaledScene(p) ? *scaledCard
                                 : sceneCard && drawsSurfaceSizedScene(p) ? *sceneCard : surfaceCard;
        BlockValues &block = blocks[p];
        // ABI 70: a jittered member's base is the settings' value (the blocks keep last frame's jittered one).
        if (extras && extras->settings && upscaleStep >= 0 && scaledCard && drawsScaledScene(p)
            && p < extras->settings->size()) {
            for (const FramePlan::JitterStep &step : plan.passes.at(p).jittered) {
                const QByteArray base = extras->settings->at(p).memberBytesAt(step.member);
                if (!base.isEmpty())
                    block.setMemberBytesAt(step.member, base);
            }
        }
        const FramePlan::Pass &steps = plan.passes.at(p);
        for (const FramePlan::FieldStep &step : steps.fields) {
            if (!packRecordFieldAt(block, step.member, schema.fields[step.field], record, error))
                return false;
        }
        for (const FramePlan::CoreStep &step : steps.core) {
            if (!step.core) {
                // N3.2 (D15 choice H): item pixels to the drawn target's clip space, corrected once. ABI 42: a pass into
                // a cube face draws rows up (cubeTriangle's rows): the correction's clip Y negated once more, so the
                // OpenGL-form top lands on the face's last memory row, as probe.py's face framebuffer holds it.
                float cubeCorrection[16];
                const float *correction = clipCorrection;
                if (clipCorrection && pass.face >= 0) {
                    for (int c = 0; c < 16; ++c)
                        cubeCorrection[c] = (c % 4 == 1) ? -clipCorrection[c] : clipCorrection[c];
                    correction = cubeCorrection;
                }
                itemClipMatrix(passCard, target, correction, values);
                if (!block.setAt(step.member, values, 16, error))
                    return false;
                continue;
            }
            const int count = coreValues(*step.core, passCard, target, values);
            if (step.one)
                values[0] = 1.0;
            if (!block.setAt(step.member, values, count, error))
                return false;
        }
        if (!block.complete()) {
            QStringList unfilled = block.unfilled();
            if (!prevNames.isEmpty())         // ABI 70: filled below, once every pass's values are packed
                unfilled.removeIf([](const QString &name) { return name.startsWith(QLatin1String("prev_")); });
            if (!unfilled.isEmpty()) {
                *error = QStringLiteral("unfilled: pass '%1' member(s) %2")
                             .arg(QString::fromLatin1(pass.name), unfilled.join(QStringLiteral(", ")));
                return false;
            }
        }
    }
    const bool jitters = extras && upscaleStep >= 0 && scaledCard && !passes.at(upscaleStep).upscaleJitter.isEmpty();
    if (prevNames.isEmpty() && !jitters)
        return true;
    // ABI 70: this frame's values of the names prev_ members follow (before the jitter), then the prev_ members (the
    // previous accepted frame's, else this frame's own: no motion) and the jitter.
    QHash<QByteArray, QByteArray> current;
    for (const FramePlan::Followed &from : plan.followed)
        current.insert(from.name, blocks.at(from.pass).memberBytesAt(from.member));
    for (int p = 0; p < passes.size(); ++p) {
        const ModePass &pass = passes.at(p);
        if (!pass.block.valid())
            continue;
        BlockValues &block = blocks[p];
        if (!prevNames.isEmpty()) {
            for (const FramePlan::PrevStep &step : plan.passes.at(p).prev) {
                const QByteArray bytes = extras && extras->previous && extras->previous->contains(step.followed)
                    ? extras->previous->value(step.followed) : current.value(step.followed);
                if (bytes.isEmpty() || !block.setMemberBytesAt(step.member, bytes)) {
                    *error = QStringLiteral("pass '%1': 'prev_%2' could not take '%2''s value")
                                 .arg(QString::fromLatin1(pass.name), QString::fromLatin1(step.followed));
                    return false;
                }
            }
            if (!block.complete()) {
                *error = QStringLiteral("unfilled: pass '%1' member(s) %2")
                             .arg(QString::fromLatin1(pass.name), block.unfilled().join(QStringLiteral(", ")));
                return false;
            }
        }
        if (jitters && drawsScaledScene(p)) {
            for (const FramePlan::JitterStep &step : plan.passes.at(p).jittered) {
                const UpscaleJitter &j = passes.at(upscaleStep).upscaleJitter.at(step.entry);
                if (!block.addToFloatAt(step.member, j.x, j.sign * extras->jitterNdc.x())
                    || !block.addToFloatAt(step.member, j.y, j.sign * extras->jitterNdc.y())) {
                    *error = QStringLiteral("pass '%1': the jitter's '%2' is not a float, vector or mat4 with floats "
                                            "%3 and %4").arg(QString::fromLatin1(pass.name),
                                                             QString::fromLatin1(j.member)).arg(j.x).arg(j.y);
                    return false;
                }
            }
        }
        // ABI 73: the frame's NDC jitter on every pass that declares it, scaled or not (a pass on the card after the
        // step reads the scaled scene's jittered textures at their unjittered places).
        const int jitter = plan.passes.at(p).jitter;
        if (jitters && jitter >= 0
            && (!block.addToFloatAt(jitter, 0, extras->jitterNdc.x())
                || !block.addToFloatAt(jitter, 1, extras->jitterNdc.y()))) {
            *error = QStringLiteral("pass '%1': u_upscale_jitter is not a vec2").arg(QString::fromLatin1(pass.name));
            return false;
        }
    }
    if (extras && extras->current)
        *extras->current = current;
    return true;
}

bool modeBlocks(const RuntimeSchema &schema, const ModeProgram &program, const QJsonObject &settings,
                const ModeCard &card, const QSize &target, const QByteArray &record, QList<QByteArray> *blocksOut,
                QJsonObject *facts, QString *reason, const float *clipCorrection)
{
    SettingValues values;
    bool ready = false;
    if (!SettingValues::fromJson(settings, &values, reason)
        || !program.check(&schema.schema(), &values, &ready, reason))
        return false;
    if (!ready) {
        *reason = QStringLiteral("not ready");
        return false;
    }
    if (program.needsCard() && !card.valid) {
        *reason = QStringLiteral("no card: a pass declares a core member the card fills");
        return false;
    }
    PackedSettings packed;
    QList<BlockValues> &blocks = packed.blocks;
    // ABI 28: the product's own geometry (sceneAnchor): a pass into a surface-sized scene target at the scene's card and
    // content.
    ModeCard sceneCard;
    QSize sceneSize;
    const bool anchored = sceneAnchor(program, card, target, &sceneCard, &sceneSize);
    ModeCard scaledCard;                      // ABI 69: the scaled scene's
    QSize scaledSize;
    const bool scaled = anchored && scaledSceneCard(program, sceneCard, sceneSize, &scaledCard, &scaledSize);
    QList<QSize> passTargets;
    if (anchored)
        program.passTargetSizes(target, nullptr, &passTargets, sceneSize, scaled ? scaledSize : QSize());
    FramePlan plan;
    if (!program.packSettings(values, &packed, reason) || !program.planFrame(schema.schema(), &plan, reason)
        || !program.packFrame(schema.schema(), plan, record, card, target, blocks, reason,
                              anchored ? &passTargets : nullptr, clipCorrection, anchored ? &sceneCard : nullptr,
                              scaled ? &scaledCard : nullptr))
        return false;
    blocksOut->clear();
    QJsonArray passes;
    for (int i = 0; i < program.passes.size(); ++i) {
        const ModePass &pass = program.passes.at(i);
        blocksOut->append(blocks.at(i).bytes());
        if (!facts)
            continue;
        QJsonObject p;
        p.insert(QStringLiteral("name"), QString::fromLatin1(pass.name));
        p.insert(QStringLiteral("bytes"), int(blocks.at(i).bytes().size()));
        QJsonObject sources;
        if (pass.block.valid()) {
            for (const BlockMember &member : pass.block.members()) {
                bool field = false;
                for (quint32 f = 0; f < schema.schema().fieldCount && !field; ++f)
                    field = member.name == schema.schema().fields[f].name;
                sources.insert(QString::fromLatin1(member.name),
                               isModeCoreMember(member.name) ? QStringLiteral("core")
                               : field                       ? QStringLiteral("record")
                                                             : QStringLiteral("settings"));
            }
        }
        p.insert(QStringLiteral("sources"), sources);
        passes.append(p);
    }
    if (facts)
        facts->insert(QStringLiteral("passes"), passes);
    reason->clear();
    return true;
}

} // namespace srpss_core
