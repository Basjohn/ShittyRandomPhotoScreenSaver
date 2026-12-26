// The core's own shaders: every file of native/core/shaders (and spectrum.frag, the product's), baked by qsb and held in
// the module (CMakeLists.txt writes core_shaders.h). Each is one array for the whole module, `<file>_qsb` with its
// `_size`, and one row of kCoreShaderFiles, so a list of recipes finds the ones that are in no pack (pipeline_recipe.h).
#pragma once

#include "core_shaders.h"

#include <rhi/qshader.h>

#include <QtCore/QByteArray>

namespace srpss_core {

inline QShader shaderFrom(const unsigned char *data, unsigned int size)
{
    return QShader::fromSerialized(QByteArray(reinterpret_cast<const char *>(data), int(size)));
}

} // namespace srpss_core
