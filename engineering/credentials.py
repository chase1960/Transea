"""Per-user Windows DPAPI storage for local model credentials."""
import base64
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path


def config_path():
    return Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "Airbridge" / "model.json"


def _protect(data: bytes, decrypt=False):
    if os.name != "nt":
        raise RuntimeError("Local credential storage uses Windows DPAPI; use environment variables on other platforms.")

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    buffer = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
    source = Blob(len(data), buffer)
    target = Blob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    function = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise RuntimeError("Windows could not unlock model credentials" if decrypt else "Windows could not protect model credentials")
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        kernel32.LocalFree(ctypes.cast(target.data, ctypes.c_void_p))


def store_config(api_key: str, base_url: str, model: str):
    path = config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    value = {"base_url": base_url, "model": model, "json_mode": True, "api_key_dpapi": base64.b64encode(_protect(api_key.encode("utf-8"))).decode("ascii")}
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")


def load_local_config():
    """Explicit OPENAI_API_KEY takes precedence over local credentials."""
    if os.getenv("OPENAI_API_KEY") or not config_path().exists():
        return
    value = json.loads(config_path().read_text(encoding="utf-8"))
    key = _protect(base64.b64decode(value["api_key_dpapi"]), decrypt=True).decode("utf-8")
    os.environ["OPENAI_API_KEY"] = key
    os.environ.setdefault("OPENAI_BASE_URL", value["base_url"])
    os.environ.setdefault("SIM_MODEL", value["model"])
    os.environ.setdefault("SIM_JSON_MODE", "1" if value["json_mode"] else "0")
