#pragma once

#define PY_SSIZE_T_CLEAN
#include <Python.h>

namespace srpss_audio {

// Puts the class Probe into the module. False with a Python error set when that failed.
bool addProbe(PyObject *module);

} // namespace srpss_audio
