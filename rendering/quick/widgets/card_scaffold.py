"""What every retained card does alike, once: its editable children, its item, its input state.

A card's module writes its config, its look and its own state; what is here it only names.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any, Generic, TypeVar

from PySide6.QtCore import Qt

from rendering.custom_child_geometry import CustomChildSize, child_role_map, normalize_child_geometry
from rendering.widget_descriptors import get_widget_runtime_descriptor

from .host import OrdinaryWidgetPresentationHost, OverlayCardStyle, OverlayWidgetGeometry, RetainedOverlayWidget

ModelT = TypeVar("ModelT")


class CustomChildren:
    """The children of a card that CUSTOM layout can size, move and turn: for a ``QObject`` model to inherit beside it.

    The layout session owns gestures and storage; this only holds the admitted result, and one signal tells QML once
    per payload. The model calls ``_admit_custom_children`` in its ``__init__`` and writes two lines of its own::

        customGeometryChanged = Signal()
        customChildGeometry = Property("QVariantMap", custom_child_geometry, notify=customGeometryChanged)

    They cannot be inherited. PySide drops, without a word, the notify of a Property whose signal belongs to a base
    class: QML then reads that Property once and never again. For the same reason this is no ``QObject`` itself.
    """

    def _admit_custom_children(self, widget_id: str) -> None:
        descriptor = get_widget_runtime_descriptor(widget_id)
        if descriptor is None or not descriptor.custom_child_roles:
            raise RuntimeError(f"No CUSTOM child roles are described for {widget_id!r}")
        self._custom_child_roles = child_role_map(descriptor.custom_child_roles)
        #: Only the children that are not as authored.
        self._custom_child_geometry: dict[str, CustomChildSize] = {}

    def set_custom_child_geometry(self, child_geometry: object) -> bool:
        """The children of one layout payload (none: as authored); whether anything moved."""
        resolved = normalize_child_geometry(child_geometry, tuple(self._custom_child_roles.values()))
        if resolved == self._custom_child_geometry:
            return False
        self._custom_child_geometry = resolved
        self.customGeometryChanged.emit()
        return True

    def _custom_child(self, role_id: str) -> CustomChildSize:
        return self._custom_child_geometry.get(role_id, _AS_AUTHORED)


_AS_AUTHORED = CustomChildSize()


def custom_child_geometry(model: CustomChildren) -> Mapping[str, dict[str, object]]:
    """``customChildGeometry`` of every card."""
    return {role_id: geometry.to_mapping() for role_id, geometry in model._custom_child_geometry.items()}


def child_number(role_id: str, field: str) -> Callable[[CustomChildren], float]:
    """The getter of a float Property that is one number of one child (``width_scale``, ``y_offset`` and so on)."""
    return lambda model: float(getattr(model._custom_child(role_id), field))


def child_alignment(role_id: str) -> Callable[[CustomChildren], str]:
    """The getter of a str Property that is the side a child is drawn from."""
    return lambda model: model._custom_child(role_id).alignment or model._custom_child_roles[role_id].authored_alignment


def child_anchor(role_id: str) -> Callable[[CustomChildren], str]:
    """The getter of a str Property that is the corner a child is held to; empty when it is free."""
    return lambda model: model._custom_child(role_id).anchor or ""


class RetainedCard(Generic[ModelT]):
    """A card as its display holds it: the model QML reads, and the item that is placed, faded and retired.

    A card's own ``__init__`` keeps the actions it was given, calls ``_place``, then connects its item's signals.
    """

    _model: ModelT
    _retained: RetainedOverlayWidget

    def _place(
        self,
        host: OrdinaryWidgetPresentationHost,
        model: ModelT,
        component: str,
        *,
        qml_property: str,
        widget_id: str,
        geometry: OverlayWidgetGeometry,
        card_style: OverlayCardStyle,
        fade_opacity: float | None = None,
    ) -> None:
        self._model = model
        self._retained = host.create_family_widget(
            component,
            initial_properties={qml_property: model},
            object_name=widget_id,
            model_identity=widget_id,
            geometry=geometry,
            fade_opacity=fade_opacity,
            card_style=card_style,
        )
        self._retained.add_retirement_callback(model.retire)
        # A display that is covered (Expanded Visualizer), off or paused stops the card's work; nothing retires. Every
        # model answers, a card without work of its own with None: one that forgot would go on unseen and unnoticed.
        suspend = model.set_presentation_covered
        if suspend is not None:
            self._retained.set_cover_handler(suspend)
        self._retained.set_custom_layout_size_payload_handler(self._apply_custom_layout_size_payload)

    def _connect(
        self,
        signal_name: str,
        callback: Callable[..., Any],
        connection_type: Qt.ConnectionType = Qt.ConnectionType.AutoConnection,
    ) -> None:
        signal = getattr(self._retained.item, signal_name, None)
        if signal is not None and hasattr(signal, "connect"):
            signal.connect(callback, connection_type)

    @property
    def item(self) -> Any:
        return self._retained.item

    @property
    def model(self) -> ModelT:
        return self._model

    def set_geometry(self, geometry: OverlayWidgetGeometry) -> None:
        self._retained.set_geometry(geometry)

    def set_fade_opacity(self, opacity: float) -> None:
        self._retained.set_fade_opacity(opacity)

    def retire(self) -> bool:
        return self._retained.retire()

    def _apply_custom_layout_size_payload(self, payload: Mapping[str, object]) -> None:
        """What CUSTOM holds for this card, from a live edit, a saved layout or a slot: its box, then its children.

        A key that is absent gives that part back to Settings. Any other key (an old layout's scaled font or artwork
        size) is ignored: the layout never owns a Settings value.
        """
        self._apply_content_extent(payload)
        self._model.set_custom_child_geometry(payload.get("child_geometry"))

    def _apply_content_extent(self, payload: Mapping[str, object]) -> None:
        extent = payload.get("content_extent")
        if isinstance(extent, (tuple, list)) and len(extent) == 2:
            self._model.set_content_extent(extent[0], extent[1])
        else:
            self._model.set_content_extent(None, None)


class InteractiveCard(RetainedCard[ModelT]):
    """A card that can be clicked, while its display lets it: Ctrl held or Interaction Mode, and not on the way out."""

    def _place(self, host: OrdinaryWidgetPresentationHost, model: ModelT, component: str, **placement: Any) -> None:
        super()._place(host, model, component, **placement)
        host.set_widget_input_state_handler(self._retained, self.apply_input_state)

    def apply_input_state(self, input_state: object) -> bool:
        if isinstance(input_state, Mapping):
            value = input_state.get
        else:
            def value(name: str, default: object) -> object:
                return getattr(input_state, name, default)
        return self._model.set_interaction_enabled(
            bool(value("admission_open", True))
            and not bool(value("exiting", False))
            and (bool(value("interaction_mode_enabled", False)) or bool(value("ctrl_held", False)))
        )
