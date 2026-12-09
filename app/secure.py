"""令牌安全存储。

优先使用 Windows DPAPI（CryptProtectData，绑定当前用户）加密令牌，
非 Windows 或调用失败时退回轻量混淆编码，保证功能可用。
"""
from __future__ import annotations

import base64
import ctypes
import os
import sys

from .constants import APP_NAME_EN

_ENTROPY = ("{}::token::v1".format(APP_NAME_EN)).encode("utf-8")
_DPAPI_PREFIX = "dpapi:"
_OBF_PREFIX = "obf:"


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _to_blob(data: bytes) -> _Blob:
    buffer = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))


def _from_blob(blob: _Blob) -> bytes:
    try:
        return ctypes.string_at(blob.pbData, blob.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(blob.pbData)


def _dpapi_protect(data: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32
    out = _Blob()
    ok = crypt32.CryptProtectData(
        ctypes.byref(_to_blob(data)), APP_NAME_EN, ctypes.byref(_to_blob(_ENTROPY)),
        None, None, 0, ctypes.byref(out),
    )
    if not ok:
        raise OSError("CryptProtectData failed")
    return _from_blob(out)


def _dpapi_unprotect(data: bytes) -> bytes:
    crypt32 = ctypes.windll.crypt32
    out = _Blob()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(_to_blob(data)), None, ctypes.byref(_to_blob(_ENTROPY)),
        None, None, 0, ctypes.byref(out),
    )
    if not ok:
        raise OSError("CryptUnprotectData failed")
    return _from_blob(out)


def _obfuscate(data: bytes) -> bytes:
    key = ("{}-{}".format(APP_NAME_EN, os.environ.get("USERNAME", "user"))).encode("utf-8")
    return bytes(byte ^ key[index % len(key)] for index, byte in enumerate(data))


def protect(secret: str) -> str:
    if not secret:
        return ""
    raw = secret.encode("utf-8")
    if sys.platform == "win32":
        try:
            return _DPAPI_PREFIX + base64.b64encode(_dpapi_protect(raw)).decode("ascii")
        except Exception:
            pass
    return _OBF_PREFIX + base64.b64encode(_obfuscate(raw)).decode("ascii")


def unprotect(value: str) -> str:
    if not value:
        return ""
    try:
        if value.startswith(_DPAPI_PREFIX):
            return _dpapi_unprotect(base64.b64decode(value[len(_DPAPI_PREFIX):])).decode("utf-8")
        if value.startswith(_OBF_PREFIX):
            return _obfuscate(base64.b64decode(value[len(_OBF_PREFIX):])).decode("utf-8")
        # 兼容明文（旧配置/手工编辑）
        return value
    except Exception:
        return ""


def mask(secret: str, keep: int = 4) -> str:
    if not secret:
        return "未配置"
    if len(secret) <= keep:
        return "*" * len(secret)
    return "{}…{}".format(secret[:keep], secret[-keep:])
