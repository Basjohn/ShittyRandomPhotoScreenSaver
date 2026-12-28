"""What the Visualizers page (``ui/tabs/visualizers_tab.py``) shows of the stored section and what it stores of its
controls: the load, the save, and the mode bodies that are built when they are first shown."""
from __future__ import annotations

from typing import TYPE_CHECKING

from core.logging.logger import get_logger
from core.settings.visualizer_mode_settings import iter_mode_settings
from core.settings.visualizer_presets import (
    apply_preset_to_config,
    resolve_preset_index_from_mapping,
)
from ui.tabs.media.bubble_settings_binding import (
    collect_bubble_mode_settings,
    load_bubble_mode_settings,
)
from ui.tabs.media.spec_mode_builder import (
    build_studio_owned_mode_ui, collect_spec_mode_settings, load_spec_mode_settings,
)
from ui.tabs.media.visualizer_mode_binding import (
    collect_visualizer_family_values,
    collect_visualizer_mode_selection,
    collect_visualizer_preset_indices,
    load_visualizer_family_values,
    load_visualizer_preset_indices,
    load_visualizer_mode_selection,
)

if TYPE_CHECKING:
    from ui.tabs.visualizer_settings_context import VisualizerSettingsContextMixin

logger = get_logger(__name__)


def _update_visualizers_enabled_visibility(tab) -> None:
    """Enable Visualizer off hides what is about the Visualizer: all below its line, and When Nothing Plays on it."""
    enabled = getattr(tab, 'vis_enabled_checkbox', None) and tab.vis_enabled_checkbox.isChecked()
    for gated in (getattr(tab, '_visualizers_controls_container', None), getattr(tab, '_nothing_plays_row', None)):
        if gated is not None:
            gated.setVisible(bool(enabled))


# ---------------------------------------------------------------------------
# Lazy Visualizer Settings-body construction
# ---------------------------------------------------------------------------
#
# Mode bodies are constructed on demand by VisualizerModeBodyHost. Shared stable
# Custom accessories are owned by VisualizersTab and physically parked outside
# retireable bodies between selections. No mode has an eager-construction
# exception.

_VIS_MODE_CONTAINER_ATTR = {spec.mode_id: f'_{spec.prefix}_settings_container' for spec in iter_mode_settings()}


def visualizer_page_config(mode_id: str, section) -> dict:
    """What ``mode_id``'s own page shows of ``section``: the mode's selected preset laid over it. The one owner of that
    overlay for the pages: under a curated preset the stored values are not the shown ones, and Move To Custom keeps
    what the page shows."""
    return apply_preset_to_config(mode_id, resolve_preset_index_from_mapping(mode_id, section), section)


def _hydrate_visualizer_mode_body(tab, mode_id: str, config) -> None:
    """Hydrate exactly one mode body from the canonical config, with its own mode's preset over it
    (``visualizer_page_config``): the section it is given may show another mode.

    Called ONCE at construction (never on reselection of a cached body), so
    unsaved in-session edits are never overwritten, and for each built body by a
    reload. Uses the canonical per-mode loaders and arguments, so construction
    remains behavior-neutral.
    """
    from core.settings.visualizer_mode_registry import get_preset_slider_attr

    cfg = visualizer_page_config(mode_id, config or {})

    if mode_id == "bubble":
        load_bubble_mode_settings(tab, cfg)        # Bubble's versioned gradient-direction input migration
    else:
        load_spec_mode_settings(tab, mode_id, cfg)

    slider = getattr(tab, get_preset_slider_attr(mode_id), None)
    if slider is not None:
        slider.set_preset_index(resolve_preset_index_from_mapping(mode_id, cfg))


