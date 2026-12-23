"""N3.6's pipeline cache box: the core's own file for the job thread's QRhi (``native/core/src/pipeline_cache.h``,
``job_service.cpp``'s ``RhiUploadBackend``; Current_Plan.md item 8b, "N3.6 Lifetime").

- On the built module (``release/native_module``; skipped without it, and saying so): ``pipeline_cache_self_test``
  runs the module's own format, file and writers in a temporary directory: the file it writes is accepted and read back
  equal, each refusal differs from the accepted file in its one fact (the controls), and two writer threads replacing
  the file while it is read never give a torn read. Its ``qt_quick`` part names Qt Quick's own file (``qqpc_vulkan``)
  on a fresh ``QQuickGraphicsConfiguration``, the N3.6 defect's fix (Qt skips its automatic file for an SRPSS window's
  flags), against the configuration as Qt makes it.
- Without the module: every hosted Vulkan window names that file (with its negative controls); the job QRhi's load and save read from the source in their decided places (each reading with its
  negative control in the test), and the Python face.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from rendering.native import loader

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "native" / "core"
from tests._native_module import BUILT as MODULE_BUILT, MODULE_DIR, NOT_BUILT  # noqa: E402
BUILT = MODULE_BUILT

needs_module = pytest.mark.skipif(
    not BUILT,
    reason=NOT_BUILT,
)

#: The refusals the self-test makes, each named by the one fact its file or device differs in.
REFUSALS = ("driver_version", "vendor", "device", "cache_uuid", "backend", "abi", "short", "size", "checksum", "magic",
            "format", "sections")


@needs_module
def test_the_core_file_round_trips_refuses_every_mismatch_and_is_never_torn(tmp_path):
    core = loader.load(MODULE_DIR)
    if core.abi < 30:
        pytest.skip(f"the built module is ABI {core.abi}, before N3.6's pipeline cache")
    result = core.pipeline_cache_self_test(tmp_path)
    assert result["accepted"] and result["two_sections_accepted"]
    assert result["refusals"] == {name: name for name in REFUSALS}
    assert all(count == 0 for count in result["refusals_left_sections"].values())   # a refusal hands nothing over
    assert result["absent"]["result"] == "absent"
    assert result["save_committed"] and result["loaded"]["result"] == "accepted" and result["round_trip_equal"]
    assert result["other_device"]["result"] == "rejected: device" and result["other_device_sections"] == 0
    # Over the size limit it is not read, at the limit it is.
    assert result["over_limit"]["result"] == "rejected: over the size limit" and result["over_limit_sections"] == 0
    assert result["at_limit_equal"]
    c = result["concurrency"]
    assert c["torn"] == 0, c["torn_results"]
    assert c["reads"] >= 200 and c["read_a"] + c["read_b"] > 0
    assert c["writer_a_saved"] > 0 and c["writer_b_saved"] > 0
    assert c["final_is_one_writers"] and c["files_left"] == ["srpss_core_vulkan"]   # no temporary file left


@needs_module
def test_qt_quicks_own_file_is_named_on_the_configuration_absent_present_and_unusable(tmp_path):
    """The N3.6 defect (22 Nov, no ``qqpc_vulkan``): Qt skips its automatic file for an SRPSS window's flags, so the core
    names Qt's own file on the window's configuration (``useQtQuickPipelineCacheFile``), GPU-free on a fresh
    ``QQuickGraphicsConfiguration``. The control is the configuration as Qt makes it: nothing named."""
    core = loader.load(MODULE_DIR)
    if core.abi < 30:
        pytest.skip(f"the built module is ABI {core.abi}, before N3.6's pipeline cache")
    result = core.pipeline_cache_self_test(tmp_path)
    assert "qt_quick" in result, "the built module predates the qqpc_vulkan fix: rebuild it"
    q = result["qt_quick"]
    name = q["file_name"]
    assert name == "qqpc_vulkan"                         # Qt's automatic name ("Vulkan" given), the backend in lower case
    # The control: Qt's own configuration names no file, so a window falls back to the automatic cache it skips.
    assert q["control_save"] == "" and q["control_load"] == "" and q["control_automatic"] is True
    # Absent: the directory and an empty file made, then both names set to it.
    assert q["absent"]["result"] == "named" and q["absent"]["save"] == q["absent"]["load"] == q["absent"]["file"]
    assert Path(q["absent"]["file"]).name == name
    assert q["absent_save_is_file"] and q["absent_load_is_file"] and q["absent_file_bytes"] == 0
    # Present: an earlier save's blob is loaded, never truncated.
    assert q["present"]["result"] == "named" and q["present_save_is_file"] and q["present_load_is_file"]
    assert q["present_blob_kept"]
    # Over the size limit Qt starts an empty one; at the limit (above) it stayed.
    assert q["over_limit"]["removed_bytes"] > 0 and q["over_limit_file_bytes"] == 0 and q["over_limit_named"]
    assert "removed_bytes" not in q["present"]
    assert q["other_settings_kept"]                      # the window's debug markers, a hidden host's timestamps
    # Unusable directory: nothing named, Qt left as it was.
    assert q["unusable"]["result"] != "named" and q["unusable_save"] == "" and q["unusable_load"] == ""
    assert q["files_left"] == sorted(["blocked", name])  # no temporary file of a write


# ------------------------------------------------------------------------------------------- the source's places


def _body(source: str, signature: str) -> str:
    start = source.index(signature)
    open_brace = source.index("{", start)
    depth = 0
    for index in range(open_brace, len(source)):
        depth += {"{": 1, "}": -1}.get(source[index], 0)
        if depth == 0:
            return source[open_brace:index + 1]
    raise ValueError(f"{signature} has no closing brace")


def job_qrhi_cache_problems(source: str) -> list[str]:
    """Each QRhi of the service's (the job thread's, the prime threads': one maker) keeps its cache's data (the flag) and
    loads its file right after its creation and before any pipeline; the job thread's saves it in its orderly teardown
    before the QRhi goes, the prime threads' before theirs (``save``, also a gone window's), never after a device loss,
    nor when nothing was compiled (ABI 88)."""
    problems = []
    backend = source[source.index("class RhiUploadBackend final"):]
    set_up = _body(source, "std::unique_ptr<QRhi> createServiceRhi(")
    tear_down = _body(backend, "void tearDown() override")
    if "QRhi::EnablePipelineCacheDataSave" not in set_up:
        problems.append("the job QRhi keeps no pipeline cache data")
    create, load = set_up.find("QRhi::create("), set_up.find("setPipelineCacheData(")
    if load < 0 or load < create:
        problems.append("the file is not loaded into the job QRhi after its creation")
    save = _body(backend, "void save() override")
    write = _body(source, "QJsonObject saveServiceRhiCache(")
    thread = _body(source, "void JobService::primeThreadMain(Primer *primer)")
    if thread.count("!m_backend->deviceLost()") != thread.count("primer->backend->save();") or not (
            0 <= thread.rfind("primer->backend->save();") < thread.find("primer->backend->tearDown();")):
        problems.append("a prime thread's data is not saved before it goes, or after a loss")
    saved, reset = tear_down.find("save();"), tear_down.find("m_rhi.reset();")
    if saved < 0 or reset < 0 or saved > reset:
        problems.append("the job QRhi's data is not saved before it goes")
    lost, data = save.find("if (deviceLost())"), save.find("saveServiceRhiCache(")
    same, written = write.find("if (blob.size() == *fileBytes)"), write.find("savePipelineCache(")
    if lost < 0 or lost > data:
        problems.append("a lost device's cache would be saved")
    if not 0 <= same < written:
        problems.append("the file is written when nothing was compiled")
    if written < 0:
        problems.append("the teardown writes no file")
    return problems


def test_the_job_qrhi_loads_at_creation_and_saves_at_its_orderly_teardown():
    source = (CORE / "src" / "job_service.cpp").read_text(encoding="utf-8")
    assert job_qrhi_cache_problems(source) == []
    # Negative controls: the save after the QRhi went, no loss guard, and a write at every close.
    backend = source[source.index("class RhiUploadBackend final"):]
    tear_down, save = _body(backend, "void tearDown() override"), _body(backend, "void save() override")
    write = _body(source, "QJsonObject saveServiceRhiCache(")
    late = tear_down.replace("            save();\n", "", 1) + "\n            save();\n"
    unguarded = save.replace("if (deviceLost())", "if (false)", 1)
    always = write.replace("blob.size() == *fileBytes", "false", 1)
    for body, broken in ((tear_down, late[:-2] + "}"), (save, unguarded), (write, always)):
        assert broken != body and job_qrhi_cache_problems(source.replace(body, broken)), broken


def qt_quick_cache_wiring_problems(vulkan_context: str, pipeline_cache: str, host_adapter: str) -> list[str]:
    """Every window the core hosts on Vulkan names Qt Quick's own file on its configuration, whatever the validation,
    before the configuration is handed to the window; the helper names both the save and the load file, Qt's name, and
    never truncates an existing file; the window's state reports what was named."""
    problems = []
    apply = _body(vulkan_context, "VulkanDevice::applyTo(QQuickWindow *window) const")
    call = apply.find("useQtQuickPipelineCacheFile(&config, pipelineCacheDirectory()")
    handed = apply.find("window->setGraphicsConfiguration(config);")
    if call < 0:
        problems.append("applyTo names no Qt Quick pipeline cache file")
    if handed < 0 or call > handed:
        problems.append("the named file is not on the configuration the window is given")
    validation = "if (g_instance->validationLoaded)"
    if validation in apply and call >= 0:
        open_brace = apply.index("{", apply.index(validation))
        if open_brace < call < open_brace + len(_body(apply, validation)):
            problems.append("the file is named only with validation")
    if "QJsonObject useQtQuickPipelineCacheFile(" not in pipeline_cache:
        return problems + ["no helper names Qt Quick's file"]
    helper = _body(pipeline_cache, "QJsonObject useQtQuickPipelineCacheFile(")
    for needed, what in (("setPipelineCacheSaveFile(path)", "no save file"), ("setPipelineCacheLoadFile(path)", "no load file"),
                         ("QIODevice::NewOnly", "an existing file may be truncated"), ("mkpath(", "no directory made")):
        if needed not in helper:
            problems.append(what)
    if 'QStringLiteral("qqpc_") + backend.toLower()' not in _body(pipeline_cache, "QString qtQuickPipelineCacheFile("):
        problems.append("not Qt's file name")
    if "record->qtPipelineCache = record->device->applyTo(window);" not in host_adapter or (
            'o.insert(QStringLiteral("qt_pipeline_cache"), m_record->qtPipelineCache);' not in host_adapter):
        problems.append("the window's state does not report the file")
    return problems


