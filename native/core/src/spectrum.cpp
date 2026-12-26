// The native Spectrum (N2.5): spectrum.h has the contract.
#include "spectrum.h"
#include "frame_work.h"
#include "gl_sampler_state.h"
#include "job_service.h" // jobClockNs

#include "conventions.h"
#include "rhi_owned.h"
#include "core_shader_files.h" // shaders/*, and the product's spectrum.frag, baked by qsb
#include "pipeline_door.h"

#include <rhi/qrhi.h>
#include <rhi/qshader.h>
#include <rhi/qshaderdescription.h>

#include <QtCore/QAtomicInteger>
#include <QtCore/QJsonArray>
#include <QtCore/QJsonDocument>
#include <QtCore/QJsonParseError>
#include <QtGui/QColor>

#include <cmath>
#include <cstring>

namespace srpss_core {

namespace fa = frame_abi;

namespace {

QAtomicInteger<int> g_liveSources { 0 };
QAtomicInteger<int> g_liveContentObjects { 0 };

constexpr int kMaxBars = 64;                 // spectrum.frag u_bars[64]; spectrum_frame_inputs.MAX_LEVELS
constexpr double kShaderInputScale = 0.55;   // spectrum_solid_hysteresis.SPECTRUM_SHADER_INPUT_SCALE
constexpr double kExpandedGain = 1.2;        // spectrum_display_bar_count.SPECTRUM_EXPANDED_HORIZONTAL_BAR_GAIN
constexpr double kMaxBarGap = 4.0;           // implementations/spectrum.py MAX_BAR_GAP
constexpr float kFullTriangle[6] = { -1.0f, -1.0f, 3.0f, -1.0f, -1.0f, 3.0f };

// ---- Python's arithmetic, exactly (CPython's float remainder) ------------------------------------------------------

double pyMod(double a, double b)
{
    double mod = std::fmod(a, b);
    if (mod != 0.0) {
        if ((b < 0.0) != (mod < 0.0))
            mod += b;
    } else {
        mod = std::copysign(0.0, b);
    }
    return mod;
}

// Python's min(a, b) and max(a, b): the first argument unless the second is strictly smaller (larger).
double pyMin(double a, double b) { return b < a ? b : a; }
double pyMax(double a, double b) { return b > a ? b : a; }
double unit(double x) { return pyMax(0.0, pyMin(1.0, x)); }

// implementation_values.safe_hue
double safeHue(double value)
{
    const double raw = pyMod(value, 1.0);
    return raw < 0.001 ? pyMod(raw + 0.002, 1.0) : raw;
}

// spectrum_display_bar_count.resolve_display_bar_count for Spectrum on the expanded card
int displayBarCount(int authoredBarCount, int quarters)
{
    const int authored = authoredBarCount > 1 ? authoredBarCount : 1;
    if (quarters % 2)
        return authored;
    const int gained = int(double(authored) * kExpandedGain + 0.5);
    const int capped = gained < kMaxBars ? gained : kMaxBars;
    return authored > capped ? authored : capped;
}

// spectrum_display_bar_count.resample_levels: `source` has `n` values; `count` out.
void resampleLevels(const double *source, int n, int count, double *out)
{
    if (count == n || n == 0) {
        for (int i = 0; i < count; ++i)
            out[i] = i < n ? source[i] : 0.0;
        return;
    }
    if (count == 1 || n == 1) {
        for (int i = 0; i < count; ++i)
            out[i] = source[0];
        return;
    }
    const double step = double(n - 1) / double(count - 1);
    for (int index = 0; index < count; ++index) {
        const double position = double(index) * step;
        int low = int(position);
        if (low > n - 2)
            low = n - 2;
        const double t = position - double(low);
        out[index] = source[low] + (source[low + 1] - source[low]) * t;
    }
}

// ---- the record (spectrum_native_schema version 1, through the generated table) ------------------------------------

const fa::Schema *spectrumSchema()
{
    for (const fa::Schema &schema : fa::kSchemas) {
        if (std::strcmp(schema.modeId, "spectrum") == 0 && schema.version == 1)
            return &schema;
    }
    return nullptr;
}

const fa::Field *recordField(const fa::Schema &schema, const char *name)
{
    for (quint32 i = 0; i < schema.fieldCount; ++i) {
        if (std::strcmp(schema.fields[i].name, name) == 0)
            return &schema.fields[i];
    }
    return nullptr;
}

class Record
{
public:
    Record(const fa::Schema &schema, const QByteArray &bytes) : m_schema(schema), m_data(bytes.constData()) {}