def _install_visualizer_body_host(tab, controls_layout, *, retire_body=None) -> None:
    """Create the lazy-body host + production factory on the tab.

    All registered modes are lazy — none is pre-built or adopted. The factory builds a mode's controls into ``controls_layout`` and
    hydrates it once from ``tab._vis_loaded_config``; it returns the mode's real
    settings container. The container is a hard contract: if the builder fails to
    create it the factory raises rather than returning a placeholder, so the host
    never caches a failed construction as success.
    """
    from core.settings.visualizer_mode_body_host import VisualizerModeBodyHost
    from core.settings.visualizer_mode_registry import (
        build_visualizer_mode_activation,
        resolve_effective_enabled_modes,
    )

    def _factory(mode_id):
        container_attr = _VIS_MODE_CONTAINER_ATTR.get(mode_id, "")
        container = None
        try:
            build_studio_owned_mode_ui(tab, controls_layout, mode_id)
            container = getattr(tab, container_attr, None) if container_attr else None
            if container is None:
                # Contract violation: the builder ran but did not create the mode's
                # settings container. Fail loudly (and hydrate nothing) rather than
                # returning a placeholder the host would cache as a real body.
                raise RuntimeError(
                    f"Visualizer mode {mode_id!r} builder did not create its settings "
                    f"container attribute {container_attr!r}"
                )
            _hydrate_visualizer_mode_body(
                tab, mode_id, getattr(tab, "_vis_loaded_config", None)
            )
            return container
        except Exception:
            # Body construction is transactional. Builders add their container to
            # the live layout before hydration, so any exception after that point
            # used to strand a partial body in Settings. Retrying then appended a
            # second/third copy (preset row + bogus Advanced section). Tear the
            # failed body down before propagating the original error. Persisted
            # settings remain untouched and the host still does not cache failure.
            failed = container
            if failed is None and container_attr:
                failed = getattr(tab, container_attr, None)
            if failed is not None:
                try:
                    if retire_body is not None:
                        retire_body(mode_id, failed)
                    else:
                        failed.hide()
                        controls_layout.removeWidget(failed)
                        failed.deleteLater()
                except Exception:
                    logger.debug(
                        "[VIS_SETTINGS] Failed to clean partial mode body mode=%s",
                        mode_id,
                        exc_info=True,
                    )
            raise

    # The one leaf (a read of the whole widgets root copies all of it; plan 13.2t).
    mode_activation = (
        tab._settings.get("widgets.spotify_visualizer.mode_activation") if hasattr(tab, "_settings") else None
    )
    # Validate/normalize at the canonical registry seam before the lazy host owns
    # the derived enabled-id view.
    resolve_effective_enabled_modes(mode_activation)
    tab._vis_body_host = VisualizerModeBodyHost(
        body_factory=_factory,
        retire_body=retire_body,
        mode_activation=mode_activation,
    )


def ensure_visualizer_mode_body(tab, mode_id: str) -> None:
    """Construct + hydrate a lazy mode body on first selection (idempotent).

    All registered modes are lazy. No-op before the section has loaded
    (``_vis_loaded_config`` unset — the hydration source is not yet available),
    so build-time visibility passes never construct an un-hydratable body.
    """
    mode = str(mode_id or "").strip().lower()
    if getattr(tab, "_vis_loaded_config", None) is None:
        return
    host = getattr(tab, "_vis_body_host", None)
    if host is None:
        return
    if mode in host.enabled_modes:
        # No swallow: a construction/hydration failure must stay visible and
        # actionable. The host only caches on a successful factory return, so a
        # raised body is never recorded as constructed.
        host.ensure(mode)