def test_every_hosted_vulkan_window_names_qt_quicks_own_file():
    src = CORE / "src"
    vulkan_context, pipeline_cache, host_adapter = (
        (src / name).read_text(encoding="utf-8") for name in ("vulkan_context.cpp", "pipeline_cache.cpp", "host_adapter.cpp"))
    assert qt_quick_cache_wiring_problems(vulkan_context, pipeline_cache, host_adapter) == []
    apply = _body(vulkan_context, "VulkanDevice::applyTo(QQuickWindow *window) const")
    call = "    const QJsonObject pipelineCache = useQtQuickPipelineCacheFile(&config, pipelineCacheDirectory(),\n"
    assert call in apply
    # Negative controls: no call; the call after the configuration was handed over; the call only with validation.
    for broken in (apply.replace("useQtQuickPipelineCacheFile(&config", "QJsonObject(); (void)(&config", 1),
                   apply.replace("    window->setGraphicsConfiguration(config);\n", "", 1).replace(
                       call, "    window->setGraphicsConfiguration(config);\n" + call, 1),
                   apply.replace("        config.setDebugMarkers(true);\n    }\n",
                                 "        config.setDebugMarkers(true);\n", 1).replace(
                       "    window->setGraphicsConfiguration(config);\n", "    }\n    window->setGraphicsConfiguration(config);\n", 1)):
        assert broken != apply
        assert qt_quick_cache_wiring_problems(vulkan_context.replace(apply, broken), pipeline_cache, host_adapter), broken
    helper = _body(pipeline_cache, "QJsonObject useQtQuickPipelineCacheFile(")
    for cut in ("QIODevice::WriteOnly | QIODevice::NewOnly", "config->setPipelineCacheLoadFile(path);"):
        broken = helper.replace(cut, "QIODevice::WriteOnly" if "NewOnly" in cut else "", 1)
        assert broken != helper and qt_quick_cache_wiring_problems(
            vulkan_context, pipeline_cache.replace(helper, broken), host_adapter)