    bool has(const char *name) const { return recordField(m_schema, name) != nullptr; }
    double f64(const char *name, int index = 0) const
    {
        const fa::Field *field = recordField(m_schema, name);
        double value = 0.0;
        if (field)
            std::memcpy(&value, m_data + field->offset + quint32(index) * 8u, sizeof value);
        return value;
    }
    quint32 u32(const char *name) const
    {
        const fa::Field *field = recordField(m_schema, name);
        quint32 value = 0;
        if (field)
            std::memcpy(&value, m_data + field->offset, sizeof value);
        return value;
    }
    bool flag(const char *name) const { return u32(name) != 0; }
    // How many elements the field holds (0: no such field).
    int capacity(const char *name) const
    {
        const fa::Field *field = recordField(m_schema, name);
        return field ? int(field->count) : 0;
    }
    // implementation_values.rgba: each raw channel over 255, clamped to [0, 1] (alpha 255 stored when absent).
    void rgba(const char *name, double out[4]) const
    {
        for (int i = 0; i < 4; ++i)
            out[i] = pyMax(0.0, pyMin(1.0, f64(name, i) / 255.0));
    }

private:
    const fa::Schema &m_schema;
    const char *m_data;
};

// ---- the per-frame members, set by name on the program's block (program_blocks.h) ---------------------------------

bool setFrame(BlockValues &block, const char *name, const double *values, int count, QString *error)
{
    return block.set(QByteArray(name), values, count, error);
}

bool setFrame(BlockValues &block, const char *name, double value, QString *error)
{
    return block.set(QByteArray(name), &value, 1, error);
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

QJsonArray numbers(const double *values, int count)
{
    QJsonArray array;
    for (int i = 0; i < count; ++i)
        array.append(values[i]);
    return array;
}

} // namespace

// ------------------------------------------------------------------------------------------------- the presentation

bool SpectrumPresentation::fromJson(const QByteArray &json, SpectrumPresentation *out, QString *error)
{
    QJsonParseError parse;
    const QJsonDocument document = QJsonDocument::fromJson(json, &parse);
    if (parse.error != QJsonParseError::NoError || !document.isObject()) {
        *error = QStringLiteral("the Spectrum presentation is a JSON object");
        return false;
    }
    const QJsonObject o = document.object();
    SpectrumPresentation p;
    const QJsonValue quarters = o.value(QStringLiteral("quarters"));
    if (!quarters.isDouble() || quarters.toInt(-1) < 0 || quarters.toInt(-1) > 3) {
        *error = QStringLiteral("'quarters' is 0, 1, 2 or 3");
        return false;
    }
    p.quarters = quarters.toInt();
    double fade = 0.0;
    if (!readNumbers(o, "item_size", p.itemSize, 2, error) || !readNumbers(o, "oriented_size", p.orientedSize, 2, error)
        || !readNumbers(o, "content_rect", p.contentRect, 4, error)
        || !readNumbers(o, "viewport_extent", p.viewportExtent, 2, error)
        || !readNumbers(o, "visual_scale", &p.visualScale, 1, error) || !readNumbers(o, "dpr", &p.dpr, 1, error)
        || !readNumbers(o, "content_fade", &fade, 1, error)
        || !readNumbers(o, "window_from_target", p.windowFromTarget, 6, error)
        || !readNumbers(o, "item_from_window", p.itemFromWindow, 6, error)
        || !readNumbers(o, "target_size", p.targetSize, 2, error))
        return false;
    p.contentFade = fade;
    const QJsonValue expanded = o.value(QStringLiteral("expanded"));
    if (!expanded.isBool()) {
        *error = QStringLiteral("'expanded' is a boolean");
        return false;
    }
    p.expanded = expanded.toBool();
    p.valid = true;
    *out = p;
    return true;
}

QJsonObject SpectrumPresentation::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("valid"), valid);
    o.insert(QStringLiteral("quarters"), quarters);
    o.insert(QStringLiteral("item_size"), numbers(itemSize, 2));
    o.insert(QStringLiteral("oriented_size"), numbers(orientedSize, 2));
    o.insert(QStringLiteral("content_rect"), numbers(contentRect, 4));
    o.insert(QStringLiteral("viewport_extent"), numbers(viewportExtent, 2));
    o.insert(QStringLiteral("visual_scale"), visualScale);
    o.insert(QStringLiteral("dpr"), dpr);
    o.insert(QStringLiteral("content_fade"), contentFade);
    o.insert(QStringLiteral("expanded"), expanded);
    o.insert(QStringLiteral("window_from_target"), numbers(windowFromTarget, 6));
    o.insert(QStringLiteral("item_from_window"), numbers(itemFromWindow, 6));
    o.insert(QStringLiteral("target_size"), numbers(targetSize, 2));
    return o;
}