def load_visualizer_settings(
    tab: "VisualizerSettingsContextMixin",
    widgets: dict | None,
    *,
    construct_active_body: bool = False,
) -> None:
    """Load Spotify visualizer settings from the widgets config dict."""

    widgets = widgets or {}
    raw_spotify_vis_config = (
        widgets.get('spotify_visualizer', {}) if isinstance(widgets, dict) else {}
    )
    spotify_vis_config = (
        dict(raw_spotify_vis_config)
        if isinstance(raw_spotify_vis_config, dict)
        else {}
    )
    # V7: resolve stale/disabled persisted modes before any preset/body hydration.
    # The persisted mapping remains the authority; this only resolves the
    # effective Settings presentation state and keeps the mode/enable set coherent.
    from core.settings.visualizer_mode_registry import resolve_effective_visualizer_section

    (
        spotify_vis_config,
        _mode_substituted,
        _requested_mode,
        _effective_mode,
    ) = resolve_effective_visualizer_section(spotify_vis_config)
    # The resolver already owns canonical default/substitution semantics; do not
    # invent a second Settings-side mode fallback here.
    active_vis_mode = str(_effective_mode).strip().lower()
    # Runtime applies curated presets before constructing the visualizer.  The
    # Settings controls must display that same authoritative state; otherwise
    # Move To Custom snapshots stale underlying values that were never active
    # in runtime (observed in the 2026-08-08 main_dashboard evidence).
    stored_section = spotify_vis_config
    spotify_vis_config = visualizer_page_config(active_vis_mode, stored_section)
    if spotify_vis_config != stored_section:
        logger.debug(
            "[VIS_PRESETS] Settings load applied runtime-authoritative preset "
            "mode=%s index=%d",
            active_vis_mode,
            resolve_preset_index_from_mapping(active_vis_mode, stored_section),
        )
    # Canonical hydration source for lazy mode bodies constructed on first select.
    # Stashed before mode selection so the construct-on-select path below
    # can hydrate a freshly-built body from exactly this resolved config.
    tab._vis_loaded_config = spotify_vis_config
    tab.vis_enabled_checkbox.setChecked(
        tab._config_bool('spotify_visualizer', spotify_vis_config, 'enabled')
    )

    # Context-owned mode selection (V7 pills are presentation only).
    load_visualizer_mode_selection(tab, spotify_vis_config)

    # No mode loader runs eagerly here (V6a): an *unbuilt* mode is built +
    # hydrated once on first selection through the lazy body factory, so it runs
    # no loader and requires no QWidget. But this is a FULL reload, so every mode
    # whose body is already built is re-hydrated from the new config (an explicit
    # reload intentionally replaces in-session UI state), each with its own
    # preset, not the shown mode's. Ordinary mode
    # *reselection* goes through the cached-body path and never re-hydrates, so
    # unsaved edits survive a plain switch. The shared Bar Appearance and Rainbow
    # families live in the page's value cache (loaded below), never in a widget.
    _vis_host = getattr(tab, "_vis_body_host", None)
    if _vis_host is not None:
        for _built_mode in _vis_host.constructed_modes():
            _hydrate_visualizer_mode_body(tab, _built_mode, stored_section)

    # V7 lands on SETUP and constructs *zero* mode bodies until a mode pill is
    # explicitly selected. Focused callers may opt into active-body admission,
    # but descriptor/full-reload paths remain dormant by default.
    if construct_active_body:
        tab._update_vis_mode_sections()

    # Preset selection is needed before Custom-only accessory visibility is
    # resolved (Rainbow / stable Spectrum bar appearance).
    load_visualizer_preset_indices(tab, spotify_vis_config)
    load_visualizer_family_values(tab, spotify_vis_config)

    _update_visualizers_enabled_visibility(tab)


def save_visualizer_settings(tab: "VisualizerSettingsContextMixin") -> dict:
    """What the Visualizers page's controls hold, as section entries. ``mode`` is not one of them: the page shows a
    mode, and the chosen Visualizer is the store's (``VisualizersTab.choose_shown_visualizer``); the shared Rainbow keys
    follow that one, so the normaliser derives them."""
    current_mode = collect_visualizer_mode_selection(tab)
    spotify_vis_config = {
        'enabled': tab.vis_enabled_checkbox.isChecked(),
    }

    _host = getattr(tab, '_vis_body_host', None)
    if _host is not None:
        from core.settings.visualizer_mode_registry import build_visualizer_mode_activation
        spotify_vis_config['mode_activation'] = build_visualizer_mode_activation(
            _host.enabled_modes
        )

    collect_visualizer_family_values(tab, spotify_vis_config, current_mode)
    # Option A: only collect settings for the CURRENT visualizer mode to prevent
    # cross-mode pollution. Under lazy bodies the current mode may be unbuilt
    # while SETUP is active; collecting an unbuilt mode would require QWidgets that do not
    # exist. Skip it — the mode's persisted state stays authoritative via the
    # save merge, never synthesized here.
    _cur_mode = current_mode
    _cur_mode_built = hasattr(tab, _VIS_MODE_CONTAINER_ATTR.get(_cur_mode, ''))
    if _cur_mode_built:
        if _cur_mode == 'bubble':
            spotify_vis_config.update(collect_bubble_mode_settings(tab))
        else:
            spotify_vis_config.update(collect_spec_mode_settings(tab, _cur_mode))

    collect_visualizer_preset_indices(tab, spotify_vis_config)

    return spotify_vis_config
