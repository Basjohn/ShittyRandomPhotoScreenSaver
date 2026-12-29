"""Fixed analysis geometry and measured Waveform anchors; no state, learned level, FFT or capture owner."""
import math

WAVEFORM_RAW_REFERENCES=(5.4,3.1,1.1)
WAVEFORM_REFERENCE_FFT=256
WAVEFORM_BLOCK_EXPONENTS=(1.,.9,.6)
# Pooled median eased raw level was 3.359 over four native 60s captures, after 3s pre-roll (2 Nov).
# Rounded fixed anchor for the existing passage follower; never learn it from the current song.
WAVEFORM_USUAL_RAW_LEVEL=3.4


#: The rate of everything the analysis gets, whatever a sound device runs at (``AudioCaptureBackend`` sees to it); the
#: bands' frequencies are read at it.
ANALYSIS_SAMPLE_RATE=48000


def analysis_band_edges(count,fft_bins):
    """The analysis spectrum's band edges (``count + 1`` magnitude indices, log-spaced from 1 to ``fft_bins``): the one
    owner of the banding ``bar_computation.fft_to_bars`` measures with."""
    import numpy as np
    return np.logspace(np.log10(1),np.log10(fft_bins),count+1,dtype="float32").astype("int32")


def analysis_band_centres(count,fft_bins,sample_rate=ANALYSIS_SAMPLE_RATE):
    """Each analysis band's centre in Hz: magnitude index ``i`` is the FFT's bin ``i + 1`` of a ``2 * fft_bins`` block.
    0 bins: unknown (``get_analysis_fft_bins`` before the first analysis, and between the worker's reset and the next one,
    while the last spectrum still stands), read as the reference block, for every reader."""
    fft_bins=int(fft_bins) if fft_bins>0 else WAVEFORM_REFERENCE_FFT//2
    edges=analysis_band_edges(count,fft_bins)
    centres=[]
    for band in range(count):
        start,end=int(edges[band]),int(edges[band+1])
        end=end if end>start else start+1
        centres.append(.5*(start+1+end)*sample_rate/(2.*fft_bins))
    return tuple(centres)


def raw_at_reference_fft(raw_value,block_scale,exponent):
    if block_scale==1. or raw_value<=0.:return raw_value
    return math.log1p(math.expm1(raw_value**(1./1.2))*block_scale**exponent)**1.2