bool SpectrumPresentation::operator==(const SpectrumPresentation &o) const
{
    return valid == o.valid && quarters == o.quarters && expanded == o.expanded && visualScale == o.visualScale
        && dpr == o.dpr && contentFade == o.contentFade && std::memcmp(itemSize, o.itemSize, sizeof itemSize) == 0
        && std::memcmp(orientedSize, o.orientedSize, sizeof orientedSize) == 0
        && std::memcmp(contentRect, o.contentRect, sizeof contentRect) == 0
        && std::memcmp(viewportExtent, o.viewportExtent, sizeof viewportExtent) == 0
        && std::memcmp(windowFromTarget, o.windowFromTarget, sizeof windowFromTarget) == 0
        && std::memcmp(itemFromWindow, o.itemFromWindow, sizeof itemFromWindow) == 0
        && std::memcmp(targetSize, o.targetSize, sizeof targetSize) == 0;
}

// ------------------------------------------------------------------------------------------------- the block layout

const char *const kSpectrumFrameMembers[] = {
    "u_bars", "u_peaks", "u_bar_count", "u_bars_left", "u_bar_width_px", "u_bar_gap_px", "u_bar_span_px",
    "u_rainbow_hue_offset", "u_ghost_hue_offset", "u_time", "u_playing", nullptr };

bool SpectrumProgram::fromPack(const QByteArray &qsb, SpectrumProgram *out, QString *error)
{
    static QAtomicInteger<quint64> generations { 0 };
    SpectrumProgram program;
    program.compiledIn = qsb.isEmpty();
    program.fragment = program.compiledIn ? shaderFrom(spectrum_frag_qsb, spectrum_frag_qsb_size)
                                          : QShader::fromSerialized(qsb);
    if (!program.fragment.isValid()) {
        *error = QStringLiteral("the Spectrum fragment pack does not load (a .qsb from tools/regen_qrc.py --shaders)");
        return false;
    }
    program.layout = BlockLayout::reflect(program.fragment, QByteArrayLiteral("SpectrumDraw"));
    if (!program.layout.valid() || program.layout.binding() < 0) {
        *error = QStringLiteral("the Spectrum fragment pack holds no SpectrumDraw block");
        return false;
    }
    program.keepPacked(BlockValues(program.layout));
    program.shaderGeneration = generations.fetchAndAddRelaxed(1) + 1;
    *out = program;
    return true;
}

bool SpectrumProgram::setSettings(const QJsonObject &values, QString *error)
{
    if (!layout.valid()) {
        *error = QStringLiteral("the Spectrum settings come after its fragment pack");
        return false;
    }
    BlockValues check(layout);
    if (!check.setJson(values, error))
        return false;
    for (const char *const *name = kSpectrumFrameMembers; *name; ++name) {
        if (values.contains(QLatin1String(*name))) {
            *error = QStringLiteral("'%1' is computed per frame by the core, not a setting").arg(QLatin1String(*name));
            return false;
        }
    }
    settings = values;
    keepPacked(check); // packed here, on the GUI thread, once; each record copies it (L3)
    return true;
}

void SpectrumProgram::keepPacked(const BlockValues &values)
{
    packed = values;
    unfilled = values.unfilled();
    for (const char *const *name = kSpectrumFrameMembers; *name; ++name)
        unfilled.removeAll(QString::fromLatin1(*name));
}

// ------------------------------------------------------------------------------------------------- the block

QJsonObject SpectrumFacts::toJson() const
{
    QJsonObject o;
    if (!drawn)
        return o;
    o.insert(QStringLiteral("bar_count"), barCount);
    o.insert(QStringLiteral("bars_left"), barsLeft);
    o.insert(QStringLiteral("bar_width"), barWidth);
    o.insert(QStringLiteral("bar_gap"), barGap);
    o.insert(QStringLiteral("bar_span"), barSpan);
    o.insert(QStringLiteral("hue"), hue);
    o.insert(QStringLiteral("block_bytes"), blockBytes);
    o.insert(QStringLiteral("unfilled"), QJsonArray::fromStringList(unfilled));
    o.insert(QStringLiteral("compiled_in"), compiledIn);
    return o;
}

