"""Child process for ``tests/test_worker_parent_death.py`` (not collected: no ``test_`` prefix).

A small supervised parent, as the saver is one: a real ``ProcessSupervisor`` starts every worker role (IMAGE,
IMAGE_PREFETCH, VISUALIZER; no configure, so no capture and no GPU) and a ``FeedParseProcess`` spawns its pool child by
parsing one tiny document. The probe then writes every child PID to the state file and blocks until the test kills it.

usage: python tests/_supervised_parent_probe.py <state_file> <watched|unwatched>

``unwatched`` is the negative control: each child runs with the parent watch disabled in that child only (the
supervisor roles through wrapper factories that make ``parent_sentinel`` answer None; the pool child through a no-op
initializer), so nothing tells it its parent died.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

_RSS = (b'<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>'
        b'<item><title>a</title><link>https://example.invalid/a</link></item></channel></rss>')


def _disable_watch() -> None:
    import core.process.parent_watch as parent_watch

    parent_watch.parent_sentinel = lambda: None


def _no_watch() -> None:
    """The pool initializer of the negative control."""


def _unwatched_image(request_queue, response_queue) -> None:
    from core.process.workers.image_worker import image_worker_main

    _disable_watch()
    image_worker_main(request_queue, response_queue)


def _unwatched_prefetch(request_queue, response_queue) -> None:
    from core.process.workers.image_worker import speculative_image_worker_main

    _disable_watch()
    speculative_image_worker_main(request_queue, response_queue)


def _unwatched_visualizer(request_queue, response_queue) -> None:
    from core.visualizer_engine.engine_worker import visualizer_worker_main

    _disable_watch()
    visualizer_worker_main(request_queue, response_queue)


def main() -> int:
    import psutil

    from core.feeds import process_parser
    from core.process.supervisor import ProcessSupervisor
    from core.process.types import WorkerType

    state_file, variant = Path(sys.argv[1]), sys.argv[2]
    if variant == "unwatched":
        factories = {WorkerType.IMAGE: _unwatched_image, WorkerType.IMAGE_PREFETCH: _unwatched_prefetch,
                     WorkerType.VISUALIZER: _unwatched_visualizer}
        process_parser.exit_with_parent = _no_watch
    else:
        from core.process.workers.image_worker import image_worker_main, speculative_image_worker_main
        from core.visualizer_engine.engine_worker import visualizer_worker_main

        factories = {WorkerType.IMAGE: image_worker_main, WorkerType.IMAGE_PREFETCH: speculative_image_worker_main,
                     WorkerType.VISUALIZER: visualizer_worker_main}

    supervisor = ProcessSupervisor()
    started = {}
    for role, factory in factories.items():
        supervisor.register_worker_factory(role, factory)
        started[role.value] = supervisor.start(role)
    parser = process_parser.FeedParseProcess()
    document = parser.parse(_RSS, source_url="https://example.invalid/feed", max_items=1)

    children = [child.pid for child in psutil.Process().children(recursive=True)]
    staging = state_file.with_suffix(".tmp")
    staging.write_text(json.dumps({"started": started, "parsed": len(document.items), "children": children}),
                       encoding="utf-8")
    os.replace(staging, state_file)
    threading.Event().wait()   # until the test kills this process
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
