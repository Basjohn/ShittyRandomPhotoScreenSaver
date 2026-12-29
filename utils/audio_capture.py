"""
Audio capture utilities for system loopback audio.

Captures Windows system output through PyAudioWPatch. The non-Windows platform
boundary uses sounddevice; selected-backend failure never switches implementations.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Optional, Any
import platform
import sys
import time

from core.logging.logger import get_logger, is_verbose_logging

logger = get_logger(__name__)


class CaptureState(Enum):
    """Explicit capture lifecycle state.

    ``STARTING`` exists because a stream that has just been opened has not
    necessarily delivered its first callback yet. Classifying that window as
    unhealthy caused an immediate self-restart at startup.
    """

    STOPPED = "stopped"
    STARTING = "starting"
    HEALTHY = "healthy"
    STALE = "stale"
    FAILED = "failed"


# Allowance for the first callback after a stream reports a successful start.
CAPTURE_FIRST_CALLBACK_GRACE_S = 1.0
# Existing health threshold, applied only once callbacks have actually been seen.
CAPTURE_STALE_AFTER_S = 0.5


@dataclass
class AudioCaptureConfig:
    """Configuration for audio capture."""
    sample_rate: int = 48000
    channels: int = 2
    block_size: int = 1024
    dtype: str = "float32"


@dataclass(frozen=True)
class SoundSource:
    """One place the Visualizers' sound can come from. They hear exactly one at a time
    (``SpotifyVisualizerAudioWorker.set_sound_source``)."""

    name: str                                                                       # for the log
    open: Callable[[AudioCaptureConfig], Optional["AudioCaptureBackend"]]           # called on the capture lane
    #: It delivers by itself, like a device, so when nothing comes it is dead and may be opened again. False: it is asked
    #: (``AudioCaptureBackend.pull``), and its silence is just silence.
    delivers: bool = True


def mixed_to_mono(np: Any, samples: Any) -> Any:
    """What the analysis hears of frames x channels: the mean of both sides, or of the two loudest of more channels."""
    if samples.shape[1] <= 1:
        return samples.reshape(-1)
    if samples.shape[1] > 2:
        energy = np.sum(samples * samples, axis=0)
        samples = samples[:, np.argsort(energy)[-2:]]
    return np.mean(samples, axis=1, dtype=np.float32)


class AudioCaptureBackend(ABC):
    """Abstract base class for audio capture backends."""
    
    @abstractmethod
    def start(self, callback: Callable[[Any], None]) -> bool:
        """Start audio capture with the given callback.
        
        Args:
            callback: Function called with audio samples (numpy array)
            
        Returns:
            True if capture started successfully
        """
        pass
    
    @abstractmethod
    def stop(self) -> None:
        """Stop audio capture and release resources."""
        pass
    
    def pull(self) -> None:
        """For a source that does not deliver by itself: hand over what has been heard since the last time. The engine
        asks in its own step and only while music plays, so there is no thread and no timer."""

    @abstractmethod
    def is_running(self) -> bool:
        """Check if capture is currently running."""
        pass
    
    @property
    @abstractmethod
    def sample_rate(self) -> int:
        """The rate of what the callback gets, whatever the device behind it runs at."""
        pass
    
    @property
    @abstractmethod
    def channels(self) -> int:
        """Get the number of channels being captured."""
        pass

    # ------------------------------------------------------------------
    # Capture health lifecycle (shared by every backend)
    # ------------------------------------------------------------------
    # These are class-level defaults so a backend that has never started still
    # answers the state query safely.
    _capture_state: CaptureState = CaptureState.STOPPED
    _capture_started_ts: float = 0.0
    _last_callback_ts: float = 0.0
    _native_release_failed: bool = False
    _native_callback_failures: int = 0

    def _to_analysis_rate(self, rate: int, callback: Callable[[Any], None]) -> Any:
        """The one place where a device's sound is brought to the configured rate, the analysis' own, in the mode's
        blocks: made anew with every stream, so nothing of an older one is in it. None for a device that runs at that
        rate: its packets go to ``callback`` as they are."""
        if rate == self._sample_rate:
            return None
        from utils.audio_rate import LiveToAnalysis

        logger.info("[AUDIO] The device runs at %d Hz; its sound is brought to %d Hz", rate, self._sample_rate)
        return LiveToAnalysis(rate, self._sample_rate, max(0, int(self._config.block_size or 0)), callback)

    def _report_native_callback_failure(self) -> None:
        self._native_callback_failures += 1
        if self._native_callback_failures == 1 or self._native_callback_failures % 1000 == 0:
            logger.error(
                "[AUDIO] %s native PCM callback failed; packet rejected (failures=%d)",
                type(self).__name__, self._native_callback_failures, exc_info=True,
            )

    def _note_native_callback_recovered(self) -> None:
        if self._native_callback_failures:
            logger.info(
                "[AUDIO] %s native PCM callback recovered after %d rejected packets",
                type(self).__name__, self._native_callback_failures,
            )
            self._native_callback_failures = 0

    def _check_native_release_failure(self) -> None:
        if self._native_release_failed:
            raise RuntimeError(
                f"{type(self).__name__} native release previously failed; "
                "retained resources cannot be retried or reopened"
            )

    def _report_native_release_failure(self, operation: str) -> None:
        self._native_release_failed = True
        self._note_capture_failed()
        logger.error(
            "[AUDIO] %s native %s failed; unresolved resource handles are retained",
            type(self).__name__, operation, exc_info=True,
        )

    def _note_capture_starting(self) -> None:
        """Record a stream that opened successfully but has no callback yet."""
        self._capture_started_ts = time.monotonic()
        self._last_callback_ts = 0.0
        self._capture_state = CaptureState.STARTING

    def _note_capture_callback(self) -> None:
        """Record one delivered audio callback (audio thread)."""
        self._last_callback_ts = time.monotonic()
        if self._capture_state is not CaptureState.HEALTHY:
            self._capture_state = CaptureState.HEALTHY

    def _note_capture_stopped(self) -> None:
        self._capture_state = CaptureState.STOPPED
        self._capture_started_ts = 0.0
        self._last_callback_ts = 0.0

    def _note_capture_failed(self) -> None:
        self._capture_state = CaptureState.FAILED
        self._capture_started_ts = 0.0
        self._last_callback_ts = 0.0

    def capture_state(self) -> CaptureState:
        """Return the current derived capture state.

        Pure observation: it never mutates state, so a late first callback can
        still promote a ``STARTING`` stream to ``HEALTHY``.
        """
        state = self._capture_state
        if state is CaptureState.STARTING:
            started = float(self._capture_started_ts or 0.0)
            if started > 0.0 and (time.monotonic() - started) >= CAPTURE_FIRST_CALLBACK_GRACE_S:
                return CaptureState.STALE
            return CaptureState.STARTING
        if state is CaptureState.HEALTHY:
            last = float(self._last_callback_ts or 0.0)
            if last <= 0.0 or (time.monotonic() - last) >= CAPTURE_STALE_AFTER_S:
                return CaptureState.STALE
            return CaptureState.HEALTHY
        return state

    def is_healthy(self) -> bool:
        """True only while callbacks are actually flowing."""
        return self.capture_state() is CaptureState.HEALTHY

    def is_capture_starting(self) -> bool:
        """True while a successfully started stream still awaits its first callback."""
        return self.capture_state() is CaptureState.STARTING

    def is_capture_stale(self) -> bool:
        """True only for a stream that ran (or should have) and then went quiet.

        This is the sole restart authority. A just-started capture is never
        stale, so an immediate wake cannot bounce it.
        """
        return self.capture_state() is CaptureState.STALE

    @abstractmethod
    def restart(self) -> bool:
        """Restart the capture stream.

        Returns:
            True if restarted successfully
        """
        pass


class PyAudioWPatchBackend(AudioCaptureBackend):
    """Audio capture using PyAudioWPatch WASAPI loopback (Windows only)."""
    
    def __init__(self, config: AudioCaptureConfig = None):
        self._config = config or AudioCaptureConfig()
        self._stream = None
        self._pa = None
        self._running = False
        self._sample_rate = self._config.sample_rate
        self._channels = self._config.channels
        self._negotiated_block_size: int = 0
        self._np = None
        self._last_callback_ts: float = 0.0
        self._callback: Optional[Callable[[Any], None]] = None
    
    def _find_loopback_device(self, pa) -> Optional[dict]:
        """Find the best loopback device for WASAPI capture."""
        try:
            import pyaudiowpatch as pyaudio
            wasapi_info = pa.get_host_api_info_by_type(pyaudio.paWASAPI)
        except OSError:
            logger.exception("[AUDIO] Selected WASAPI host API is unavailable")
            return None
        
        if wasapi_info is None:
            logger.error("[AUDIO] Selected WASAPI host API could not be resolved")
            return None
            
        # Get default output device
        try:
            default_speakers = pa.get_device_info_by_index(
                wasapi_info["defaultOutputDevice"]
            )
        except Exception:
            logger.exception("[AUDIO] Selected default WASAPI output device could not be resolved")
            return None
        
        if default_speakers is None:
            logger.error("[AUDIO] Selected default WASAPI output device is missing")
            return None
            
        # If already a loopback device, use it directly
        if default_speakers.get("isLoopbackDevice"):
            return default_speakers
        
        # Find matching loopback device
        try:
            base_name = str(default_speakers.get("name", ""))
            for loopback in pa.get_loopback_device_info_generator():
                loop_name = str(loopback.get("name", ""))
                if base_name and base_name in loop_name:
                    return loopback
            logger.error(
                "[AUDIO] No WASAPI loopback matches selected default output %r; capture start rejected",
                base_name,
            )
            return None
        except Exception:
            logger.exception("[AUDIO] Selected default WASAPI output loopback lookup failed")
            return None
    
    def start(self, callback: Callable[[Any], None]) -> bool:
        self._check_native_release_failure()
        if self._running:
            return True
        started = self._start_stream(callback)
        if not started:
            self._note_capture_failed()
        return started

    def _start_stream(self, callback: Callable[[Any], None]) -> bool:
        # Check platform
        if not platform.system().lower().startswith("win"):
            logger.debug("[AUDIO] PyAudioWPatch only available on Windows")
            return False
        
        # Import numpy
        try:
            import numpy as np
            self._np = np
        except ImportError:
            logger.debug("[AUDIO] numpy not available")
            return False
        
        # Import pyaudiowpatch
        try:
            import pyaudiowpatch as pyaudio
        except ImportError:
            logger.debug("[AUDIO] PyAudioWPatch not available")
            return False
        
        # Initialize PyAudio
        try:
            self._pa = pyaudio.PyAudio()
        except Exception as e:
            logger.debug("[AUDIO] Failed to initialize PyAudio: %s", e)
            return False
        
        # Find loopback device
        device = self._find_loopback_device(self._pa)
        if device is None:
            if is_verbose_logging():
                logger.debug("[AUDIO] No WASAPI loopback device found; aborting PyAudioWPatch start")
            self._cleanup_pa()
            return False
        
        # Get device parameters
        try:
            self._channels = int(device["maxInputChannels"])
            rate = int(device["defaultSampleRate"])
            if self._channels <= 0 or rate <= 0:
                raise ValueError("native capture channels and sample rate must be positive")
        except Exception:
            logger.exception("[AUDIO] Invalid selected PyAudioWPatch device metadata; capture start rejected")
            self._cleanup_pa()
            return False
        
        if is_verbose_logging():
            logger.debug(
                "[AUDIO] PyAudioWPatch selected device=%s (index=%s, channels=%s, sample_rate=%s)",
                device.get("name", "<unknown>"),
                device.get("index"),
                self._channels,
                rate,
            )
        
        # Create stream callback
        self._callback = callback  # Store for restart
        convert = self._to_analysis_rate(rate, callback)
        
        def stream_callback(in_data, frame_count, time_info, status):
            try:
                samples = self._np.frombuffer(in_data, dtype=self._np.float32)
                # PortAudio frame_count is advisory metadata at this boundary.
                # The known-good path shaped the actual float32 payload. Reject
                # malformed channel framing, but never discard a valid packet
                # solely because metadata disagrees with its byte payload.
                channels = int(self._channels)
                if channels <= 0 or samples.size <= 0 or samples.size % channels:
                    raise ValueError("native float32 PCM packet is not divisible by resolved channels")
                samples = samples.reshape(samples.size // channels, channels)
                if convert is None:
                    callback(samples)
                else:
                    convert(samples, lost=status and status & pyaudio.paInputOverflow)
                self._note_capture_callback()
                self._note_native_callback_recovered()
            except Exception:
                if convert is not None:
                    convert.begin_anew()  # a packet is missing
                self._report_native_callback_failure()
            return (None, pyaudio.paContinue)
        
        # The settings authority selects one exact block size. Zero is the
        # native PortAudio unspecified size (Settings: Auto (Driver)); a failed
        # explicit request must not silently substitute another authored size.
        block_size = max(0, int(self._config.block_size))
        try:
            self._note_capture_starting()
            self._stream = self._pa.open(
                format=pyaudio.paFloat32,
                channels=self._channels,
                rate=rate,
                input=True,
                input_device_index=device["index"],
                # A converted sound is cut into the mode's blocks behind the filter: PortAudio, which would cut them
                # here, hands over the driver's packets as they come. So each block is cut once and never waits twice.
                frames_per_buffer=block_size if convert is None else 0,
                stream_callback=stream_callback,
            )
            self._stream.start_stream()
            self._running = True
            if self._last_callback_ts <= 0.0:
                self._note_capture_starting()
            self._negotiated_block_size = block_size
            logger.info(
                "[AUDIO] PyAudioWPatch stream running (device=%s, negotiated_block=%d, requested=%d)",
                device.get("name", "<unknown>"), block_size, block_size,
            )
            return True
        except Exception:
            logger.exception("[AUDIO] PyAudioWPatch stream open failed (requested_block=%d)", block_size)
            if self._stream is not None:
                self._close_stream()
            self._cleanup_pa()
            return False

    def restart(self) -> bool:
        """Restart the capture stream."""
        self.stop()
        if self._callback is not None:
            return self.start(self._callback)
        return False

    def _cleanup_pa(self) -> None:
        """Clean up PyAudio resources."""
        self._check_native_release_failure()
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                self._report_native_release_failure("PyAudio termination")
                raise
            self._pa = None

    def _close_stream(self) -> None:
        self._check_native_release_failure()
        if self._stream is not None:
            try:
                self._stream.stop_stream()
                self._stream.close()
            except Exception:
                self._report_native_release_failure("stream close")
                raise
            self._stream = None

    def stop(self) -> None:
        self._running = False
        self._close_stream()
        self._cleanup_pa()
        self._negotiated_block_size = 0
        self._note_capture_stopped()
    
    def is_running(self) -> bool:
        return self._running
    
    @property
    def sample_rate(self) -> int:
        return self._sample_rate
    
    @property
    def channels(self) -> int:
        return self._channels


class SounddeviceBackend(AudioCaptureBackend):
    """Audio capture for the non-Windows sounddevice platform boundary."""
    
    def __init__(self, config: AudioCaptureConfig = None):
        self._config = config or AudioCaptureConfig()
        self._stream = None
        self._sd = None
        self._running = False
        self._sample_rate = self._config.sample_rate
        self._channels = self._config.channels
        self._negotiated_block_size: int = 0
        self._np = None
        self._last_callback_ts: float = 0.0
        self._callback: Optional[Callable[[Any], None]] = None

    def _find_wasapi_loopback_device(self) -> Optional[dict]:
        """Find WASAPI loopback device via sounddevice."""
        if not platform.system().lower().startswith("win"):
            return None

        try:
            hostapis = self._sd.query_hostapis()
            wasapi_idx = None
            for i, api in enumerate(hostapis):
                if "wasapi" in api.get("name", "").lower():
                    wasapi_idx = i
                    break
            
            if wasapi_idx is None:
                return None
            
            wasapi = hostapis[wasapi_idx]
            
            # Try host API's default output device
            default_out_idx = wasapi.get("default_output_device")
            if default_out_idx is not None and default_out_idx >= 0:
                try:
                    dev = self._sd.query_devices(default_out_idx)
                    if dev.get("max_input_channels", 0) > 0:
                        return dev
                except Exception as e:
                    logger.debug("[AUDIO] Exception suppressed: %s", e)
            
            # Fallback to global default output if it's WASAPI
            try:
                global_out = self._sd.query_devices(kind="output")
                if global_out.get("hostapi") == wasapi_idx:
                    if global_out.get("max_input_channels", 0) > 0:
                        return global_out
            except Exception as e:
                logger.debug("[AUDIO] Exception suppressed: %s", e)
                
        except Exception as e:
            logger.debug("[AUDIO] Exception suppressed: %s", e)
        
        return None
    
    def _find_any_input_device(self) -> Optional[dict]:
        """Find any usable input device."""
        try:
            devices = self._sd.query_devices()
            candidates = []
            
            for i, dev in enumerate(devices):
                if dev.get("max_input_channels", 0) > 0:
                    # Prefer devices with loopback-like names
                    name = dev.get("name", "").lower()
                    priority = 0
                    if "loopback" in name or "stereo mix" in name or "what u hear" in name:
                        priority = 2
                    elif "output" in name:
                        priority = 1
                    candidates.append((priority, i, dev))
            
            if candidates:
                candidates.sort(key=lambda x: -x[0])
                return candidates[0][2]
        except Exception as e:
            logger.debug("[AUDIO] Exception suppressed: %s", e)
        
        return None
    
    def start(self, callback: Callable[[Any], None]) -> bool:
        self._check_native_release_failure()
        if self._running:
            return True
        started = self._start_stream(callback)
        if not started:
            self._note_capture_failed()
        return started

    def _start_stream(self, callback: Callable[[Any], None]) -> bool:
        # Import numpy
        try:
            import numpy as np
            self._np = np
        except ImportError:
            logger.debug("[AUDIO] numpy not available")
            return False
        
        # Import sounddevice
        try:
            import sounddevice as sd
            self._sd = sd
        except ImportError:
            logger.debug("[AUDIO] sounddevice not available")
            return False
        
        # Try WASAPI loopback first
        device = self._find_wasapi_loopback_device()
        if device is None:
            device = self._find_any_input_device()
        
        if device is None:
            logger.debug("[AUDIO] No suitable input device found")
            return False
        
        # Get device parameters
        try:
            self._channels = int(device["max_input_channels"])
            rate = int(device["default_samplerate"])
            if self._channels <= 0 or rate <= 0:
                raise ValueError("native capture channels and sample rate must be positive")
        except Exception:
            logger.exception("[AUDIO] Invalid selected sounddevice metadata; capture start rejected")
            return False
        
        # Create callback wrapper
        self._callback = callback  # Store for restart
        convert = self._to_analysis_rate(rate, callback)

        def stream_callback(indata, frames, time_info, status):
            try:
                if (
                    indata.ndim != 2 or indata.dtype != self._np.float32
                    or frames <= 0 or indata.shape != (frames, self._channels)
                ):
                    raise ValueError("native float32 PCM packet does not match resolved frame/channel shape")
                # Channel selection/mixing belongs to the shared audio worker.
                if convert is None:
                    callback(indata)
                else:
                    convert(indata, lost=status and status.input_overflow)
                self._note_capture_callback()
                self._note_native_callback_recovered()
            except Exception:
                if convert is not None:
                    convert.begin_anew()  # a packet is missing
                self._report_native_callback_failure()
        
        # Open stream
        try:
            self._note_capture_starting()
            device_idx = device.get("index") if isinstance(device, dict) else None
            self._stream = self._sd.InputStream(
                device=device_idx,
                channels=self._channels,
                samplerate=rate,
                blocksize=self._config.block_size if convert is None else 0,
                dtype="float32",
                callback=stream_callback,
            )
            self._stream.start()
            self._running = True
            if self._last_callback_ts <= 0.0:
                self._note_capture_starting()
            self._negotiated_block_size = int(self._config.block_size or 0)
            logger.info(
                "[AUDIO] sounddevice started (device=%s, negotiated_block=%d, preferred=%d, rate=%dHz, channels=%d)",
                device.get("name", "<unknown>") if isinstance(device, dict) else "<default>",
                self._negotiated_block_size,
                self._config.block_size,
                rate,
                self._channels,
            )
            return True
        except Exception:
            logger.exception("[AUDIO] sounddevice stream open failed")
            self.stop()
            return False
    
    def stop(self) -> None:
        self._running = False
        self._check_native_release_failure()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                self._report_native_release_failure("stream close")
                raise
            self._stream = None
        self._negotiated_block_size = 0
        self._note_capture_stopped()
    
    def is_running(self) -> bool:
        return self._running
    
    @property
    def sample_rate(self) -> int:
        return self._sample_rate
    
    @property
    def channels(self) -> int:
        return self._channels

    def restart(self) -> bool:
        """Restart the capture stream."""
        self.stop()
        if self._callback is not None:
            return self.start(self._callback)
        return False


def create_audio_capture(config: AudioCaptureConfig = None) -> Optional[AudioCaptureBackend]:
    """Create the best available audio capture backend.

    Windows owns the PyAudioWPatch WASAPI loopback path.  Other platforms use
    the sounddevice implementation selected by their platform boundary.
    
    Args:
        config: Optional capture configuration
        
    Returns:
        AudioCaptureBackend instance or None if no backend available
    """
    if platform.system().lower().startswith("win"):
        backend = PyAudioWPatchBackend(config)
        # We don't start here - just return the backend
        return backend

    if sys.platform.startswith("linux"):
        # The default sink's monitor (what is playing), never PortAudio's microphone.
        from utils.audio_capture_pulse import create_pulse_monitor_backend

        return create_pulse_monitor_backend(config)

    return SounddeviceBackend(config)
