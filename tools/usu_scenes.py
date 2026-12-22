"""The operator's Usu scenes, the pictures every transition media run draws from (operator, 20 Dec 2026).

``assets/usu/scenes/UsuScene*.png`` are Windows-local and never bundled. Transition media (Guided Setup's strips, the
README showcases) uses a dark and a bright scene together, so an effect reads over both, and cycles through the scenes
across regenerations instead of reusing one pair. A pair is "dark and bright" when the scenes' mean luma differs by at
least ``CONTRAST``; when no pair does, the darkest and the brightest scene are the one pair.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parents[1]
SCENES_DIR = ROOT / "assets" / "usu" / "scenes"
#: The wallpaper Visualizer captures stand on (the backdrop rule, 5 Dec); Windows-local and never bundled, as the
#: scenes are.
UNDERWATER_LAB = ROOT / "assets" / "usu" / "Usu_Underwater_Lab_1440p.png"
#: Mean luma difference (0-255) that makes two scenes a dark and a bright one. The 20 Dec scenes measure 24, 66, 82,
#: 84 and 96: the night lab pairs with every other scene, and the cave fire with the sunset.
CONTRAST = 25.0


def scene_paths(directory: Path = SCENES_DIR) -> tuple[Path, ...]:
    """Every ``UsuScene<N>.png`` in ``directory``, in N's order (empty when there is none)."""

    def number(path: Path) -> int:
        match = re.search(r"(\d+)$", path.stem)
        return int(match.group(1)) if match else 0

    return tuple(sorted(Path(directory).glob("UsuScene*.png"), key=lambda path: (number(path), path.name)))


def mean_luma(scene: Any) -> float:
    """A scene's mean luma (0-255): a PIL image, or a path read for it."""
    from PIL import Image, ImageStat

    if isinstance(scene, (str, Path)):
        with Image.open(scene) as image:
            return mean_luma(image.convert("RGB"))
    small = scene.convert("L").resize((96, 54), Image.Resampling.BILINEAR)
    return float(ImageStat.Stat(small).mean[0])


def contrasting_pairs(lumas: Sequence[float]) -> tuple[tuple[int, int], ...]:
    """The (brighter, darker) index pairs whose luma differs by at least ``CONTRAST``, most contrasting first; at least
    the brightest and the darkest scene when there are two."""
    if len(lumas) < 2:
        raise ValueError("transition media needs at least two Usu scenes")
    pairs = []
    for a in range(len(lumas)):
        for b in range(a + 1, len(lumas)):
            if abs(lumas[a] - lumas[b]) >= CONTRAST:
                pairs.append((a, b) if lumas[a] >= lumas[b] else (b, a))
    if not pairs:
        brightest = max(range(len(lumas)), key=lambda index: lumas[index])
        darkest = min(range(len(lumas)), key=lambda index: lumas[index])
        pairs.append((brightest, darkest))
    pairs.sort(key=lambda pair: (-(lumas[pair[0]] - lumas[pair[1]]), pair))
    return tuple(pairs)


def next_pair(names: Sequence[str], lumas: Sequence[float],
              previous: Sequence[str] | None) -> tuple[int, int]:
    """The contrasting pair after ``previous`` (scene file names, either order) in ``contrasting_pairs``' order,
    wrapping around; the first pair when ``previous`` is none or no longer a contrasting pair."""
    pairs = contrasting_pairs(lumas)
    if previous:
        recorded = {str(name) for name in previous}
        for index, pair in enumerate(pairs):
            if {names[pair[0]], names[pair[1]]} == recorded:
                return pairs[(index + 1) % len(pairs)]
    return pairs[0]
