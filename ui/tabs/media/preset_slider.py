"""Reusable preset slider for per-visualizer-mode presets.

Provides a compact slider spanning however many named presets a mode
exposes plus the trailing Custom slot. When Custom is selected, emits a
signal so the parent can show the Advanced settings container.

Usage:
    slider = VisualizerPresetSlider("spectrum")
    slider.preset_changed.connect(on_preset_changed)
    slider.set_advanced_container(my_settings_widget)
"""
from __future__ import annotations

import re
import weakref
from pathlib import Path
from typing import Optional, TYPE_CHECKING

from PySide6.QtWidgets import (
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QSlider,
    QSizePolicy,
    QFileDialog,
    QCheckBox,
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPalette
from ui.tabs.shared_styles import (
    NoWheelSlider,
    add_section_label,
    apply_section_heading_style,
    bind_shared_styles,
    FORM_LABEL_HEIGHT,
)

from core.logging.logger import get_logger
from core.settings.visualizer_drawable import preset_unmet_reason, step_preset_index
from core.settings.visualizer_presets import (
    check_presets_on_disk,
    get_active_preset_index,
    get_custom_preset_index,
    get_preset_count,
    get_preset_file_path,
    get_preset_names,
    get_next_visualizer_preset_ordinal,
    get_visualizer_presets_dir,
    reload_presets,
)
from core.settings.disk_owner import run_file_action
from ui.settings_outside_effects import with_outside_effect_note
from ui.styled_popup import StyledPopup

if TYPE_CHECKING:
    pass

logger = get_logger(__name__)

SAVE_PRESET_AS_TIP = with_outside_effect_note("Save the current Custom settings as a curated preset JSON file.")


class _PresetNotchBar(QWidget):
    """Lightweight notch renderer that mirrors the preset slider span."""

    _H_MARGIN = 14

    def __init__(self, notch_count: int, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._notch_count = max(0, notch_count)
        self._dimmed: frozenset[int] = frozenset()
        self.setFixedHeight(10)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setSizePolicy(policy)

    def set_notch_count(self, count: int) -> None:
        if count != self._notch_count:
            self._notch_count = max(0, count)
            self.update()

    def set_dimmed(self, notches: frozenset[int]) -> None:
        """The presets this run cannot draw: their notches are drawn faint."""
        if notches != self._dimmed:
            self._dimmed = notches
            self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        if self._notch_count <= 1:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        palette = self.palette()
        color = palette.color(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text)
        pen = QPen(color)
        pen.setWidth(2)
        faint = QPen(pen)
        faint_color = QColor(color)
        faint_color.setAlphaF(color.alphaF() * 0.35)
        faint.setColor(faint_color)
        total_width = max(1, self.width() - 1)
        height = self.height()
        span = self._notch_count - 1
        usable = max(0, total_width - 2 * self._H_MARGIN)
        for i in range(self._notch_count):
            if span <= 0:
                x = self._H_MARGIN
            else:
                x = self._H_MARGIN + round((i / span) * usable)
            painter.setPen(faint if i in self._dimmed else pen)
            painter.drawLine(x, 0, x, height)
        painter.end()


class VisualizerPresetSlider(QWidget):
    """Compact preset slider for a single visualizer mode.

    Signals:
        preset_changed(int): emitted when the user moves the slider.
            Indices 0..N-1 are authored presets; N is trailing Custom.
        advanced_toggled(bool): emitted when Advanced (Custom) is
            selected (True) or deselected (False).
    """

    preset_changed = Signal(int)
    advanced_toggled = Signal(bool)
    # The catalogue's disk owner reloaded this mode (its thread; delivered queued to the GUI thread).
    _catalogue_reloaded = Signal()

    def __init__(self, mode: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._mode = mode
        self._advanced_container: Optional[QWidget] = None
        self._technical_container: Optional[QWidget] = None
        self._preset_names = get_preset_names(mode)
        self._preset_count = get_preset_count(mode)
        self._custom_index = get_custom_preset_index(mode)

        self._build_ui()
        # The page shows the presets on disk (1C.1) without reading the disk on the GUI thread (proposal 8): it opens
        # on the catalogue loaded, and the catalogue's disk owner compares the folder with it and, when an install or
        # another process changed it, reloads it and this slider shows the new one.
        self._catalogue_reloaded.connect(self._show_reloaded_catalogue)
        check_presets_on_disk(mode, on_reloaded=_reloaded_notice(weakref.ref(self)))

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(2)

        # Single row: "Preset:" label | preset name | slider | Open Studio | Custom action
        row = QHBoxLayout()
        row.setSpacing(6)
        row.setContentsMargins(0, 0, 0, 0)
        row.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        add_section_label(row, "Preset:", 54)

        self._value_label = QLabel(self._preset_names[0])
        self._value_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self._value_label.setMinimumWidth(140)
        apply_section_heading_style(self._value_label)
        self._value_label.setMinimumHeight(FORM_LABEL_HEIGHT)
        row.addWidget(self._value_label)

        slider_column = QVBoxLayout()
        slider_column.setSpacing(2)
        slider_column.setContentsMargins(0, 3, 0, 0)

        self._slider = NoWheelSlider(Qt.Orientation.Horizontal)
        self._slider.setObjectName("presetModeSlider")
        self._slider.setMinimum(0)
        self._slider.setMaximum(self._preset_count - 1)
        self._slider.setValue(0)
        self._slider.setTickPosition(QSlider.TickPosition.TicksBelow)
        self._slider.setTickInterval(1)
        self._slider.setPageStep(1)
        self._slider.setSingleStep(1)
        self._slider.setMinimumHeight(FORM_LABEL_HEIGHT)
        self._last_index = 0
        self._slider.valueChanged.connect(self._on_slider_changed)
        slider_column.addWidget(self._slider)

        self._notch_bar = _PresetNotchBar(self._preset_count)
        self._read_unavailable()
        slider_column.addWidget(self._notch_bar)
        row.addLayout(slider_column, 1)
        self._show_name(0)

        from ui.widgets.outlined_button import OutlinedButton
        self._row = row
        self._studio_launcher: Optional[QWidget] = None
        # Every visualizer edits (and saves into) its presets in its Studio; the launcher goes
        # here (set_studio_launcher), before the Custom action.

        self._custom_action_btn = OutlinedButton("Move To Custom", role="secondary")
        self._custom_action_btn.setFixedWidth(140)
        self._custom_action_btn.clicked.connect(self._on_custom_action_clicked)
        row.addWidget(self._custom_action_btn)

        layout.addLayout(row)
        self._include_starting_view = None
        from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
        if get_visualizer_mode_descriptor(self._mode).scene_transform_settings:
            self._include_starting_view = QCheckBox("Include Camera View When Saving", self)
            self._include_starting_view.setProperty("circleIndicator", True)
            self._include_starting_view.setChecked(True)
            self._include_starting_view.setToolTip(
                "Save the settled orbit, zoom and pan as this preset's starting view. "
                "Camera adjustments remain live settings; they never rewrite a preset automatically.")
            self._include_starting_view.hide()
            layout.addWidget(self._include_starting_view)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_studio_launcher(self, button: QWidget) -> None:
        """Place the mode's Studio launcher in the preset row, before the Custom action, so it is
        offered on every preset slot (the Studio opens on the slot shown)."""
        if self._studio_launcher is not None:
            raise RuntimeError(f"{self._mode} already has a Studio launcher")
        self._studio_launcher = button
        button.setFixedWidth(self._custom_action_btn.width())       # one button size across the row
        self._row.insertWidget(self._row.indexOf(self._custom_action_btn), button)

    def set_advanced_container(self, container: QWidget) -> None:
        """Register the widget that should show/hide based on preset."""
        self._advanced_container = container
        self._update_advanced_visibility()

    def set_technical_container(self, container: QWidget) -> None:
        """Register the Technical group widget for auto-hide on non-Custom presets."""
        self._technical_container = container
        container.setVisible(self._slider.value() == self._custom_index)

    def set_preset_index(self, index: int) -> None:
        """Programmatically set the slider to slot ``index`` of the mode's current catalogue, without triggering save.
        A reload its notice has not brought here yet is shown first, so slot and names are always one list's."""
        if get_preset_names(self._mode) != self._preset_names:
            self.refresh_preset_catalog(index, reload=False)
        idx = max(0, min(self._preset_count - 1, index))
        self._slider.blockSignals(True)
        self._slider.setValue(idx)
        self._slider.blockSignals(False)
        self._show_name(idx)
        self._update_advanced_visibility()
        self.advanced_toggled.emit(idx == self._custom_index)

    def preset_index(self) -> int:
        return self._slider.value()

    def preset_names(self) -> list[str]:
        """The list the slider shows, which ``preset_index`` is a slot of (a reload on disk reaches it a moment
        later than the catalogue, and a choice is stored by the name it was made under)."""
        return list(self._preset_names)

    @property
    def mode(self) -> str:
        return self._mode

    def custom_index(self) -> int:
        return self._custom_index

    def cycle_next(self) -> None:
        """Advance to the next preset slot (wraps at Custom)."""
        self._cycle_by(1)

    def cycle_previous(self) -> None:
        """Move to the previous preset slot (wraps to last slot)."""
        self._cycle_by(-1)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _read_unavailable(self) -> None:
        """Which presets this run cannot draw, and why (``visualizer_drawable``): stepped over, never removed."""
        self._unavailable = {index: reason for index in range(self._preset_count)
                             if (reason := preset_unmet_reason(self._mode, index))}
        self._notch_bar.set_dimmed(frozenset(self._unavailable))

    def _show_name(self, idx: int) -> None:
        """The shown preset's name. A stored one this run cannot draw stays shown, greyed, with the reason."""
        self._last_index = idx
        reason = self._unavailable.get(idx, "")
        self._value_label.setText(self._preset_names[idx])
        self._value_label.setEnabled(not reason)
        self._value_label.setToolTip(reason)
        tip = "Choose a visualizer preset. Custom (rightmost) shows all settings."
        if reason:
            tip = f"{reason} The next preset that can be drawn plays instead; your choice is kept."
        elif self._unavailable:
            tip += f" Faint marks are skipped: {next(iter(self._unavailable.values()))}"
        self._slider.setToolTip(tip)

    def _on_slider_changed(self, value: int) -> None:
        idx = max(0, min(self._preset_count - 1, value))
        if idx in self._unavailable:
            # Dragged onto a preset this run cannot draw: on to the next one the same way. Custom, the last, always
            # draws; at the left end it is the nearest one to the right.
            after = range(idx + 1, self._preset_count)
            order = after if idx >= self._last_index else (*range(idx - 1, -1, -1), *after)
            self._slider.setValue(next(i for i in order if i not in self._unavailable))
            return
        self._show_name(idx)
        self._update_advanced_visibility()
        # Guard: tell the parent tab this change came from the preset slider
        # so _auto_switch_preset_to_custom doesn't re-trigger.
        tab = self._find_tab()
        if tab is not None:
            tab._preset_slider_changing = True
        self.preset_changed.emit(idx)
        self.advanced_toggled.emit(idx == self._custom_index)
        if tab is not None:
            tab._preset_slider_changing = False

    def _cycle_by(self, delta: int) -> None:
        if self._preset_count <= 0 or not delta:
            return
        self._slider.setValue(step_preset_index(self._mode, self._slider.value(), delta, self._preset_count))

    def _find_tab(self):
        """Walk up to the shared Visualizer Settings owner."""
        w = self.parent()
        while w is not None:
            if hasattr(w, '_preset_slider_changing'):
                return w
            if (
                hasattr(w, '_save_settings')
                and hasattr(w, '_get_active_visualizer_mode')
                and hasattr(w, '_force_visualizer_preset_to_custom')
            ):
                return w
            w = w.parent()
        return None

    def _update_advanced_visibility(self) -> None:
        idx = self._slider.value()
        is_custom = idx == self._custom_index
        if self._include_starting_view is not None:
            self._include_starting_view.setVisible(is_custom)
        if self._advanced_container is not None:
            self._advanced_container.setVisible(is_custom)
        if self._technical_container is not None:
            self._technical_container.setVisible(is_custom)
        # Move To Custom: only enabled when on a non-custom preset
        if self._custom_action_btn is not None:
            if is_custom:
                self._custom_action_btn.setText("Save Preset As…")
                self._custom_action_btn.setToolTip(SAVE_PRESET_AS_TIP)
            else:
                self._custom_action_btn.setText("Move To Custom")
                self._custom_action_btn.setToolTip(
                    "Copy this preset's current settings into Custom mode and switch to it."
                )
            self._custom_action_btn.setEnabled(True)

    def _on_custom_action_clicked(self) -> None:
        if self._slider.value() == self._custom_index:
            self._save_custom_preset_as()
        else:
            self._move_to_custom()

    def _move_to_custom(self) -> None:
        """Switch to Custom preset, keeping the current UI values as custom settings.

        The UI widgets already hold the current preset's values (loaded when the
        preset was selected). Switching the slider to Custom and triggering a save
        will persist those values as the user's custom configuration.
        """
        idx = self._slider.value()
        if idx == self._custom_index:
            return

        source_name = (
            self._preset_names[idx]
            if 0 <= idx < len(self._preset_names)
            else "<unknown>"
        )
        logger.info(
            "[VIS_PRESETS] Move To Custom mode=%s source_index=%d "
            "source_name=%s custom_index=%d",
            self._mode,
            idx,
            source_name,
            self._custom_index,
        )

        setattr(self, "_pending_move_to_custom", True)

        # Switch slider to Custom — this triggers _on_slider_changed which
        # emits preset_changed and advanced_toggled, shows Advanced container,
        # and saves settings. The UI widgets retain the preset values so the
        # save captures them as custom.
        self._slider.setValue(self._custom_index)

    def _save_custom_preset_as(self, *, select_saved: bool = False) -> int | None:
        """Save the current settings as a new preset file (Settings' file dialog, into the presets folder).

        By default Custom stays selected (the preset row's own Save Preset As…). ``select_saved``: the new preset
        is selected and applied instead (the Studio's "Save As New Preset" for edits held on a curated preset), and
        its slot is returned. None when nothing was saved."""
        tab = self._find_tab()
        if tab is None or not hasattr(tab, "build_visualizer_preset_payload"):
            return None

        flush = getattr(tab, "flush_pending_changes", None)
        if callable(flush):
            flush()
        payload = tab.build_visualizer_preset_payload(self._mode)
        if self._include_starting_view is not None and not self._include_starting_view.isChecked():
            payload.pop("starting_view", None)
        if not payload:
            StyledPopup(
                tab,
                "Unable To Save",
                "No Custom settings detected for this mode.",
                icon_type="error",
                buttons=[("OK", "ok")],
            ).exec()
            return None

        presets_dir = get_visualizer_presets_dir(self._mode)
        # The folder and a free default name are the settings disk owner's to look up (proposal 8).
        default_path = run_file_action(lambda: self._default_save_path(presets_dir))
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Visualizer Preset",
            str(default_path),
            "Visualizer Preset (*.json)",
        )
        if not file_path:
            return None

        path = Path(file_path)
        if path.suffix.lower() != ".json":
            path = path.with_suffix(".json")

        # A user's authored filenames may be sparse. Numbered filenames own
        # their explicit slot; unnumbered filenames get the next slot after the
        # highest authored number so Save-As never collides with a surviving
        # high-numbered preset after deletions.
        if self._FILENAME_RE.match(path.stem) is None:
            payload["preset_index"] = get_next_visualizer_preset_ordinal(self._mode) - 1
        self._apply_filename_metadata(path, payload)
        payload.setdefault("description", "Saved from current Settings state.")

        from core.settings.visualizer_preset_file import PresetModeMismatch, write_new_preset_file
        try:
            # The owner refuses (and logs) a target outside this mode's own preset folder or another mode's file:
            # the file dialog itself puts no bound on where it saves (R-174). It writes on the settings disk owner
            # and reloads the mode's catalogue there before this continues.
            write_new_preset_file(self._mode, path, payload)
        except PresetModeMismatch:
            StyledPopup(
                tab,
                "Not Saved",
                f"{self._mode_title()} presets can only be saved in {self._mode_title()}'s own preset folder:\n"
                f"{presets_dir}\n\n{path} is somewhere else, or is another visualizer's preset. Nothing was written.",
                icon_type="error",
                buttons=[("OK", "ok")],
            ).exec()
            return None
        except Exception:
            logger.debug("[VIS_PRESETS] Failed to save preset %s", path, exc_info=True)
            StyledPopup(
                tab,
                "Save Failed",
                f"Could not write {path}.",
                icon_type="error",
                buttons=[("OK", "ok")],
            ).exec()
            return None

        StyledPopup(
            tab,
            "Preset Saved",
            f"Curated preset saved to\n{path}",
            icon_type="success",
            buttons=[("OK", "ok")],
        ).exec()
        if not select_saved:
            self._reload_and_reapply_current_preset(self._slider.value(), force_custom=True, reload=False)
            return None
        index = run_file_action(lambda: self._catalogue_index_of(path))
        if index is None:
            logger.warning("[VIS_PRESETS] Saved preset %s is not in the catalogue after reload", path)
            return None
        self._reload_and_reapply_current_preset(index, reload=False)
        return index

    def _catalogue_index_of(self, path: Path) -> int | None:
        """The slot of the catalogue's preset loaded from ``path`` (the paths resolved: a file action)."""
        saved = path.resolve()
        return next((i for i in range(get_custom_preset_index(self._mode))
                     if (found := get_preset_file_path(self._mode, i)) is not None and found.resolve() == saved), None)

    def _mode_title(self) -> str:
        try:
            from core.settings.visualizer_mode_registry import get_visualizer_mode_descriptor
            return get_visualizer_mode_descriptor(self._mode).display_name
        except Exception:
            return str(self._mode)

    def _default_save_path(self, presets_dir: Path) -> Path:
        try:
            presets_dir.mkdir(parents=True, exist_ok=True)
        except Exception:
            logger.debug("[VIS_PRESETS] Failed to create presets dir %s", presets_dir, exc_info=True)
        ordinal = get_next_visualizer_preset_ordinal(self._mode)
        base_stem = f"preset_{ordinal}_custom"
        candidate = presets_dir / f"{base_stem}.json"
        counter = 1
        while candidate.exists():
            candidate = presets_dir / f"{base_stem}_{counter}.json"
            counter += 1
        return candidate

    _FILENAME_RE = re.compile(r"preset[_-]*(\d+)(?:[_-]*(.+))?", re.IGNORECASE)

    def _apply_filename_metadata(self, path: Path, payload: dict) -> None:
        match = self._FILENAME_RE.match(path.stem)
        if match:
            try:
                ordinal = int(match.group(1))
                payload["preset_index"] = max(0, ordinal - 1)
            except (TypeError, ValueError):
                pass
            suffix = match.group(2)
            if suffix:
                friendly_suffix = re.sub(r"[_-]+", " ", suffix).strip()
            else:
                friendly_suffix = ""
            base = f"Preset {match.group(1)}"
            if friendly_suffix:
                payload["name"] = f"{base} ({friendly_suffix.title()})"
            else:
                payload["name"] = base
        if not payload.get("name"):
            payload["name"] = path.stem.replace("_", " ").title()

    def _show_reloaded_catalogue(self) -> None:
        """The catalogue's disk owner reloaded this mode: show the new catalogue on the stored preset, found again in
        it by identity (it may have moved slots), without applying any preset."""
        tab = self._find_tab()
        settings = getattr(tab, "_settings", None) if tab is not None else None
        desired = None
        if settings is not None:
            try:
                desired = get_active_preset_index(settings, self._mode)
            except Exception:
                logger.debug("[VIS_PRESETS] Stored preset of %s not resolved after a reload", self._mode,
                             exc_info=True)
        self.refresh_preset_catalog(desired, reload=False)

    def refresh_preset_catalog(self, desired_index: int | None = None, *, force_custom: bool = False,
                               reload: bool = True) -> int | None:
        """Re-read the mode's preset catalogue (reloading it from disk unless ``reload`` is False) and
        show it, keeping the slot (or ``desired_index`` / Custom) without applying any preset. Returns
        the slot shown, or None when the reload failed."""
        try:
            if reload:
                run_file_action(lambda: reload_presets(self._mode))
            self._preset_names = get_preset_names(self._mode)
            self._preset_count = get_preset_count(self._mode)
            self._custom_index = get_custom_preset_index(self._mode)
        except Exception:
            logger.debug(
                "[VIS_PRESETS] Failed to reload presets for %s", self._mode, exc_info=True
            )
            return None

        if desired_index is None:
            desired_index = self._slider.value()
        self._slider.blockSignals(True)
        self._slider.setMaximum(max(0, self._preset_count - 1))
        if force_custom:
            target_index = self._custom_index
        else:
            target_index = max(0, min(self._preset_count - 1, desired_index))
        self._slider.setValue(target_index)
        self._slider.blockSignals(False)
        self._notch_bar.set_notch_count(self._preset_count)
        self._read_unavailable()
        self._show_name(target_index)
        self._update_advanced_visibility()
        return target_index

    def _reload_and_reapply_current_preset(self, desired_index: int, *, force_custom: bool = False,
                                           reload: bool = True) -> None:
        """Reload preset definitions from disk (unless ``reload`` is False: a save already did) and reapply the
        current slot."""
        target_index = self.refresh_preset_catalog(desired_index, force_custom=force_custom, reload=reload)
        if target_index is None:
            return

        tab = self._find_tab()
        if tab is not None and hasattr(tab, "_on_visualizer_preset_changed"):
            previous_flag = getattr(tab, "_preset_slider_changing", False)
            try:
                tab._preset_slider_changing = True
                tab._on_visualizer_preset_changed(self._mode, target_index)
            finally:
                tab._preset_slider_changing = previous_flag


def _reloaded_notice(slider_ref):
    """``check_presets_on_disk``'s ``on_reloaded`` for one slider: tells it on the GUI thread, if it still exists."""
    def notice() -> None:
        slider = slider_ref()
        if slider is None:
            return
        try:
            slider._catalogue_reloaded.emit()
        except RuntimeError:
            pass                 # the slider's widget was deleted meanwhile
    return notice