bool spectrumBlock(const QByteArray &bytes, const SpectrumPresentation &p, const SpectrumProgram &program,
                   QByteArray *block, SpectrumFacts *facts, QString *reason, bool *refusedFrame)
{
    *facts = SpectrumFacts();
    if (refusedFrame)
        *refusedFrame = false;
    const fa::Schema *schema = spectrumSchema();
    if (!program.layout.valid() || !schema) {
        *reason = QStringLiteral("no Spectrum program (its fragment pack) or no schema");
        return false;
    }
    if (!p.valid) {
        *reason = QStringLiteral("no presentation");
        return false;
    }
    if (quint32(bytes.size()) != schema->recordBytes) {
        *reason = QStringLiteral("a %1-byte record is not Spectrum's %2").arg(bytes.size()).arg(schema->recordBytes);
        return false;
    }
    const Record record(*schema, bytes);

    // QuickSpectrumRenderer.render, line for line.
    const quint32 storedCount = record.u32("bar_count");
    int count = storedCount < quint32(kMaxBars) ? int(storedCount) : kMaxBars;
    if (count <= 0) {
        *reason = QStringLiteral("no bars");
        return false;
    }
    double logicalBars[kMaxBars] = {};
    double logicalPeaks[kMaxBars] = {};
    // Kept lengths clamped to the stack arrays and the fields (audit 14 Nov, L1): the reader refuses a length over 64,
    // but spectrum_block takes any bytes and the skip_head_check control admits any record.
    const auto keptLength = [&record](const char *lengthName, const char *fieldName) {
        const quint32 stored = record.u32(lengthName);
        const quint32 limit = quint32(qMin(kMaxBars, record.capacity(fieldName)));
        return int(stored < limit ? stored : limit);
    };
    int barsLength = keptLength("bars_len", "bars");
    int peaksLength = keptLength("peaks_len", "peaks");
    for (int i = 0; i < barsLength; ++i)
        logicalBars[i] = record.f64("bars", i);
    for (int i = 0; i < peaksLength; ++i)
        logicalPeaks[i] = record.f64("peaks", i);
    if (p.expanded) {
        const int drawn = displayBarCount(count, p.quarters);
        if (drawn != count) {
            double levels[kMaxBars] = {};
            double peakLevels[kMaxBars] = {};
            for (int i = 0; i < count; ++i)
                levels[i] = i < barsLength ? logicalBars[i] : 0.0;
            const int keptPeaks = peaksLength < count ? peaksLength : count;
            for (int i = 0; i < count; ++i)
                peakLevels[i] = i < keptPeaks ? logicalPeaks[i] : levels[i];
            resampleLevels(levels, count, drawn, logicalBars);
            resampleLevels(peakLevels, count, drawn, logicalPeaks);
            barsLength = peaksLength = drawn;
            count = drawn;
        }
    }
    // prepare_spectrum_shader_levels
    struct { double bars[kMaxBars] = {}; double peaks[kMaxBars] = {}; } values;
    for (int i = 0; i < count; ++i) {
        const double bar = i < barsLength ? logicalBars[i] : 0.0;
        values.bars[i] = bar;
        values.peaks[i] = i < peaksLength ? logicalPeaks[i] : bar;
    }
    for (int i = 0; i < count; ++i) {
        values.bars[i] *= kShaderInputScale;
        values.peaks[i] *= kShaderInputScale;
    }

    // compute_quick_spectrum_layout
    const double contentX = p.contentRect[0];
    const double contentY = p.contentRect[1];
    const double contentWidth = p.contentRect[2];
    const double contentHeight = p.contentRect[3];
    const double extentHeight = p.viewportExtent[1];
    const double scale = p.visualScale;
    if (pyMin(pyMin(contentWidth, contentHeight), pyMin(extentHeight, scale)) <= 0.0) {
        *reason = QStringLiteral("Spectrum layout geometry must be positive");
        return false;
    }
    const double margin = 8.0 * scale;
    const double leftInset = 1.0 * scale;
    const double rightInset = 3.0 * scale;
    const double gap = pyMax(0.0, pyMin(kMaxBarGap, record.f64("bar_gap"))) * scale;
    const double barRegionWidth = contentWidth - (2.0 * margin) - leftInset - rightInset;
    const double totalGap = gap * double(count - 1 > 0 ? count - 1 : 0);
    const double usableWidth = barRegionWidth - totalGap;
    if (usableWidth <= 0.0) {
        *reason = QStringLiteral("Spectrum viewport is too narrow for its bars");
        return false;
    }
    const double barWidth = usableWidth / double(count);
    const double span = (barWidth * double(count)) + totalGap;
    const double barsLeft = contentX + margin + leftInset;

    const bool rainbowEnabled = record.flag("rainbow_enabled");
    const bool rainbowPerBar = record.flag("rainbow_per_bar");
    const double rainbowSpeed = pyMax(0.01, pyMin(5.0, record.f64("rainbow_speed")));
    const double animationTime = record.f64("animation_time");
    double hue = 0.0;
    if (rainbowEnabled)
        hue = safeHue(animationTime * rainbowSpeed * 0.1);
    else if (rainbowPerBar)
        hue = safeHue(animationTime * 0.05);

    // Every Settings- and card-derived member is the program's (resolved in Python, packed by name); the core fills
    // only what follows the frame.
    // Copied from the settings packed when they changed (audit 14 Nov, L3): no JSON is read per record.
    BlockValues packed = program.packed;
    QString refused;
    const double barCount = double(count);
    const double playing = record.flag("playing") ? 1.0 : 0.0;
    const double ghostHue = safeHue(animationTime * rainbowSpeed * 0.1);
    const double clock = pyMod(animationTime, 3600.0);
    if (!setFrame(packed, "u_bars", values.bars, count, &refused)
        || !setFrame(packed, "u_peaks", values.peaks, count, &refused)
        || !setFrame(packed, "u_bar_count", barCount, &refused)
        || !setFrame(packed, "u_bars_left", barsLeft, &refused)
        || !setFrame(packed, "u_bar_width_px", barWidth, &refused)
        || !setFrame(packed, "u_bar_gap_px", gap, &refused)
        || !setFrame(packed, "u_bar_span_px", span, &refused)
        || !setFrame(packed, "u_rainbow_hue_offset", hue, &refused)
        || !setFrame(packed, "u_ghost_hue_offset", ghostHue, &refused)
        || !setFrame(packed, "u_time", clock, &refused)
        || !setFrame(packed, "u_playing", playing, &refused)) {
        *reason = QStringLiteral("the pack's block refuses a frame member: %1").arg(refused);
        if (refusedFrame)
            *refusedFrame = true;              // a value with no defined conversion: the frame is refused (N29 M4)
        return false;
    }
    *block = packed.bytes();
    facts->drawn = true;
    facts->barCount = count;
    facts->barsLeft = barsLeft;
    facts->barWidth = barWidth;
    facts->barGap = gap;
    facts->barSpan = span;
    facts->hue = hue;
    facts->blockBytes = int(block->size());
    facts->unfilled = program.unfilled;
    facts->compiledIn = program.compiledIn;
    reason->clear();
    return true;
}