def test_the_file_sits_beside_qt_quicks_own():
    source = (CORE / "src" / "pipeline_cache.cpp").read_text(encoding="utf-8")
    body = _body(source, "QString pipelineCacheDirectory()")
    assert "QStandardPaths::CacheLocation" in body and re.search(
        r'QStringLiteral\("qtpipelinecache-"\) \+ QSysInfo::buildAbi\(\)', body)
    assert 'QStringLiteral("srpss_core_") + backend' in source
    assert "QSaveFile file(path);" in _body(source, "bool savePipelineCache(")


def test_the_job_harness_reads_the_load_and_the_save_from_the_stop_record():
    import sys

    sys.path.insert(0, str(CORE / "python"))
    import job_service_check as jsc

    stop = {"thread_started": True, "pipeline_cache_load": {"result": "absent"},
            "pipeline_cache_save": {"save": "nothing to save: the job QRhi built no pipeline"}}
    close = {"device_teardown": ["job service stopped: " + json.dumps(stop), "vkDeviceWaitIdle: VK_SUCCESS"]}
    records = jsc.pipeline_cache_records(close)
    assert records == [stop] and jsc.pipeline_cache_by_rule(records)
    written = dict(stop, pipeline_cache_save={"saved_bytes": 1234.0})
    assert jsc.pipeline_cache_by_rule([written])
    # Checkpoint audit 11 L3: a commit that lost to another window's reader is a reported skip, not red; so is a lost
    # device's teardown.
    failed = dict(stop, pipeline_cache_save={"save_failed": "Access is denied"})
    assert jsc.pipeline_cache_by_rule([failed])
    assert jsc.pipeline_cache_save_outcome(failed["pipeline_cache_save"]) == "skipped: the commit failed (Access is denied)"
    lost = dict(stop, pipeline_cache_save={"save": "skipped: the device was lost"})
    assert jsc.pipeline_cache_by_rule([lost]) and jsc.pipeline_cache_save_outcome(lost["pipeline_cache_save"]).startswith(
        "skipped")
    assert jsc.pipeline_cache_save_outcome(written["pipeline_cache_save"]) == "saved"
    # Negative controls: no load, no save (nor a reason), two services, none.
    for bad in ({k: v for k, v in stop.items() if k != "pipeline_cache_load"},
                {k: v for k, v in stop.items() if k != "pipeline_cache_save"},
                dict(stop, pipeline_cache_save={"file": "srpss_core_vulkan"})):
        assert not jsc.pipeline_cache_by_rule([bad]), bad
    assert not jsc.pipeline_cache_by_rule([stop, stop]) and not jsc.pipeline_cache_by_rule([])


def test_the_face_passes_the_directory_and_the_self_test_through():
    calls: list = []
    record = lambda name, result: lambda *args: (calls.append((name, args)), result)[1]  # noqa: E731
    module = SimpleNamespace(pipeline_cache_self_test=record("pipeline_cache_self_test", '{"accepted": true}'),
                             pipeline_cache_directory=record("pipeline_cache_directory", "D:/cache"))
    core = loader.NativeCore(module, {"abi": loader.EXPECTED_ABI})
    assert core.pipeline_cache_self_test(Path("D:/t")) == {"accepted": True}
    assert core.pipeline_cache_directory() == "D:/cache" and core.pipeline_cache_directory("") == "D:/cache"
    assert calls == [("pipeline_cache_self_test", (str(Path("D:/t")),)), ("pipeline_cache_directory", ()),
                     ("pipeline_cache_directory", ("",))]
    text = (CORE / "src" / "module.cpp").read_text(encoding="utf-8")
    for name in ("pipeline_cache_self_test", "pipeline_cache_directory"):
        assert f'{{ "{name}", {name}, ' in text, name
