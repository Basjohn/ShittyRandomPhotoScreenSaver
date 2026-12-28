"""What only checks and tools ask of the core stands in files of its own (``*_harness.*``), and the product's sources do
without it: ``core_source()`` reads both halves as one text, so no test over a source would notice the product leaning on
the other half."""
from __future__ import annotations

import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "native" / "core" / "src"
#: Members of the product's own classes that only checks call: their bodies stand with the checks.
MEMBERS_OF_THE_CHECKS = {
    *(f"FrameDriver::{name}" for name in ("applyProbeChange", "readbackPending", "requestReadback", "setLoad", "setProbe",
                                          "takeProbeResult")),
    *(f"Host::{name}" for name in ("requestReadback", "setLoad", "setProbe", "takeProbeResult")),
}
#: The product's sources that include a harness header, beside the switches (``harness_switches.h``, asked where they act).
INCLUDES = {("frame_driver.h", "load_pass_harness.h"), ("frame_driver.h", "probe_pass_harness.h"),
            ("host_adapter.cpp", "vulkan_harness.h"), ("vulkan_context.cpp", "vulkan_harness.h"),
            ("module.cpp", "module_harness.h")}


def _sources() -> dict[str, str]:
    """The core's sources without their comments and their unnamed namespaces."""
    found = {}
    for path in (*SRC.glob("*.h"), *SRC.glob("*.cpp")):
        text = re.sub(r"//[^\n]*|/\*.*?\*/", "", path.read_text(encoding="utf-8").replace("\r\n", "\n"), flags=re.S)
        found[path.name] = re.sub(r"^namespace \{\n.*?^\}", "", text, flags=re.S | re.M)
    return found


def leaning_on_the_checks(sources: dict[str, str]) -> set[str]:
    """What a harness source defines and a product's header declares."""
    heads = "\n".join(text for name, text in sources.items() if name.endswith(".h") and "harness" not in name)
    found = set()
    for file, text in sources.items():
        if "harness" not in file or not file.endswith(".cpp"):
            continue
        for name in re.findall(r"^(?!static\b|using\b|#|\s)[\w:<>,&* ]*?\b((?:\w+::)*~?\w+)\([^;{}]*\)[^;{}]*\{", text, re.M):
            *owner, last = name.split("::")
            declared = (rf"^(?:struct|class) {owner[-1]}\b[^;]*$" if owner else rf"^(?!\s|return)[\w:<>,&* ]*?[\s&*]{last}\(")
            if re.search(declared, heads, re.M):
                found.add(name)
    return found


def test_the_products_sources_do_without_the_checks_half():
    sources = _sources()
    assert leaning_on_the_checks(sources) == MEMBERS_OF_THE_CHECKS
    # The control: a function of the product's, moved over to the checks' file, is told.
    moved = next(re.search(r"^QString pipelineCacheDirectory\(\)\n\{.*?^\}\n", text, re.S | re.M)
                 for name, text in sources.items() if name == "pipeline_cache.cpp")
    broken = {**sources, "pipeline_cache.cpp": sources["pipeline_cache.cpp"].replace(moved.group(), ""),
              "pipeline_cache_harness.cpp": sources["pipeline_cache_harness.cpp"] + moved.group()}
    assert leaning_on_the_checks(broken) - MEMBERS_OF_THE_CHECKS == {"pipelineCacheDirectory"}


def test_a_harness_header_is_included_only_where_it_is_known():
    found = {(name, header) for name, text in _sources().items() if "harness" not in name
             for header in re.findall(r'^#include "(\w*harness\w*\.h)"', text, re.M)}
    assert {pair for pair in found if pair[1] != "harness_switches.h"} == INCLUDES