/// ------------------------------------------------------------------------------------------------- the source

SpectrumSource::SpectrumSource()
{
    g_liveSources.fetchAndAddRelaxed(1);
}

SpectrumSource::~SpectrumSource()
{
    // The last owner (the node on the render thread, the item when no node ever read, or a harness wait's holder):
    // the retire job first, then the base releases what is left.
    releaseRetired();
    g_liveSources.fetchAndAddRelaxed(-1);
}

int SpectrumSource::liveSources()
{
    return g_liveSources.loadRelaxed();
}

void SpectrumSource::setPresentation(const SpectrumPresentation &presentation)
{
    QMutexLocker lock(&m_mutex);
    m_presentation = presentation;
    ++m_presentationGeneration;
}

bool SpectrumSource::setProgram(const SpectrumProgram &program, QString *error)
{
    QMutexLocker lock(&m_mutex);
    SpectrumProgram taken = program;
    // The settings given before stay (audit 14 Nov, L4): packed against the new block, or the program is refused.
    if (!m_program.settings.isEmpty() && !taken.setSettings(m_program.settings, error)) {
        *error = QStringLiteral("the new program does not take the current settings: %1").arg(*error);
        return false;
    }
    m_program = taken;
    ++m_presentationGeneration;
    return true;
}

bool SpectrumSource::setSettings(const QJsonObject &settings, QString *error)
{
    QMutexLocker lock(&m_mutex);
    SpectrumProgram program = m_program;
    if (!program.setSettings(settings, error))
        return false;
    if (program.settings == m_program.settings)
        return true;                          // unchanged: nothing is recorded
    m_program = program;
    ++m_presentationGeneration;
    return true;
}

