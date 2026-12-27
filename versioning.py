"""Centralised version and naming information for SRPSS.

This module is the single source of truth for application version,
executable name, and human-readable metadata. Both the runtime and
build tooling import this so we do not duplicate strings across the
codebase.
"""
from __future__ import annotations



APP_NAME: str = "ShittyRandomPhotoScreenSaver"
APP_EXE_NAME: str = "SRPSS"
APP_VERSION: str = "5.2.2"
# Short description is used for Windows file metadata (Task Manager shows this string).
APP_DESCRIPTION: str = "ShittyRandomPhotoScreenSaver"
# Preserve the long-form marketing description for release notes, website copy, etc.
APP_TAGLINE: str = (
    "ShittyRandomPhotoScreenSaver - Random Image Screensaver & Media Centre. "
)
APP_COMPANY: str = "Jayde Ver Elst"


__all__ = [
    "APP_NAME",
    "APP_EXE_NAME",
    "APP_VERSION",
    "APP_DESCRIPTION",
    "APP_TAGLINE",
    "APP_COMPANY",
]
