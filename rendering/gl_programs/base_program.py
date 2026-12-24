"""Abstract base class for per-transition GL shader programs.

Each concrete program helper holds its GLSL vertex/fragment source as properties
and nothing else: the native core draws with the sources (rendering/quick/transitions).
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class BaseGLProgram(ABC):
    """Abstract base for per-transition shader programs."""

    # Shared vertex shader for fullscreen quad transitions.
    # Subclasses can override if they need custom vertex logic.
    FULLSCREEN_VERTEX_SHADER = """
#version 460 core
layout(location = 0) in vec2 aPos;
layout(location = 1) in vec2 aUV;
layout(location = 0) out vec2 vUV;
void main() {
    gl_Position = vec4(aPos, 0.0, 1.0);
    vUV = aUV;
}
"""

    @property
    @abstractmethod
    def name(self) -> str:
        """Human-readable name for logging."""
        pass

    @property
    def vertex_source(self) -> str:
        """GLSL vertex shader source. Override for custom vertex logic."""
        return self.FULLSCREEN_VERTEX_SHADER

    @property
    @abstractmethod
    def fragment_source(self) -> str:
        """GLSL fragment shader source."""
        pass
