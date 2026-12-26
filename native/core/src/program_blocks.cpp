#include "program_blocks.h"

#include <QtCore/QJsonArray>
#include <QtCore/QVarLengthArray>
#include <rhi/qshaderdescription.h>

#include <cfloat>
#include <cmath>
#include <cstring>

namespace srpss_core {

namespace {

bool integerType(int type)
{
    const auto t = QShaderDescription::VariableType(type);
    return t == QShaderDescription::Int || t == QShaderDescription::Int2 || t == QShaderDescription::Int3
        || t == QShaderDescription::Int4 || t == QShaderDescription::Uint || t == QShaderDescription::Uint2
        || t == QShaderDescription::Uint3 || t == QShaderDescription::Uint4 || t == QShaderDescription::Bool
        || t == QShaderDescription::Bool2 || t == QShaderDescription::Bool3 || t == QShaderDescription::Bool4;
}

bool unsignedType(int type)
{
    const auto t = QShaderDescription::VariableType(type);
    return t == QShaderDescription::Uint || t == QShaderDescription::Uint2 || t == QShaderDescription::Uint3
        || t == QShaderDescription::Uint4 || t == QShaderDescription::Bool || t == QShaderDescription::Bool2
        || t == QShaderDescription::Bool3 || t == QShaderDescription::Bool4;
}

// Whether `value` converts to the member's 4-byte component with defined behaviour (audit 14 Nov, L2): finite; for an
// int its truncation within int32, for a uint or bool within uint32; for a float within float's range.
bool scalarFits(int type, double value)
{
    if (!std::isfinite(value))
        return false;
    if (integerType(type)) {
        const double whole = std::trunc(value);
        return unsignedType(type) ? (whole >= 0.0 && whole <= 4294967295.0)
                                  : (whole >= -2147483648.0 && whole <= 2147483647.0);
    }
    return std::fabs(value) <= double(FLT_MAX);
}

// `value` already passed scalarFits: ints truncate toward zero (as before for every in-range value), floats round to
// nearest, as Python's struct.pack('<f') does.
void writeScalar(char *at, int type, double value)
{
    if (integerType(type)) {
        if (unsignedType(type)) {
            const quint32 v = quint32(std::trunc(value));
            std::memcpy(at, &v, 4);
        } else {
            const qint32 v = qint32(std::trunc(value));
            std::memcpy(at, &v, 4);
        }
    } else {
        const float v = float(value);
        std::memcpy(at, &v, 4);
    }
}

QString mat3LayoutError(const BlockMember &member)
{
    if (member.matrixIsRowMajor)
        return QStringLiteral("'%1' requires a column-major mat3").arg(QString::fromLatin1(member.name));
    if (member.matrixStride < 16 || member.matrixStride % 16 != 0)
        return QStringLiteral("'%1' has an invalid std140 matrix stride").arg(QString::fromLatin1(member.name));
    return QString();
}

// How a member's numbers lie in the block: its elements (an array's), each of columns (a mat3's three) of rows.
struct MemberShape
{
    explicit MemberShape(const BlockMember &member)
        : elementStride(member.count > 1 ? member.stride : 0),
          columns(member.type == QShaderDescription::Mat3 ? 3 : 1),
          rows(columns == 3 ? 3 : member.components()),
          columnStride(columns == 3 ? member.matrixStride : 0)
    {
    }

