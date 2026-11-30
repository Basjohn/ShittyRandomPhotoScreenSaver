"""Small value helpers shared by Qt Quick visualizer implementations."""

from __future__ import annotations

from collections.abc import Mapping, Sequence


def rgba(value: object) -> tuple[float, float, float, float]:
    """Normalize one required resolved RGBA value.

    Renderer colours are part of the immutable resolved frame. Invalid or
    incomplete values are contract errors; this layer owns no replacement
    colour table.
    """

    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        raise TypeError(f"resolved RGBA value must be a channel sequence: {value!r}")
    if len(value) < 3:
        raise ValueError(f"resolved RGBA value needs at least three channels: {value!r}")
    alpha = value[3] if len(value) > 3 else 255
    resolved = tuple(
        max(0.0, min(1.0, float(channel) / 255.0))
        for channel in (*value[:3], alpha)
    )
    return resolved  # type: ignore[return-value]


def parameter(
    parameters: Mapping[str, object],
    name: str,
) -> object:
    """Return one required immutable-frame parameter.

    Renderer input is a resolved contract. Missing authored parameters are an
    ownership/configuration error and must never become renderer-local product
    defaults.
    """

    try:
        return parameters[name]
    except KeyError as exc:
        raise KeyError(f"immutable visualizer frame missing parameter: {name}") from exc


def safe_hue(value: float) -> float:
    raw = float(value) % 1.0
    return (raw + 0.002) % 1.0 if raw < 0.001 else raw


def shader_block(file_name: str, block: str):
    """``block``'s std140 layout, read from its own declaration in the shader file ``file_name``
    (``widgets/spotify_visualizer/shaders``, composed as the loader composes it). The native core packs by reflection;
    the stored-digest tools and the core's checks name the members by this layout."""
    from pathlib import Path

    from rendering.gl_programs.portable import block_declaration, block_layout_from_glsl
    from widgets.spotify_visualizer import shaders

    source = shaders.compose_shader_source(Path(shaders.__file__).resolve().parent / file_name)
    return block_layout_from_glsl(block_declaration(source, block))


__all__ = ["parameter", "rgba", "safe_hue", "shader_block"]
