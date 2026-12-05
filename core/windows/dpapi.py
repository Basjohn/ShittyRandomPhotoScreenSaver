"""Windows DPAPI encrypt/decrypt for user-local credential protection.

Encrypts data to the current Windows user + machine via CryptProtectData.
Linux uses AES-GCM with a per-user Secret Service key; unsupported systems refuse.
Windows retains legacy plain:: reads for compatibility.
"""
from __future__ import annotations

import base64
import os
import sys
from pathlib import Path
from typing import Optional

from core.logging.logger import get_logger

logger = get_logger(__name__)
_PLATFORM = sys.platform
DPAPI_PREFIX = b"dpapi::"
KEYRING_PREFIX = b"sskey::"
_KEYRING_AAD = b"SRPSS credential v2\0"


def _purpose_aad(purpose: str) -> bytes:
    if purpose not in {"generic", "steam", "gmail-imap", "gmail-oauth"}:
        raise ValueError("Unknown credential purpose")
    return _KEYRING_AAD + purpose.encode("ascii")


def is_protected(blob: bytes) -> bool:
    """Recognize only the current platform's protected storage format."""
    return ((_PLATFORM == "win32" and blob.startswith(DPAPI_PREFIX)) or
            (_PLATFORM == "linux" and blob.startswith(KEYRING_PREFIX)))


def protected_storage_available() -> bool:
    if _PLATFORM == "win32":
        return True
    if _PLATFORM == "linux":
        from core.secret_service_key import available
        return available()
    logger.error("[PLATFORM] Credential protection unsupported on %s", _PLATFORM)
    return False


