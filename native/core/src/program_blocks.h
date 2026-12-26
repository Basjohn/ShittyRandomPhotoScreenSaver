// Program blocks: a runtime-loaded shader's uniform blocks, packed by reflected name (N2.5's standing port rule).
//
// Every native port of a Visualizer mode draws its product fragment shader from the pack ``tools/regen_qrc.py
// --shaders`` bakes (loaded at run time from bytes Python hands over: no module rebuild for a shader change), and
// fills its std140 block by NAME:
// - values that come from Settings or the card are resolved in Python (the spec system) and handed over as
//   name -> number or list of numbers (setJson): packed at the reflected offset, type and strides;
// - only per-frame and simulation arithmetic is hand-written C++, and it sets its members through the same set().
// An unknown name, or a value of the wrong size, is refused with a reason; unfilled() names every reflected member
// nobody set (a harness error: a member the shader reads that no side fills).
//
// std140: scalars and vectors at their offset, 4 bytes a component (ints as int32, floats as float32 rounded to
// nearest, as Python's struct.pack('<f')); column-major mat3 as 9 floats in reflected columns; mat4 as 16 floats,
// column-major. Arrays use the reflected stride. When qsb omits it, mat3 arrays derive it from the reflected size
// and count; scalar and vector arrays use the std140 element alignment.
//
// N2.9, the frame block by name: a generic mode's per-frame values come from its frame record, packed into its frame
// block the same way (packRecordField): the block member named as the record's field takes the field's numbers (a u32
// or an f64 one number an element, an f64x4 four), at the member's reflected offset, type and stride. A field fits a
// member only exactly (recordFieldFits): f64 numbers fill the float member's components in order (matrices by
// column), an f64x4 fills a vec4, a u32 fills a uint or bool, or an int or float under a range rule that keeps it
// exact (at_most within int32 or 2^24, or boolean: audit N29 L7). A u32 sequence of 2/3/4 fills one matching
// uvec2/3/4, including a length-one array. The record must supply every logical component.
#pragma once

#include "frame_abi_generated.h"

#include <QtCore/QByteArray>
#include <QtCore/QHash>
#include <QtCore/QJsonObject>
#include <QtCore/QJsonValue>
#include <QtCore/QList>
#include <QtCore/QString>
#include <QtCore/QStringList>
#include <rhi/qshader.h>

namespace srpss_core {

struct BlockMember
{
    QByteArray name;
    int type = 0;            // QShaderDescription::VariableType
    int offset = 0;
    int size = 0;            // reflected member size in bytes, including its array if present
    int count = 1;           // array elements (1 when not an array)
    int stride = 0;          // array stride in bytes
    bool strideInferred = false;
    int dimensions = 0;      // array dimensions (0: not an array)
    int matrixStride = 0;
    bool matrixIsRowMajor = false;
    // Logical components per element; 0 for unsupported types and multidimensional arrays.
    int components() const;
};

class BlockLayout
{
public:
    // The block named ``blockName`` of ``shader``; invalid when the shader has no such block.
    static BlockLayout reflect(const QShader &shader, const QByteArray &blockName);

    bool valid() const { return m_valid; }
    QByteArray name() const { return m_name; }
    int size() const { return m_size; }
    int binding() const { return m_binding; }
    const QList<BlockMember> &members() const { return m_members; }
    const BlockMember *member(const QByteArray &name) const;
    // The member's index in members(), -1 when the block has none of that name (the first of a repeated name).
    int memberIndex(const QByteArray &name) const { return m_index.value(name, -1); }
    QJsonObject toJson() const;

private:
    bool m_valid = false;
    QByteArray m_name;
    int m_size = 0;
    int m_binding = -1;
    QList<BlockMember> m_members;
    // N5.6: name -> index in m_members, made with them. A lookup by name was a scan of the members, and the settings
    // check and pack look a name up in every pass: Extruded Bubble's 937 settings over 38 passes of 1776 members held
    // each settings call (every frame under Auto Rotate) for about 47 ms with the GIL.
    QHash<QByteArray, int> m_index;
};

class BlockValues
{
public:
    BlockValues() = default;
    explicit BlockValues(const BlockLayout &layout);

    const BlockLayout &layout() const { return m_layout; }
    // ``count`` numbers for ``name`` (components x elements, elements in order); refused when the name is not a
    // member or the count is not the member's size (an array may be given fewer elements: the rest stay zero).
    bool set(const QByteArray &name, const double *values, int count, QString *error);
    bool set(const QByteArray &name, double value, QString *error) { return set(name, &value, 1, error); }
    // The same for the layout's member `index` (memberIndex): what a frame's plan sets, its names looked up once.
    bool setAt(int index, const double *values, int count, QString *error);
    // Whether setAt would take them (its reason when not); nothing is written.
    bool takesAt(int index, const double *values, int count, QString *error) const;
    // Every key of ``values``: a number, or an array of numbers; refused whole on the first bad key (nothing set).
    bool setJson(const QJsonObject &values, QString *error);
    QStringList unfilled() const;
    bool complete() const { return !m_filled.contains(false); } // nothing unfilled (no list made)
    QStringList filled() const;
    const QByteArray &bytes() const { return m_bytes; }
    // ABI 70 (the whole-scene upscale's prev_ members and jitter): a packed member's bytes as they stand (empty when the
    // name is no member); set back whole (refused unless `bytes` is exactly the member's reflected size), which fills it.
    QByteArray memberBytes(const QByteArray &name) const;
    QByteArray memberBytesAt(int index) const;
    bool setMemberBytesAt(int index, const QByteArray &bytes);
    // ABI 70: `delta` added to one float of a float, vecN or mat4 member (`component`: its k-th float in memory order, a
    // mat4's column-major); false for any other member, a component past it or a member not yet filled.
    bool addToFloatAt(int index, int component, double delta);

private:
    BlockLayout m_layout;
    QByteArray m_bytes;
    QList<bool> m_filled;  // Qt containers only: the core imports nothing from the STL DLL (P1 risk 4)
};

// One number of a settings JSON: a number, a boolean as 0 or 1, or the string "-0", which is negative zero (N5.6: Qt's
// JSON parser stores -0.0 as the integer 0, so ``rendering/native/program_values.settings_json`` writes a negative
// zero as "-0" and its sign reaches the block as the Python renderer packs it). False for anything else.
bool settingNumber(const QJsonValue &value, double *out);

// N2.9: why the record's `field` cannot fill the block's `member` (empty: it fits exactly).
QString recordFieldFits(const BlockMember &member, const frame_abi::Field &field);

// N2.9: the record's `field` into the member of the same name; refused (with the reason) when the block has no such
// member, the field does not fit it, or the record is not long enough to hold the field.
bool packRecordField(BlockValues &block, const frame_abi::Field &field, const QByteArray &record, QString *error);
// The same into the layout's member `index`, whose fit (recordFieldFits) the caller has checked once.
bool packRecordFieldAt(BlockValues &block, int index, const frame_abi::Field &field, const QByteArray &record,
                       QString *error);

} // namespace srpss_core
