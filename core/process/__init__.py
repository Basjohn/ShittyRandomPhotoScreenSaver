"""
Process isolation module for SRPSS v2.0.

Provides multiprocessing infrastructure for offloading heavy work:
- ImageWorker: decode/prescale with shared-memory output

All workers communicate via queues with immutable messages.
No Qt objects cross process boundaries.

``ProcessSupervisor`` is resolved on first use: a worker child or the FEEDS parser child that imports only
``core.process.types`` or ``core.process.parent_watch`` never loads the supervisor (about 150 ms of imports).
"""
from .types import (
    WorkerType,
    WorkerState,
    MessageType,
    WorkerMessage,
    WorkerResponse,
    SharedMemoryHeader,
    RGBAHeader,
    HealthStatus,
)

__all__ = [
    "WorkerType",
    "WorkerState", 
    "MessageType",
    "WorkerMessage",
    "WorkerResponse",
    "SharedMemoryHeader",
    "RGBAHeader",
    "HealthStatus",
    "ProcessSupervisor",
]


def __getattr__(name: str):
    if name == "ProcessSupervisor":
        from .supervisor import ProcessSupervisor

        return ProcessSupervisor
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