bool SpectrumSource::sync()
{
    bool presentationTaken = false;
    SpectrumPresentation presentation;
    SpectrumProgram program;
    {
        QMutexLocker lock(&m_mutex);
        if (m_presentationGeneration != m_takenGeneration) {
            m_takenGeneration = m_presentationGeneration;
            presentation = m_presentation;
            program = m_program;
            presentationTaken = true;
        }
    }
    bool changed = false;
    if (presentationTaken && presentation != m_drawn) {
        m_drawn = presentation;
        changed = true;
    }
    if (presentationTaken && (program.shaderGeneration != m_drawnProgram.shaderGeneration
                              || program.settings != m_drawnProgram.settings)) {
        if (program.settings != m_drawnProgram.settings)
            ++m_drawnSettingsGeneration;
        m_drawnProgram = program; // a new pack or new settings: recorded once, nothing per frame at rest
        changed = true;
    }
    // The stream: the retire job, the read at its accept edge, the admission (StreamSource).
    if (syncStream())
        changed = true;
    return changed;
}

void SpectrumSource::noteRecorded(bool drawn, const QString &reason, const SpectrumFacts &facts)
{
    QMutexLocker lock(&m_reportMutex);
    StreamSource::noteRecorded(drawn, reason);
    m_recordedFacts = facts;
}

void SpectrumSource::stateInto(QJsonObject &o) const
{
    o.insert(QStringLiteral("presentation"), m_presentation.toJson());
    QJsonObject program;
    program.insert(QStringLiteral("loaded"), m_program.layout.valid());
    program.insert(QStringLiteral("compiled_in"), m_program.compiledIn);
    program.insert(QStringLiteral("shader_generation"), double(m_program.shaderGeneration));
    program.insert(QStringLiteral("settings"), m_program.settings);
    program.insert(QStringLiteral("block"), m_program.layout.toJson());
    o.insert(QStringLiteral("program"), program);
}

// ------------------------------------------------------------------------------------------------- the content

struct SpectrumContent::Resources
{
    QRhi *rhi = nullptr;
    QRhiRenderPassDescriptor *pass = nullptr; // the surface target's (not owned)
    RhiOwned<QRhiBuffer> vertices;
    RhiOwned<QRhiBuffer> uniforms;
    RhiOwned<QRhiBuffer> conventions;
    RhiOwned<QRhiShaderResourceBindings> clearBindings;
    RhiOwned<QRhiShaderResourceBindings> bindings;
    RhiOwned<QRhiGraphicsPipeline> clearPipeline;
    RhiOwned<QRhiGraphicsPipeline> pipeline;
    bool staticUploaded = false;
    int objects = 0;
    quint64 shaderGeneration = 0; // the program pack the pipeline was built from
};

SpectrumContent::SpectrumContent(std::shared_ptr<SpectrumSource> source) : m_source(std::move(source)) {}

SpectrumContent::~SpectrumContent()
{
    release();
}

int SpectrumContent::liveResources() const
{
    return m_res ? m_res->objects : 0;
}

void SpectrumContent::release()
{
    m_drawnTexture = nullptr; // the target goes (or the content is replaced): nothing of ours is held any more
    releaseObjects();
}

bool SpectrumContent::holdsFrame(const ColorTarget &target) const
{
    return target.texture && m_drawnTexture == target.texture.get() && m_drawnSize == target.texture->pixelSize();
}

LatchKey SpectrumContent::latchKey(QRhi *rhi, const ColorTarget &target) const
{
    LatchKey key;
    key.rhi = rhi;
    key.target = target.generation;
    key.program = m_source->drawnProgram().shaderGeneration;
    key.settings = m_source->drawnSettingsGeneration();
    return key;
}

void SpectrumContent::releaseObjects()
{
    if (!m_res)
        return;
    g_liveContentObjects.fetchAndAddRelaxed(-m_res->objects);
    m_res->pipeline.reset();
    m_res->clearPipeline.reset();
    m_res->bindings.reset();
    m_res->clearBindings.reset();
    m_res->conventions.reset();
    m_res->uniforms.reset();
    m_res->vertices.reset();
    m_res.reset();
}

void SpectrumContent::pack()
{
    const SpectrumSource &source = *m_source;
    m_block.clear();
    m_facts = SpectrumFacts();
    m_reason = QStringLiteral("no frame");
    m_refused = false;
    m_draw = source.hasFrame()
        && spectrumBlock(source.frameRecord(), source.drawnPresentation(), source.drawnProgram(), &m_block, &m_facts,
                         &m_reason, &m_refused);
}

bool SpectrumContent::keepsTarget(QRhi *rhi, ColorTarget &target)
{
    // A latched failure (audit 14 Nov M2, N29 L10): nothing is built or recorded again for the same inputs, and no
    // error is raised per frame; the state says why (a held record may be the latch's own retry: round 2, L4).
    if (!m_res && !m_latch.admit(latchKey(rhi, target), jobClockNs()))
        return true;
    // No stream (an unbind): the frame in the target stays for the card's fade-out (round 2, L3).
    if (!m_source->streamBound() && holdsFrame(target))
        return true;
    pack();
    // A refused frame keeps the last frame drawn into this target (audit N29 M4): never a cleared card.
    if (m_refused && holdsFrame(target)) {
        m_source->noteRefused(m_reason);
        return true;
    }
    return false;
}