    const int elementStride;
    const int columns;
    const int rows;
    const int columnStride;
};

} // namespace

int BlockMember::components() const
{
    if (dimensions > 1)
        return 0; // a multi-dimensional array is not packed (audit 14 Nov, L2): refused by set(), listed by unfilled()
    switch (QShaderDescription::VariableType(type)) {
    case QShaderDescription::Float:
    case QShaderDescription::Int:
    case QShaderDescription::Uint:
    case QShaderDescription::Bool:
        return 1;
    case QShaderDescription::Vec2:
    case QShaderDescription::Int2:
    case QShaderDescription::Uint2:
    case QShaderDescription::Bool2:
        return 2;
    case QShaderDescription::Vec3:
    case QShaderDescription::Int3:
    case QShaderDescription::Uint3:
    case QShaderDescription::Bool3:
        return 3;
    case QShaderDescription::Vec4:
    case QShaderDescription::Int4:
    case QShaderDescription::Uint4:
    case QShaderDescription::Bool4:
        return 4;
    case QShaderDescription::Mat3:
        return 9;
    case QShaderDescription::Mat4:
        return 16;
    default:
        return 0;
    }
}

BlockLayout BlockLayout::reflect(const QShader &shader, const QByteArray &blockName)
{
    BlockLayout layout;
    if (!shader.isValid())
        return layout;
    for (const QShaderDescription::UniformBlock &block : shader.description().uniformBlocks()) {
        if (block.blockName != blockName)
            continue;
        layout.m_valid = true;
        layout.m_name = block.blockName;
        layout.m_size = block.size;
        layout.m_binding = block.binding;
        for (const QShaderDescription::BlockVariable &variable : block.members) {
            BlockMember member;
            member.name = variable.name;
            member.type = int(variable.type);
            member.offset = variable.offset;
            member.size = variable.size;
            member.count = variable.arrayDims.isEmpty() ? 1 : variable.arrayDims.first();
            member.dimensions = variable.arrayDims.isEmpty() ? 0 : int(variable.arrayDims.size());
            member.stride = variable.arrayStride;
            member.matrixStride = variable.matrixStride;
            member.matrixIsRowMajor = variable.matrixIsRowMajor;
            if (member.count > 1 && member.stride <= 0) {
                if (variable.type == QShaderDescription::Mat3) {
                    // qsb can omit arrayStride even when it reports the full array size and matrix stride.
                    if (member.size > 0 && member.size % member.count == 0)
                        member.stride = member.size / member.count;
                } else {
                    // N2.5 build round 1: std140 rounds a scalar or vector array element up to a vec4.
                    const int bytes = 4 * qMax(1, member.components());
                    member.stride = ((bytes + 15) / 16) * 16;
                }
                member.strideInferred = member.stride > 0;
            }
            if (!layout.m_index.contains(member.name))
                layout.m_index.insert(member.name, int(layout.m_members.size()));
            layout.m_members.append(member);
        }
        break;
    }
    return layout;
}

const BlockMember *BlockLayout::member(const QByteArray &name) const
{
    const int index = memberIndex(name);
    return index >= 0 ? &m_members.at(index) : nullptr;
}

QJsonObject BlockLayout::toJson() const
{
    QJsonObject o;
    o.insert(QStringLiteral("name"), QString::fromLatin1(m_name));
    o.insert(QStringLiteral("size"), m_size);
    o.insert(QStringLiteral("binding"), m_binding);
    QJsonArray members;
    for (const BlockMember &member : m_members) {
        members.append(QJsonArray { QString::fromLatin1(member.name), member.type, member.offset, member.count,
                                    member.stride, member.strideInferred });
    }
    o.insert(QStringLiteral("members"), members);
    return o;
}

BlockValues::BlockValues(const BlockLayout &layout)
    : m_layout(layout), m_filled(layout.members().size(), false)
{
    m_bytes.fill('\0', layout.size());
}

bool BlockValues::set(const QByteArray &name, const double *values, int count, QString *error)
{
    const int index = m_layout.memberIndex(name);
    if (index >= 0)
        return setAt(index, values, count, error);
    *error = QStringLiteral("'%1' is not a member of %2 (an unknown name is refused)")
                 .arg(QString::fromLatin1(name), QString::fromLatin1(m_layout.name()));
    return false;
}

bool BlockValues::takesAt(int index, const double *values, int count, QString *error) const
{
    const QList<BlockMember> &members = m_layout.members();
    if (index < 0 || index >= members.size()) {
        *error = QStringLiteral("%1 has no member %2").arg(QString::fromLatin1(m_layout.name())).arg(index);
        return false;
    }
    const BlockMember &member = members.at(index);
    const QByteArray &name = member.name;
    const int components = member.components();
    if (components == 0) {
        *error = QStringLiteral("'%1' is not a packable member of %2")
                     .arg(QString::fromLatin1(name), QString::fromLatin1(m_layout.name()));
        return false;
    }
    const qint64 whole = qint64(components) * member.count;
    const bool array = member.count > 1;
    if (count <= 0 || count > whole || (!array && count != whole) || count % components != 0) {
        *error = QStringLiteral("'%1' takes %2 number(s), not %3")
                     .arg(QString::fromLatin1(name)).arg(whole).arg(count);
        return false;
    }
    const bool mat3 = member.type == QShaderDescription::Mat3;
    if (mat3) {
        const QString invalid = mat3LayoutError(member);
        if (!invalid.isEmpty()) {
            *error = invalid;
            return false;
        }
    }
    for (int i = 0; i < count; ++i) {
        if (!scalarFits(member.type, values[i])) {
            *error = QStringLiteral("'%1' element %2 (%3) does not fit the member's type")
                         .arg(QString::fromLatin1(name)).arg(i).arg(values[i]);
            return false;
        }
    }
    const MemberShape shape(member);
    const qint64 elementBytes = qint64(shape.columns - 1) * shape.columnStride + 4 * shape.rows;
    const qint64 span = qint64(count / components - 1) * shape.elementStride + elementBytes;
    if (member.offset < 0 || (array && shape.elementStride < elementBytes)
        || (mat3 && (span > member.size || shape.elementStride % 16 != 0))
        || qint64(member.offset) + span > qint64(m_bytes.size())) {
        *error = QStringLiteral("'%1' does not fit the %2-byte block at its reflected offset and stride")
                     .arg(QString::fromLatin1(name)).arg(m_bytes.size());
        return false;
    }
    return true;
}

bool BlockValues::setAt(int index, const double *values, int count, QString *error)
{
    // Everything checked before any byte is written (audit 14 Nov, L2): a value without a defined conversion, or a write
    // past the block, refuses the whole call and fills nothing.
    if (!takesAt(index, values, count, error))
        return false;
    const BlockMember &member = m_layout.members().at(index);
    const MemberShape shape(member);
    const int elements = count / member.components();
    char *data = m_bytes.data() + member.offset;
    for (int element = 0; element < elements; ++element) {
        for (int column = 0; column < shape.columns; ++column) {
            char *start = data + qint64(element) * shape.elementStride + qint64(column) * shape.columnStride;
            for (int row = 0; row < shape.rows; ++row)
                writeScalar(start + row * 4, member.type, *values++);
        }
    }
    m_filled[index] = true;
    return true;
}

bool settingNumber(const QJsonValue &value, double *out)
{
    if (value.isDouble()) {
        *out = value.toDouble();
        return true;
    }
    if (value.isBool()) {
        *out = value.toBool() ? 1.0 : 0.0;
        return true;
    }
    if (value.isString() && value.toString() == QLatin1String("-0")) {
        *out = -0.0;
        return true;
    }
    return false;
}

bool BlockValues::setJson(const QJsonObject &values, QString *error)
{
    BlockValues staged = *this;
    for (auto it = values.begin(); it != values.end(); ++it) {
        QList<double> numbers;
        double number = 0.0;
        if (settingNumber(it.value(), &number)) {
            numbers.append(number);
        } else if (it.value().isArray()) {
            for (const QJsonValue &item : it.value().toArray()) {
                // A boolean inside a list is 0 or 1, as a boolean scalar is (audit 14 Nov, L2).
                if (!settingNumber(item, &number)) {
                    *error = QStringLiteral("'%1' holds a value that is not a number").arg(it.key());
                    return false;
                }
                numbers.append(number);
            }
        } else {
            *error = QStringLiteral("'%1' is not a number or a list of numbers").arg(it.key());
            return false;
        }
        if (!staged.set(it.key().toLatin1(), numbers.constData(), int(numbers.size()), error))
            return false;
    }
    *this = staged;
    return true;
}

QByteArray BlockValues::memberBytes(const QByteArray &name) const
{
    return memberBytesAt(m_layout.memberIndex(name));
}

QByteArray BlockValues::memberBytesAt(int index) const
{
    if (index < 0 || index >= m_layout.members().size())
        return QByteArray();
    const BlockMember &member = m_layout.members().at(index);
    if (member.offset < 0 || member.size <= 0 || qint64(member.offset) + member.size > qint64(m_bytes.size()))
        return QByteArray();
    return m_bytes.mid(member.offset, member.size);
}

bool BlockValues::setMemberBytesAt(int index, const QByteArray &bytes)
{
    if (index < 0 || index >= m_layout.members().size())
        return false;
    const BlockMember &member = m_layout.members().at(index);
    if (member.offset < 0 || bytes.size() != member.size || qint64(member.offset) + member.size > qint64(m_bytes.size()))
        return false;
    std::memcpy(m_bytes.data() + member.offset, bytes.constData(), size_t(bytes.size()));
    m_filled[index] = true;
    return true;
}

bool BlockValues::addToFloatAt(int index, int component, double delta)
{
    if (index < 0 || index >= m_filled.size() || !m_filled[index])
        return false;
    const BlockMember &member = m_layout.members().at(index);
    int floats = 0;
    switch (member.type) {
    case QShaderDescription::Float: floats = 1; break;
    case QShaderDescription::Vec2: floats = 2; break;
    case QShaderDescription::Vec3: floats = 3; break;
    case QShaderDescription::Vec4: floats = 4; break;
    case QShaderDescription::Mat4: floats = member.matrixIsRowMajor ? 0 : 16; break;
    default: break;
    }
    if (member.count != 1 || component < 0 || component >= floats
        || qint64(member.offset) + 4 * (component + 1) > qint64(m_bytes.size()))
        return false;
    float value = 0.0f;
    char *at = m_bytes.data() + member.offset + 4 * component;
    std::memcpy(&value, at, 4);
    value = float(double(value) + delta);
    std::memcpy(at, &value, 4);
    return true;
}

QStringList BlockValues::unfilled() const
{
    QStringList names;
    const QList<BlockMember> &members = m_layout.members();
    for (int index = 0; index < members.size(); ++index) {
        if (!m_filled[index]) // an unpackable member is always unfilled (audit 14 Nov, L2)
            names.append(QString::fromLatin1(members.at(index).name));
    }
    return names;
}

QStringList BlockValues::filled() const
{
    QStringList names;
    const QList<BlockMember> &members = m_layout.members();
    for (int index = 0; index < members.size(); ++index) {
        if (m_filled[index])
            names.append(QString::fromLatin1(members.at(index).name));
    }
    return names;
}

// ------------------------------------------------------------------------------- N2.9: the frame block by name

namespace {

const char *fieldKindName(frame_abi::FieldKind kind)
{
    switch (kind) {
    case frame_abi::FieldKind::U32: return "u32";
    case frame_abi::FieldKind::F64: return "f64";
    case frame_abi::FieldKind::F64x4: return "f64x4";
    case frame_abi::FieldKind::F32: return "f32";
    }
    return "?";
}

} // namespace

QString recordFieldFits(const BlockMember &member, const frame_abi::Field &field)
{
    const auto type = QShaderDescription::VariableType(member.type);
    // A wire sequence of u32s can also fill one unsigned vector, without changing the record's schema or
    // float32 loss (the packer's double intermediate is exact). Multi-element arrays of vectors and
    // multi-dimensional members are different shapes; an array of one vector has the same component count.
    const bool unsignedVector = field.kind == frame_abi::FieldKind::U32
        && (type == QShaderDescription::Uint2 || type == QShaderDescription::Uint3 || type == QShaderDescription::Uint4);
    if (unsignedVector) {
        if (member.count == 1 && member.components() > 0 && field.count == quint32(member.components()))
            return QString();
        return QStringLiteral("'%1': the record's %2 u32 element(s) do not fill one unsigned vector of %3 components")
            .arg(QString::fromLatin1(member.name)).arg(field.count).arg(member.components());
    }
    // ABI 40 (N5.4): a u32 sequence fills one signed vector under the int range rule below (Waveform's draw ranges).
    const bool signedVector = field.kind == frame_abi::FieldKind::U32
        && (type == QShaderDescription::Int2 || type == QShaderDescription::Int3 || type == QShaderDescription::Int4);
    if (signedVector) {
        if (member.count != 1 || field.count != quint32(member.components())) {
            return QStringLiteral("'%1': the record's %2 u32 element(s) do not fill one signed vector of %3 components")
                .arg(QString::fromLatin1(member.name)).arg(field.count).arg(member.components());
        }
        const bool ruled = field.check == frame_abi::FieldCheck::Boolean
            || (field.check == frame_abi::FieldCheck::AtMost && field.limit <= 2147483647u);
        if (!ruled) {
            return QStringLiteral("'%1': a u32 fills an int vector only under a range rule at most 2147483647 (at_most "
                                  "or boolean)").arg(QString::fromLatin1(member.name));
        }
        return QString();
    }
    bool typeFits = false;
    switch (field.kind) {
    case frame_abi::FieldKind::U32:
        typeFits = type == QShaderDescription::Int || type == QShaderDescription::Uint
            || type == QShaderDescription::Bool || type == QShaderDescription::Float;
        break;
    case frame_abi::FieldKind::F64:
        // ABI 40 (N5.4): an f64 sequence fills any float member, its numbers the member's components times its
        // elements in order (a matrix's columns first): cameras (mat4 and, from ABI 45, mat3), eyes and axes (vec3)
        // and spans (vec2) are per-frame record values. Before ABI 40 an f64 filled a float alone.
        typeFits = type == QShaderDescription::Float || type == QShaderDescription::Vec2
            || type == QShaderDescription::Vec3 || type == QShaderDescription::Vec4
            || type == QShaderDescription::Mat3 || type == QShaderDescription::Mat4;
        if (typeFits) {
            if (type == QShaderDescription::Mat3) {
                const QString invalid = mat3LayoutError(member);
                if (!invalid.isEmpty())
                    return invalid;
            }
            const qint64 numbers = qint64(qMax(0, member.count)) * member.components();
            if (numbers > 0 && field.count == numbers)
                return QString();
            return QStringLiteral("'%1': the record holds %2 f64 number(s), the block's member takes %3")
                .arg(QString::fromLatin1(member.name)).arg(field.count).arg(numbers);
        }
        break;
    case frame_abi::FieldKind::F64x4:
        typeFits = type == QShaderDescription::Vec4;
        break;
    case frame_abi::FieldKind::F32:
        // D15 point 4: an f32 field is a stream's bytes and fills a stream, never a block member.
        return QStringLiteral("'%1': the record's f32 field is a stream's (D15): it fills no block member")
            .arg(QString::fromLatin1(member.name));
    }
    const QString name = QString::fromLatin1(member.name);
    if (!typeFits) {
        return QStringLiteral("'%1': the record's %2 does not fill the block's member of type %3")
            .arg(name, QLatin1String(fieldKindName(field.kind))).arg(member.type);
    }
    if (quint32(member.count) != field.count) {
        return QStringLiteral("'%1': the record holds %2 element(s), the block's member %3").arg(name)
            .arg(field.count).arg(member.count);
    }
    // Nothing truncated (audit N29 L7): a u32 fills an int only under a range rule within int32, and a float only under
    // one within float's exact integers (2^24); a uint or a bool takes any u32. Checked at bind, never per frame.
    if (field.kind == frame_abi::FieldKind::U32 && (type == QShaderDescription::Int || type == QShaderDescription::Float)) {
        const quint32 bound = type == QShaderDescription::Int ? 2147483647u : 16777216u;
        // (An enum admits its outside value 0xFFFFFFFF, so it never qualifies.)
        const bool ruled = field.check == frame_abi::FieldCheck::Boolean
            || (field.check == frame_abi::FieldCheck::AtMost && field.limit <= bound);
        if (!ruled) {
            return QStringLiteral("'%1': a u32 fills an %2 only under a range rule at most %3 (at_most or boolean)")
                .arg(name, type == QShaderDescription::Int ? QStringLiteral("int") : QStringLiteral("float"))
                .arg(bound);
        }
    }
    return QString();
}

bool packRecordField(BlockValues &block, const frame_abi::Field &field, const QByteArray &record, QString *error)
{
    const BlockMember *member = block.layout().member(QByteArray(field.name));
    if (!member) {
        *error = QStringLiteral("'%1' is not a member of %2 (an unknown name is refused)")
                     .arg(QLatin1String(field.name), QString::fromLatin1(block.layout().name()));
        return false;
    }
    const QString fits = recordFieldFits(*member, field);
    if (!fits.isEmpty()) {
        *error = fits;
        return false;
    }
    return packRecordFieldAt(block, block.layout().memberIndex(member->name), field, record, error);
}

bool packRecordFieldAt(BlockValues &block, int index, const frame_abi::Field &field, const QByteArray &record,
                       QString *error)
{
    const int perElement = field.kind == frame_abi::FieldKind::F64x4 ? 4 : 1;
    const quint32 elementBytes = field.kind == frame_abi::FieldKind::U32 ? 4u : 8u * quint32(perElement);
    if (quint64(field.offset) + quint64(elementBytes) * field.count > quint64(record.size())) {
        *error = QStringLiteral("'%1' ends past the %2-byte record").arg(QLatin1String(field.name)).arg(record.size());
        return false;
    }
    QVarLengthArray<double, 256> numbers(qsizetype(field.count) * perElement);
    const char *data = record.constData() + field.offset;
    for (qsizetype i = 0; i < numbers.size(); ++i) {
        if (field.kind == frame_abi::FieldKind::U32) {
            quint32 value;
            std::memcpy(&value, data + 4 * i, 4);
            numbers[i] = double(value);
        } else {
            double value;
            std::memcpy(&value, data + 8 * i, 8);
            numbers[i] = value;
        }
    }
    return block.setAt(index, numbers.constData(), int(numbers.size()), error);
}

} // namespace srpss_core