def _keyring_encrypt(plaintext: bytes, purpose: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from core.secret_service_key import user_key

    nonce = os.urandom(12)
    sealed = AESGCM(user_key(create=True)).encrypt(nonce, plaintext, _purpose_aad(purpose))
    return KEYRING_PREFIX + base64.b64encode(nonce + sealed)


def _keyring_decrypt(ciphertext: bytes, purpose: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from core.secret_service_key import user_key

    raw = base64.b64decode(ciphertext[len(KEYRING_PREFIX):], validate=True)
    if len(raw) < 28:
        raise ValueError("Truncated Secret Service ciphertext")
    return AESGCM(user_key(create=False)).decrypt(raw[:12], raw[12:], _purpose_aad(purpose))



# Lazily defined inside each function because ctypes/wintypes are only available on Windows.
# Kept as a module-level helper to avoid duplication between encrypt and decrypt.
_DATA_BLOB = None


def _make_data_blob():
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [
            ("cbData", wintypes.DWORD),
            ("pbData", ctypes.POINTER(ctypes.c_ubyte)),
        ]

    return DATA_BLOB


def encrypt_user_data(plaintext: bytes, *, purpose: str = "generic") -> bytes:
    """Protect bytes for the current user, failing closed without protection."""
    if _PLATFORM == "linux":
        try:
            return _keyring_encrypt(plaintext, purpose)
        except Exception as exc:
            logger.error("[PLATFORM] Linux credential encryption failed (%s)", type(exc).__name__)
            raise
    if _PLATFORM != "win32":
        logger.error("[PLATFORM] Credential protection unsupported on %s", _PLATFORM)
        raise OSError("Credential protection is unsupported on this platform")

    try:
        import ctypes
        from ctypes import wintypes

        DATA_BLOB = _make_data_blob()
        p_data_in = DATA_BLOB(len(plaintext), ctypes.cast(plaintext, ctypes.POINTER(ctypes.c_ubyte)))
        p_data_out = DATA_BLOB()

        CRYPTPROTECT_UI_FORBIDDEN = 0x01

        CryptProtectData = ctypes.windll.crypt32.CryptProtectData
        CryptProtectData.argtypes = [
            ctypes.POINTER(DATA_BLOB),
            wintypes.LPCWSTR,
            ctypes.POINTER(DATA_BLOB),
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(DATA_BLOB),
        ]
        CryptProtectData.restype = wintypes.BOOL

        if not CryptProtectData(
            ctypes.byref(p_data_in),
            None,
            None,
            None,
            None,
            CRYPTPROTECT_UI_FORBIDDEN,
            ctypes.byref(p_data_out),
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        encrypted = ctypes.string_at(p_data_out.pbData, p_data_out.cbData)
        ctypes.windll.kernel32.LocalFree(p_data_out.pbData)
        return b"dpapi::" + base64.b64encode(encrypted)

    except Exception as exc:
        logger.error("[DPAPI] Encryption failed: %s", exc)
        raise


def decrypt_user_data(ciphertext: bytes, *, purpose: str = "generic") -> bytes:
    """Decrypt for this platform; retain legacy plain:: reads on Windows only."""
    if _PLATFORM == "win32" and ciphertext.startswith(b"plain::"):
        return ciphertext[len(b"plain::"):]

    if _PLATFORM == "linux":
        if not ciphertext.startswith(KEYRING_PREFIX):
            raise ValueError("Linux credentials require Secret Service protection")
        try:
            return _keyring_decrypt(ciphertext, purpose)
        except Exception as exc:
            logger.error("[PLATFORM] Linux credential decryption failed (%s)", type(exc).__name__)
            raise
    if _PLATFORM != "win32":
        logger.error("[PLATFORM] Credential protection unsupported on %s", _PLATFORM)
        raise OSError("Credential protection is unsupported on this platform")

    if not ciphertext.startswith(b"dpapi::"):
        raise ValueError("Invalid ciphertext format: missing dpapi:: or plain:: prefix")

    encrypted = base64.b64decode(ciphertext[len(b"dpapi::"):])

    try:
        import ctypes
        from ctypes import wintypes

        DATA_BLOB = _make_data_blob()
        p_data_in = DATA_BLOB(len(encrypted), ctypes.cast(encrypted, ctypes.POINTER(ctypes.c_ubyte)))
        p_data_out = DATA_BLOB()

        CRYPTUNPROTECT_UI_FORBIDDEN = 0x01

        CryptUnprotectData = ctypes.windll.crypt32.CryptUnprotectData
        CryptUnprotectData.argtypes = [
            ctypes.POINTER(DATA_BLOB),
            ctypes.POINTER(wintypes.LPWSTR),
            ctypes.POINTER(DATA_BLOB),
            ctypes.c_void_p,
            ctypes.c_void_p,
            wintypes.DWORD,
            ctypes.POINTER(DATA_BLOB),
        ]
        CryptUnprotectData.restype = wintypes.BOOL

        if not CryptUnprotectData(
            ctypes.byref(p_data_in),
            None,
            None,
            None,
            None,
            CRYPTUNPROTECT_UI_FORBIDDEN,
            ctypes.byref(p_data_out),
        ):
            raise ctypes.WinError(ctypes.get_last_error())

        plaintext = ctypes.string_at(p_data_out.pbData, p_data_out.cbData)
        ctypes.windll.kernel32.LocalFree(p_data_out.pbData)
        return plaintext

    except Exception as exc:
        logger.error("[DPAPI] Decryption failed: %s", exc)
        raise


def save_encrypted(path: Path, data: bytes, *, purpose: str = "generic") -> None:
    """Encrypt before touching the destination; Linux replaces atomically (0600)."""
    payload = encrypt_user_data(data, purpose=purpose)
    if _PLATFORM == "win32":
        path.write_bytes(payload)
    else:
        from core.utils.atomic_files import atomic_write_bytes
        atomic_write_bytes(path, payload)
    logger.debug("[DPAPI] Saved encrypted data to %s", path)


def load_encrypted(path: Path, *, purpose: str = "generic") -> Optional[bytes]:
    """Read and decrypt *data* from *path*."""
    if not path.exists():
        return None
    ciphertext = path.read_bytes()
    return decrypt_user_data(ciphertext, purpose=purpose)
