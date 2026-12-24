#pragma once

#define PY_SSIZE_T_CLEAN
#include <Python.h>

namespace srpss_audio {

// Puts the class Measure into the module. False with a Python error set when that failed.
bool addMeasure(PyObject *module);

// album_loudness(blocks), a function of the module.
extern const char *const kAlbumLoudnessDoc;
PyObject *albumLoudness(PyObject *module, PyObject *blocks);

} // namespace srpss_audio
