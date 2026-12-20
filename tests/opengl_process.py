"""The test files whose subject is the OpenGL fallback: they run only in an OpenGL process.

Vulkan is the product's default and the suite's (``tests/conftest.py`` names no backend). Qt fixes a process's Qt
Quick backend once, so the files below, which need Qt Quick on OpenGL itself, run in their own processes:
``tests/run_chunked.py`` groups them into batches of their own and passes the product's switch
``--graphics-backend=opengl``; ``conftest.py`` fails a listed file that reaches any other process. A file belongs here
only when its subject is the fallback (a Python render node or a shader compiled on Qt Quick's GL context, the
OpenGL hidden host's own checks), never because it fails on Vulkan: such a failure is either a stale test (rewritten
to the current contract) or a product finding. A file that makes its own ``QOpenGLContext`` (the Python GL renderers'
tests) runs in any process and is not listed. ``tests/test_opengl_process_files.py`` holds the list to the tree.
"""
from __future__ import annotations

from pathlib import Path

#: File names under ``tests/``, each with the reason its subject is the OpenGL fallback.
OPENGL_PROCESS_FILES: dict[str, str] = {
}


def opengl_process_file(path: Path | str) -> bool:
    """Whether ``path`` is one of the OpenGL fallback's own test files."""
    return Path(path).name in OPENGL_PROCESS_FILES
