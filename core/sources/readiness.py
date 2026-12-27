"""Cheap source admission shared by launch, Settings and Guided Setup."""


def has_image_sources(settings) -> bool:
    """Configuration readiness, without scanning folders or contacting feeds."""
    from sources.rss.pools import online_source_count
    return bool(settings.get("sources.folders")) or bool(online_source_count(settings))


def no_pictures_text(settings) -> str:
    """What to tell a user whose folders were all read and gave no picture: which of them cannot be reached now, and
    which hold none."""
    from pathlib import Path

    folders = [str(folder) for folder in settings.get("sources.folders") or ()]
    away = [folder for folder in folders if not Path(folder).is_dir()]
    empty = [folder for folder in folders if folder not in away]
    few = lambda names: "\n".join(names[:6]) + (f"\nand {len(names) - 6} more" if len(names) > 6 else "")
    parts = []
    if away:
        parts.append("These picture folders cannot be reached. A drive may be unplugged, or a folder moved:\n"
                     + few(away))
    if empty:
        parts.append("No picture was found in:\n" + few(empty))
    return "\n\n".join(parts)
