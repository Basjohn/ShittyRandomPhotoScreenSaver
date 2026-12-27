#pragma once

// What Python and the audio core agree on (core/audio/core_module.py, EXPECTED_ABI): every change of a function, an argument,
// a returned value or a record Python reads raises both numbers. The loader refuses any other.
#define SRPSS_AUDIO_CORE_ABI 16
// Throwaway: one source changed.
