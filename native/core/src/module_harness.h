// The module's entries that no product code calls, each group with its own table; module.cpp adds them to the module, so
// Python finds every entry in one place. What only a check, a tool or a test asks for belongs in one of these files:
// module.cpp keeps what the program itself calls.
#pragma once

#ifndef PY_SSIZE_T_CLEAN
#define PY_SSIZE_T_CLEAN
#endif
#include <Python.h>

namespace srpss_module {

extern PyMethodDef kHarnessMethods[];       // module_harness.cpp
extern PyMethodDef kHarnessReaderMethods[]; // module_harness_reader.cpp
extern PyMethodDef kHarnessSwitchMethods[]; // module_harness_switches.cpp
extern PyMethodDef kHarnessWindowMethods[]; // module_harness_window.cpp

} // namespace srpss_module
