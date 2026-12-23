#pragma once

#define PY_SSIZE_T_CLEAN
#include <Python.h>

#include "device/listener.h"

namespace srpss_audio {

// Puts the class Engine into the module. False with a Python error set when that failed. `road`: a listener's own press
// opens a device; null: in this module nothing but a Consent does.
bool addEngine(PyObject *module, RoadMaker road);

} // namespace srpss_audio
