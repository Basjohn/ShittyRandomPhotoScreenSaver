# Splices the includes into a core shader before qsb bakes it (qsb has no include path). The line "//@srpss_conventions"
# becomes shaders/srpss_conventions.glsl, the production include's text (rendering/gl_programs/conventions.py
# SRPSS_CONVENTIONS_GLSL; tests/test_native_core_host.py keeps the two equal), and "//@srpss_defocus" becomes
# shaders/defocus_rule.glsl, what the defocus step's shaders have to agree on. A shader without a marker is copied
# unchanged.
# Usage: cmake -DINPUT=<source> -DOUTPUT=<composed> -DCONVENTIONS=<file> -DDEFOCUS=<file> -P compose_shader.cmake
file(READ "${INPUT}" _source)
file(READ "${CONVENTIONS}" _conventions)
file(READ "${DEFOCUS}" _defocus)
string(REPLACE "//@srpss_conventions" "${_conventions}" _source "${_source}")
string(REPLACE "//@srpss_defocus" "${_defocus}" _source "${_source}")
file(WRITE "${OUTPUT}" "${_source}")
