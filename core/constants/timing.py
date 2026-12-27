"""Timing constants for the screensaver.

All timing values are in milliseconds unless otherwise noted.
These constants replace magic numbers throughout the codebase for better
maintainability and easier performance tuning.
"""

# =============================================================================
# Worker Timeouts
# =============================================================================

WORKER_HEARTBEAT_INTERVAL_MS = 3000
"""Interval between worker health check heartbeats."""

# =============================================================================
# Retry and Backoff
# =============================================================================

RETRY_BASE_DELAY_MS = 1000
"""Base delay for exponential backoff on worker restarts."""

RETRY_MAX_DELAY_MS = 30000
"""Maximum backoff delay (30 seconds) before giving up."""

RETRY_MAX_ATTEMPTS = 5
"""Maximum restart attempts before disabling a worker."""

# =============================================================================
# Cache Timing
# =============================================================================

PREFETCH_STAGGER_MS = 100
"""Minimum separation between consecutive speculative source batches (existing UI one-shot owner)."""

FIRST_IMAGE_STAGGER_MS = 200
"""Retain the accepted short startup/first-image stagger without delaying gentle start."""

TRANSITION_STAGGER_MS = 400
"""Ordinary multi-display transition start separation; secondary run duration compensates."""

# =============================================================================
# Thread and Process Management
# =============================================================================

PROCESS_TERMINATE_TIMEOUT_S = 1.0
"""Timeout after terminate() before kill()."""

# =============================================================================
# Export all constants
# =============================================================================

__all__ = [
    # Worker timeouts
    "WORKER_HEARTBEAT_INTERVAL_MS",
    # Retry/backoff
    "RETRY_BASE_DELAY_MS",
    "RETRY_MAX_DELAY_MS",
    "RETRY_MAX_ATTEMPTS",
    # Cache timing
    "PREFETCH_STAGGER_MS",
    "TRANSITION_STAGGER_MS",
    # Thread/process management
    "PROCESS_TERMINATE_TIMEOUT_S",
]