bool SpectrumContent::ensure(QRhi *rhi, ColorTarget &target, QString *error)
{
    const SpectrumProgram &program = m_source->drawnProgram();
    if (m_res && (m_res->rhi != rhi || m_res->pass != target.renderPass.get()
                  || m_res->shaderGeneration != program.shaderGeneration))
        releaseObjects();                     // a new pack: its pipeline and block buffer are rebuilt
    if (m_res)
        return true;
    const LatchKey key = latchKey(rhi, target);
    if (!m_latch.mayBuild(key)) {
        *error = m_latch.error();             // failed closed: nothing is created again for the same inputs (M2)
        return false;
    }
    if (build(rhi, target, error)) {
        m_latch.succeeded();
        return true;
    }
    releaseObjects();                         // the frame in the target stays (M4): the route fades the card over it
    // The failure edge: recorded once, reported through the source's state and status; re-armed by a changed input
    // (L10) or the latch's own retry (round 2, L4).
    const qint64 failures = m_latch.failed(key, *error);
    m_source->noteFailure(*error, failures);
    return false;
}

bool SpectrumContent::build(QRhi *rhi, ColorTarget &target, QString *error)
{
    const SpectrumProgram &program = m_source->drawnProgram();
    const BlockLayout &layout = program.layout;
    const QShader vs = shaderFrom(spectrum_vert_qsb, spectrum_vert_qsb_size);
    const QShader &fs = program.fragment;
    const QShader clear = shaderFrom(clear_frag_qsb, clear_frag_qsb_size);
    if (!vs.isValid() || !fs.isValid() || !clear.isValid() || !layout.valid()) {
        *error = QStringLiteral("Spectrum has no program (its fragment pack) or its block is not valid");
        return false;
    }
    auto res = std::make_unique<Resources>();
    res->rhi = rhi;
    res->pass = target.renderPass.get();
    res->shaderGeneration = program.shaderGeneration;
    res->vertices.reset(rhi->newBuffer(QRhiBuffer::Immutable, QRhiBuffer::VertexBuffer, sizeof(kFullTriangle)));
    res->uniforms.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, quint32(layout.size())));
    res->conventions.reset(rhi->newBuffer(QRhiBuffer::Dynamic, QRhiBuffer::UniformBuffer, sizeof(ConventionsBlock)));
    res->vertices->setName(QByteArrayLiteral("srpss core spectrum vertices"));
    res->uniforms->setName(QByteArrayLiteral("srpss core spectrum block"));
    res->conventions->setName(QByteArrayLiteral("srpss core spectrum conventions block"));
    if (!res->vertices->create() || !res->uniforms->create() || !res->conventions->create()) {
        *error = QStringLiteral("Spectrum's buffers could not be created");
        return false;
    }
    res->clearBindings.reset(rhi->newShaderResourceBindings());
    res->clearBindings->setName(QByteArrayLiteral("srpss core spectrum clear bindings"));
    res->bindings.reset(rhi->newShaderResourceBindings());
    res->bindings->setName(QByteArrayLiteral("srpss core spectrum bindings"));
    res->bindings->setBindings({
        QRhiShaderResourceBinding::uniformBuffer(layout.binding(), QRhiShaderResourceBinding::FragmentStage,
                                                 res->uniforms.get()),
        QRhiShaderResourceBinding::uniformBuffer(kConventionsBinding, QRhiShaderResourceBinding::FragmentStage,
                                                 res->conventions.get()) });
    if (!res->clearBindings->create() || !res->bindings->create()) {
        *error = QStringLiteral("Spectrum's bindings could not be created");
        return false;
    }
    QRhiVertexInputLayout input;
    input.setBindings({ { quint32(2 * sizeof(float)) } });
    input.setAttributes({ { 0, 0, QRhiVertexInputAttribute::Float2, 0 } });

    // The clear: every texel transparent, blending off (targets.h rule B: cleared by a draw).
    res->clearPipeline.reset(doorGraphicsPipeline(rhi));
    res->clearPipeline->setName(QByteArrayLiteral("srpss core spectrum clear"));
    res->clearPipeline->setTargetBlends({ QRhiGraphicsPipeline::TargetBlend() });
    res->clearPipeline->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, clear } });
    res->clearPipeline->setVertexInputLayout(input);
    res->clearPipeline->setCullMode(QRhiGraphicsPipeline::None);
    res->clearPipeline->setShaderResourceBindings(res->clearBindings.get());
    res->clearPipeline->setRenderPassDescriptor(res->pass);
    // The bars: the Python render host's blending (straight alpha over the transparent target, so the target holds
    // premultiplied colour, which the composite draws).
    QRhiGraphicsPipeline::TargetBlend blend;
    blend.enable = true;
    blend.srcColor = QRhiGraphicsPipeline::SrcAlpha;
    blend.dstColor = QRhiGraphicsPipeline::OneMinusSrcAlpha;
    blend.opColor = QRhiGraphicsPipeline::Add;
    blend.srcAlpha = QRhiGraphicsPipeline::One;
    blend.dstAlpha = QRhiGraphicsPipeline::OneMinusSrcAlpha;
    blend.opAlpha = QRhiGraphicsPipeline::Add;
    res->pipeline.reset(doorGraphicsPipeline(rhi));
    res->pipeline->setName(QByteArrayLiteral("srpss core spectrum"));
    res->pipeline->setTargetBlends({ blend });
    res->pipeline->setShaderStages({ { QRhiShaderStage::Vertex, vs }, { QRhiShaderStage::Fragment, fs } });
    res->pipeline->setVertexInputLayout(input);
    res->pipeline->setCullMode(QRhiGraphicsPipeline::None);
    res->pipeline->setShaderResourceBindings(res->bindings.get());
    res->pipeline->setRenderPassDescriptor(res->pass);
    if (!createPipeline(res->clearPipeline.get()) || !createPipeline(res->pipeline.get())) {
        *error = QStringLiteral("Spectrum's pipelines could not be created");
        return false;
    }
    res->objects = 7; // three buffers, two bindings, two pipelines
    g_liveContentObjects.fetchAndAddRelaxed(res->objects);
    m_res = std::move(res);
    return true;
}

