#pragma once

#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include "device/road.h"

namespace srpss_audio {

// Puts the class Engine into the module. False with a Python error set when that failed. `roads`: the ways to
// a device that this module has. Without one nothing but a Consent opens any.
bool addEngine(PyObject *module, const Roads &roads);

} // namespace srpss_audio
