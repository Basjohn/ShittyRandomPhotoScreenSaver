"""Thin material-delivery adapters. Programs/schemas come from their production owners; resources come from the take."""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace


def _generic(mode):
    path = Path(__file__).resolve().parents[2] / "native/core/python/devcurve_check.py"
    spec = importlib.util.spec_from_file_location(f"_delivery_{mode}", path)
    base = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(base)
    from core.visualizer_engine.native_schema import schema_for_mode
    from rendering.quick.visualizer.native_route import _slot_bytes

    images = set()
    def install(item, entry, dpr, first):
        nonlocal images
        images = program_item(mode, item, entry, first, images)
    base.use_mode(MODE_ID=mode, _schema=lambda: schema_for_mode(mode), SLOT_BYTES=_slot_bytes(mode),
                  program_item=install)
    return base


def program_item(mode, item, entry, first, images=()):
    """The canonical variant's declarations, followed by its actual delivered settings and sizes; no resources made."""
    from rendering.quick.visualizer.native_route import GENERIC_MODE_PROGRAM_VARIANTS

    if first:
        variant = entry["variant"]
        if variant is None:
            raise ValueError(f"{mode} delivery lacks its program variant; regenerate deliveries")
        variant = tuple(variant)
        if mode == "waveform_ribbon":
            from native.core.python.waveform_check import delivered_variant

            variant = delivered_variant(variant)   # a delivery from before the VRS toggle drew at full rate
        if mode == "sphere":
            from rendering.native.sphere_program import front_face

            # Winding is backend dependent, as in the production variant owner. Other choices stay delivered.
            variant = (*variant[:-1], front_face())
        built = GENERIC_MODE_PROGRAM_VARIANTS[mode][1](variant)
        extra = {key: built[key] for key in ("unread", "images", "buffers") if built.get(key)}
        item.program(built["passes"], entry["settings"], targets=built["targets"], streams=built["streams"], **extra)
        images = {image.name for image in built.get("images", ())}
    else:
        item.settings(entry["settings"])
    for name, size in (entry.get("sizes") or {}).items():
        (item.image_size if name in images else item.target_size)(name, tuple(size))
    return images


def generic_harness(mode, source=None):
    """New generic mappings, and Waveform without its settings-derived floor factory or texture-wait frames."""
    from tools import pixel_tolerance as pt

    base = _generic(mode)
    if source is None:
        # No measured all-mode tolerance is admitted by this adapter. Exact diagnostic comparison fails closed.
        base.VULKAN_RULE_B = pt.EXACT
        return SimpleNamespace(base=base, VULKAN_RULE_B=pt.EXACT, control_record=base.control_record,
                               multisampled=lambda variant: bool(variant) and int(variant[0]) > 1), base
    def control(record):
        source.base.CONTROL = base.CONTROL
        return source.control_record(record)
    return SimpleNamespace(base=base, VULKAN_RULE_B=source.VULKAN_RULE_B, control_record=control,
                           peer_frame_mask=getattr(source, "peer_frame_mask", None),
                           configure_from_settings=source.configure_from_settings,
                           multisampled=lambda variant: True), base


class SpectrumScene:
    """Spectrum keeps its own item, compiled schema, program and present_raw/settings placement contract."""

    def __init__(self, source, core, engine, host):
        self.source = source
        self.scene = source.Scene(core, engine, host)
        self.spectrum = self.scene.spectrum
        self.bound = False

    def place(self, entry, dpr, stream):
        card = self.source._card_for_item(dict(entry["card"], dpr=dpr, settings=entry["settings"]))
        self.scene.place(card)
        if not self.bound:
            self.spectrum.bind(stream.name, expect=stream.expect)
            self.bound = True
        return card

    def read(self, card):
        return self.scene.read(card)

    def close(self, app):
        self.scene.close(app)


def spectrum_harness():
    import spectrum_check as source
    from tools import pixel_tolerance as pt

    # The player's alpha belongs to the native item, as on the generic adapter's transparent root.
    source.SCENE_QML = b"""import QtQuick
Item { Item { objectName: "sceneRoot"
    Item { objectName: "contentHost"; x: %d; y: %d; width: 4; height: 4 }
} }
""" % (source.MARGIN, source.MARGIN)
    base = SimpleNamespace(Scene=lambda core, engine, host: SpectrumScene(source, core, engine, host),
                           Stream=source.Stream, MARGIN=source.MARGIN, HOST_PIXELS=source.HOST_PIXELS,
                           VULKAN_RULE_B=pt.EXACT, CONTROL=None, SCENE_QML=None)
    return SimpleNamespace(base=base, VULKAN_RULE_B=pt.EXACT, control_record=lambda record: record), base


def native_item(scene):
    return scene.spectrum if isinstance(scene, SpectrumScene) else scene.mode


def prepare(scene):
    # Spectrum's dedicated source has no generic pipeline warm queue or generic policy setter.
    if not isinstance(scene, SpectrumScene):
        scene.mode.diagnostic_warm_all(True)


def warm_policy(mode):
    return "spectrum_record_v1" if mode == "spectrum" else "diagnostic_warm_all_v2"


def scene_key(card, variant, owner, programs):
    """A real program reinstall resets compute/history even when it reinstalls an identical variant."""
    return float(card["dpr"]), variant, owner, (programs or {}).get(str(owner))


def scene_units_available(mode):
    """Only generic ModeContent emits scene-pass timing scopes; SpectrumContent has only whole-surface timing."""
    return mode != "spectrum"