bool SpectrumContent::record(QRhi *rhi, QRhiCommandBuffer *cb, ColorTarget &target, QString *error)
{
    if (!target.isValid()) {
        *error = QStringLiteral("Spectrum's surface has no target");
        return false;
    }
    const PipelineScope asked(PipelineAsker::Window, m_source->label(), this);
    if (!ensure(rhi, target, error))
        return false;
    if (m_toldLabel != m_source->label()) {
        m_toldLabel = m_source->label();
        pipelinesUsedBy(this, m_toldLabel);
    }
    const bool draw = m_draw; // packed by keepsTarget for this record
    Resources &r = *m_res;
    QRhiResourceUpdateBatch *updates = rhi->nextResourceUpdateBatch();
    if (!r.staticUploaded) {
        uploadStaticBufferCounted(updates, r.vertices.get(), kFullTriangle);
        const ConventionsBlock conventions = targetConventions(rhi); // F1, F2: a target the core owns
        updateDynamicBufferCounted(updates, r.conventions.get(), 0, sizeof(ConventionsBlock), &conventions);
        r.staticUploaded = true;
    }
    if (draw)
        updateDynamicBufferCounted(updates, r.uniforms.get(), 0, quint32(m_block.size()), m_block.constData());
    const QSize size = target.texture->pixelSize();
    const QRhiViewport viewport(0, 0, float(size.width()), float(size.height()));
    const QRhiCommandBuffer::VertexInput input(r.vertices.get(), 0);
    beginPassCounted(cb, target.renderTarget.get(), QColor(0, 0, 0, 0), { 1.0f, 0 }, updates);
    setGraphicsPipelineAdopting(cb, r.clearPipeline.get());
    cb->setViewport(viewport);
    cb->setShaderResources();
    cb->setVertexInput(0, 1, &input);
    drawCounted(cb, 3);
    if (draw) {
        setGraphicsPipelineAdopting(cb, r.pipeline.get());
        cb->setViewport(viewport);
        cb->setShaderResources();
        cb->setVertexInput(0, 1, &input);
        drawCounted(cb, 3);
    }
    endPassCounted(cb);
    if (draw) {
        m_drawnTexture = target.texture.get();
        m_drawnSize = size;
    } else {
        m_drawnTexture = nullptr;             // cleared: a refused frame now has nothing of ours to keep
    }
    if (m_refused)
        m_source->noteRefused(m_reason);
    m_source->noteRecorded(draw, m_reason, m_facts);
    return true;
}

int spectrumContentObjects()
{
    return g_liveContentObjects.loadRelaxed();
}

} // namespace srpss_core
