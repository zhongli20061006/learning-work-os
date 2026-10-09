"""Windows DPAPI key storage. Never persists an unencrypted provider key."""

import ctypes
import os
from pathlib import Path

from src.errors import AppError


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _crypt(data: bytes, decrypt: bool = False) -> bytes:
    if os.name != "nt":
        raise AppError(
            "secret_storage_unavailable",
            "Key storage requires Windows DPAPI; use the backend environment variable on other systems.",
            503,
        )
    buffer = ctypes.create_string_buffer(data)
    source = _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    result = _Blob()
    function = ctypes.windll.crypt32.CryptUnprotectData if decrypt else ctypes.windll.crypt32.CryptProtectData
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise AppError("secret_storage_failed", "Windows DPAPI could not access the stored key.", 503)
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(result.data)


class SecretStore:
    def __init__(self, control_dir: Path):
        self.path = control_dir / "deepseek.dpapi"

    def write(self, value: str) -> None:
        encrypted = _crypt(value.encode("utf-8")) if value else None
        self.restore(encrypted)

    def snapshot(self) -> bytes | None:
        return self.path.read_bytes() if self.path.exists() else None

    def restore(self, encrypted: bytes | None) -> None:
        if encrypted is None:
            self.path.unlink(missing_ok=True)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_bytes(encrypted)
        temporary.replace(self.path)

    def read(self) -> str:
        if not self.path.exists():
            return ""
        return _crypt(self.path.read_bytes(), decrypt=True).decode("utf-8")


def masked_key(key: str) -> str:
    return "••••" + key[-4:] if key else ""
