// What the module's entries share: numbers and texts to Python, arguments from it, and the hosts, composites and
// backdrops by their handles. Its users are module.cpp, the product's entries, and module_harness*.cpp, the checks'.
#pragma once

#ifndef PY_SSIZE_T_CLEAN
#define PY_SSIZE_T_CLEAN
#endif
#include <Python.h>

#include "backdrop.h"
#include "composite.h"
#include "host_adapter.h"
#include "mode_content.h"
#include "mode_schema.h"
#include "packet_reader.h"
#include "spectrum.h"

#include <QtCore/QByteArray>
#include <QtCore/QHash>
#include <QtCore/QJsonObject>
#include <QtCore/QList>
#include <QtCore/QPointer>
#include <QtCore/QSharedPointer>
#include <QtCore/QString>

#include <memory>

namespace srpss_module {

void put(PyObject *dict, const char *key, PyObject *value);

PyObject *pyStr(const QString &s);

PyObject *pyJson(const QByteArray &json);

PyObject *pyJson(const QJsonObject &object);

struct Hosts
{
    qint64 next = 1;
    QHash<qint64, std::shared_ptr<srpss_core::Host>> live;
};

// Never destroyed (README.md, "Module state"): a host still open at the process's end would close there, waiting for a
// render thread that is gone already.
Hosts &hosts();

srpss_core::Host *hostOf(long long handle);

srpss_core::HiddenHost *hiddenOf(long long handle);

PyObject *runtimeError(const QString &error);

// The live items by handle. An item leaves the table when it is destroyed, by composite_destroy or with its parent item
// (its QObject::destroyed): an item deleted with its parent (a scene's root retired without the owner's destroy) left a
// null entry behind for the rest of the process before, and composite_live's "handles" never returned to 0. Handles are
// never reused (``next`` only grows), so a handle below ``next`` and not in the table is a gone item, never a stranger.
// The table is never destroyed: an item's destroyed signal may come during the process's exit, after the statics.
struct Composites
{
    qint64 next = 1;
    QHash<qint64, QPointer<srpss_core::CompositeItem>> live;
};

Composites &composites();

bool compositeWasIssued(long long handle);

srpss_core::CompositeItem *compositeOf(long long handle);

// The pack argument: bytes (a .qsb tools/regen_qrc.py --shaders baked) or None (the module's compiled-in copy, the
// harness's negative control only).
bool packArgument(PyObject *object, QByteArray *out);

bool settingsArgument(const char *json, Py_ssize_t length, QJsonObject *out);

srpss_core::SpectrumSource *spectrumOf(long long handle);

// The passes' fragment packs: a sequence of bytes, one per declared pass, in order.
bool packsArgument(PyObject *object, QList<QByteArray> *out);

bool programArgument(const char *json, Py_ssize_t length, PyObject *packs, srpss_core::ModeProgram *out,
                     srpss_core::UnpackedShaders *unpacked = nullptr);

QSharedPointer<const srpss_core::RuntimeSchema> schemaArgument(const char *json, Py_ssize_t length);

srpss_core::ModeSource *modeOf(long long handle);

bool cardArgument(const char *json, Py_ssize_t length, srpss_core::ModeCard *out);

// ABI 43: a Python sequence of bytes as a list (false with a TypeError set).
bool bytesList(PyObject *sequence, const char *what, QList<QByteArray> *out);

// A sequence of ints (the limited API's calls only).
bool intsArgument(PyObject *object, QList<int> *out, const char *what);

PyObject *pyU32(quint32 value);

PyObject *pyU64(quint64 value);

PyObject *slotHeadDict(const srpss_core::SlotHead &head);

// The live backdrop items by handle, kept as the composites' table is: an item leaves it when it is destroyed, by
// backdrop_destroy or with its parent item (its QObject::destroyed). Before, an item deleted with its parent (a card or
// scene root retired without the owner's destroy) left a null entry for the rest of the process. Handles are never
// reused, so a handle below ``next`` and not in the table is a gone item. The table is never destroyed: a destroyed
// signal may come during the process's exit, after the statics.
struct Backdrops
{
    qint64 next = 1;
    QHash<qint64, QPointer<srpss_core::BackdropItem>> live;
};

Backdrops &backdrops();

bool backdropWasIssued(long long handle);

srpss_core::BackdropItem *backdropOf(long long handle);

} // namespace srpss_module
