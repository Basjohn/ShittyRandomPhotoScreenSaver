// What the module's entries share: module_shared.h has the contract.
#include "module_shared.h"

#include <QtCore/QJsonDocument>

namespace srpss_module {

void put(PyObject *dict, const char *key, PyObject *value)
{
    if (!value)
        return;
    PyDict_SetItemString(dict, key, value);
    Py_DECREF(value);
}

PyObject *pyStr(const QString &s)
{
    const QByteArray u = s.toUtf8();
    return PyUnicode_FromStringAndSize(u.constData(), u.size());
}

PyObject *pyJson(const QByteArray &json)
{
    return PyUnicode_FromStringAndSize(json.constData(), json.size());
}

PyObject *pyJson(const QJsonObject &object)
{
    return pyJson(QJsonDocument(object).toJson(QJsonDocument::Compact));
}

Hosts &hosts()
{
    static Hosts &h = *new Hosts;
    return h;
}

srpss_core::Host *hostOf(long long handle)
{
    srpss_core::Host *host = hosts().live.value(handle).get();
    if (!host)
        PyErr_Format(PyExc_KeyError, "no host %lld (closed, or never created)", handle);
    return host;
}

srpss_core::HiddenHost *hiddenOf(long long handle)
{
    srpss_core::Host *host = hostOf(handle);
    if (!host)
        return nullptr;
    auto *hidden = dynamic_cast<srpss_core::HiddenHost *>(host);
    if (!hidden)
        PyErr_Format(PyExc_TypeError, "host %lld is not a hidden host", handle);
    return hidden;
}

PyObject *runtimeError(const QString &error)
{
    PyErr_SetString(PyExc_RuntimeError, error.toUtf8().constData());
    return nullptr;
}

Composites &composites()
{
    static Composites *c = new Composites;
    return *c;
}

bool compositeWasIssued(long long handle)
{
    return handle > 0 && handle < composites().next;
}

srpss_core::CompositeItem *compositeOf(long long handle)
{
    srpss_core::CompositeItem *item = composites().live.value(handle).data();
    if (item)
        return item;
    if (compositeWasIssued(handle))
        PyErr_Format(PyExc_RuntimeError, "composite %lld was destroyed, or deleted with its parent item", handle);
    else
        PyErr_Format(PyExc_KeyError, "no composite %lld (never created)", handle);
    return nullptr;
}

bool packArgument(PyObject *object, QByteArray *out)
{
    if (object == Py_None) {
        out->clear();
        return true;
    }
    if (!PyBytes_Check(object)) {
        PyErr_SetString(PyExc_TypeError, "a shader pack is bytes (a .qsb) or None");
        return false;
    }
    // The limited API's function forms (the module builds against it: no PyBytes_AS_STRING / PyBytes_GET_SIZE).
    const char *data = PyBytes_AsString(object);
    const Py_ssize_t size = PyBytes_Size(object);
    if (!data || size < 0)
        return false;                         // the error is set
    *out = QByteArray(data, qsizetype(size));
    return true;
}

bool settingsArgument(const char *json, Py_ssize_t length, QJsonObject *out)
{
    QJsonParseError parse;
    const QJsonDocument document = QJsonDocument::fromJson(QByteArray(json, qsizetype(length)), &parse);
    if (parse.error != QJsonParseError::NoError || !document.isObject()) {
        PyErr_SetString(PyExc_ValueError, "the settings are a JSON object of name -> number or list of numbers");
        return false;
    }
    *out = document.object();
    return true;
}

srpss_core::SpectrumSource *spectrumOf(long long handle)
{
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    srpss_core::SpectrumSource *source = item->spectrum();
    if (!source)
        PyErr_Format(PyExc_RuntimeError, "composite %lld has no Spectrum bound", handle);
    return source;
}

bool packsArgument(PyObject *object, QList<QByteArray> *out)
{
    out->clear();
    if (!PySequence_Check(object) || PyBytes_Check(object)) {
        PyErr_SetString(PyExc_TypeError, "the packs are a sequence of bytes (one .qsb per pass, in order)");
        return false;
    }
    const Py_ssize_t count = PySequence_Size(object);
    if (count < 0)
        return false;
    for (Py_ssize_t i = 0; i < count; ++i) {
        PyObject *item = PySequence_GetItem(object, i); // a new reference
        if (!item)
            return false;
        if (!PyBytes_Check(item)) {
            Py_DECREF(item);
            PyErr_SetString(PyExc_TypeError, "each pack is bytes (a .qsb)");
            return false;
        }
        const char *data = PyBytes_AsString(item);
        const Py_ssize_t size = PyBytes_Size(item);
        if (!data || size < 0) {
            Py_DECREF(item);
            return false;
        }
        out->append(QByteArray(data, qsizetype(size)));
        Py_DECREF(item);
    }
    return true;
}

bool programArgument(const char *json, Py_ssize_t length, PyObject *packs, srpss_core::ModeProgram *out,
                     srpss_core::UnpackedShaders *unpacked)
{
    QList<QByteArray> bytes;
    if (!packsArgument(packs, &bytes))
        return false;
    QString error;
    if (!srpss_core::ModeProgram::fromJson(QByteArray(json, qsizetype(length)), bytes, out, &error, unpacked)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return false;
    }
    return true;
}

QSharedPointer<const srpss_core::RuntimeSchema> schemaArgument(const char *json, Py_ssize_t length)
{
    QString error;
    QSharedPointer<const srpss_core::RuntimeSchema> schema =
        srpss_core::RuntimeSchema::fromJson(QByteArray(json, qsizetype(length)), &error);
    if (!schema)
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
    return schema;
}

srpss_core::ModeSource *modeOf(long long handle)
{
    srpss_core::CompositeItem *item = compositeOf(handle);
    if (!item)
        return nullptr;
    srpss_core::ModeSource *source = item->mode();
    if (!source)
        PyErr_Format(PyExc_RuntimeError, "composite %lld draws no generic mode", handle);
    return source;
}

bool cardArgument(const char *json, Py_ssize_t length, srpss_core::ModeCard *out)
{
    QString error;
    if (!srpss_core::ModeCard::fromJson(QByteArray(json, qsizetype(length)), out, &error)) {
        PyErr_SetString(PyExc_ValueError, error.toUtf8().constData());
        return false;
    }
    return true;
}

bool bytesList(PyObject *sequence, const char *what, QList<QByteArray> *out)
{
    // The stable ABI (abi3): PySequence_Size and PySequence_GetItem (a new reference each), never the Fast macros.
    const Py_ssize_t count = PySequence_Check(sequence) ? PySequence_Size(sequence) : -1;
    if (count < 0) {
        PyErr_Format(PyExc_TypeError, "%s: a sequence of bytes", what);
        return false;
    }
    for (Py_ssize_t i = 0; i < count; ++i) {
        PyObject *item = PySequence_GetItem(sequence, i);
        if (!item)
            return false;
        if (!PyBytes_Check(item)) {
            Py_DECREF(item);
            PyErr_Format(PyExc_TypeError, "%s: every element is bytes", what);
            return false;
        }
        out->append(QByteArray(PyBytes_AsString(item), qsizetype(PyBytes_Size(item))));
        Py_DECREF(item);
    }
    return true;
}

bool intsArgument(PyObject *object, QList<int> *out, const char *what)
{
    if (!PySequence_Check(object)) {
        PyErr_Format(PyExc_TypeError, "%s are a sequence of ints", what);
        return false;
    }
    const Py_ssize_t n = PySequence_Size(object);
    if (n < 0)
        return false;
    for (Py_ssize_t i = 0; i < n; ++i) {
        PyObject *item = PySequence_GetItem(object, i); // a new reference
        if (!item)
            return false;
        const long value = PyLong_AsLong(item);
        Py_DECREF(item);
        if (value == -1 && PyErr_Occurred())
            return false;
        out->append(int(value));
    }
    return true;
}

PyObject *pyU32(quint32 value)
{
    return PyLong_FromUnsignedLong(static_cast<unsigned long>(value));
}

PyObject *pyU64(quint64 value)
{
    return PyLong_FromUnsignedLongLong(static_cast<unsigned long long>(value));
}

PyObject *slotHeadDict(const srpss_core::SlotHead &head)
{
    PyObject *d = PyDict_New();
    if (!d)
        return nullptr;
    put(d, "sequence", pyU64(head.sequence));
    put(d, "payload_bytes", pyU32(head.payloadBytes));
    put(d, "payload_schema", pyU32(head.payloadSchema));
    put(d, "logical_timestamp", PyFloat_FromDouble(head.logicalTimestamp));
    if (std::isnan(head.sourceTimestamp)) {
        Py_INCREF(Py_None);
        put(d, "source_timestamp", Py_None);
    } else {
        put(d, "source_timestamp", PyFloat_FromDouble(head.sourceTimestamp));
    }
    put(d, "flags", pyU32(head.flags));
    put(d, "protected_edge_mask", pyU32(head.protectedEdgeMask));
    put(d, "runtime_generation", pyU32(head.runtimeGeneration));
    put(d, "engine_generation", pyU32(head.engineGeneration));
    put(d, "activation_id", pyU32(head.activationId));
    put(d, "mode_code", pyU32(head.modeCode));
    put(d, "publish_ns", pyU64(head.publishNs));
    return d;
}

Backdrops &backdrops()
{
    static Backdrops *b = new Backdrops;
    return *b;
}

bool backdropWasIssued(long long handle)
{
    return handle > 0 && handle < backdrops().next;
}

srpss_core::BackdropItem *backdropOf(long long handle)
{
    srpss_core::BackdropItem *item = backdrops().live.value(handle).data();
    if (item)
        return item;
    if (backdropWasIssued(handle))
        PyErr_Format(PyExc_RuntimeError, "backdrop %lld was destroyed, or deleted with its parent item", handle);
    else
        PyErr_Format(PyExc_KeyError, "no backdrop %lld (never created)", handle);
    return nullptr;
}

} // namespace srpss_module
