"""Whether the audio core that lies here is the one that these sources ask for. It is built on GitHub, so between a change of its
sources and the next build the one on the disk is older, and what only the new one can do waits for it."""
from __future__ import annotations

import sys

import pytest

from core.audio import core_module
from smp.audio import loader


def skip_where_it_is_older(name: str = loader.MODULE_NAME) -> None:
    """Only for that one reason, and it is said. A core that is broken, or newer than the sources, is a failure like any other."""
    folder = core_module.ROOT / loader.FOLDERS[name]
    if not folder.is_dir():
        pytest.skip(f"this checkout has no audio core ({loader.FOLDERS[name]})")
    try:
        core_module.load(name, folder)
    except core_module.AudioCoreUnavailable:
        here = sys.modules[name].runtime_info()["abi"] if name in sys.modules else core_module.EXPECTED_ABI
        if here >= core_module.EXPECTED_ABI:
            raise
        pytest.skip(f"the audio core here is an older one (ABI {here}) and cannot do this yet: it takes a build of these sources "
                    f"(ABI {core_module.EXPECTED_ABI})")
