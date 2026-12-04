"""Helpers for handling secret material at the CLI boundary.

Secrets passed as command-line flags leak into shell history and ``ps``
output; secrets printed to the terminal land in scrollback. These helpers
warn about the former and route the latter to the system clipboard.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import time

from .output import STYLE_WARNING, Output

# Tried in order; the first tool on PATH wins. pbcopy is macOS, wl-copy is
# Wayland, xclip/xsel are X11.
_CLIPBOARD_COMMANDS: tuple[tuple[str, ...], ...] = (
    ("pbcopy",),
    ("wl-copy",),
    ("xclip", "-selection", "clipboard"),
    ("xsel", "--clipboard", "--input"),
)
# Windows formats that keep a secret out of clipboard history (Win+V) and
# cloud clipboard sync; clip.exe can't set them.
_WINDOWS_PRIVATE_FORMATS = (
    "ExcludeClipboardContentFromMonitorProcessing",
    "CanIncludeInClipboardHistory",
    "CanUploadToCloudClipboard",
)


def warn_argv_secrets(output: Output, provided: dict[str, object]) -> None:
    """Warn when secret-bearing flags were given on the command line.

    ``provided`` maps flag spelling (``--mnemonic``) to the value the command
    received. Only flags with a non-empty value warn: these options have no
    env or config source, so a value at command entry can only have come from
    argv (secure-prompt fallbacks fill in *after* this check).
    """
    flags = [flag for flag, value in provided.items() if value]
    if not flags:
        return
    names = ", ".join(f"`{flag}`" for flag in flags)
    output.message(
        f"[{STYLE_WARNING}]warning:[/{STYLE_WARNING}] secrets passed as flags ({names}) "
        "land in shell history and `ps` output — omit the flag to be prompted without echo"
    )


def copy_to_clipboard(text: str) -> bool:
    """Copy ``text`` to the system clipboard; True when a tool succeeded."""
    if sys.platform == "win32":
        return _copy_to_windows_clipboard(text)
    for command in _CLIPBOARD_COMMANDS:
        if shutil.which(command[0]) is None:
            continue
        try:
            subprocess.run(
                command,
                input=text.encode(),
                check=True,
                capture_output=True,
                timeout=10,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        return True
    return False


def _copy_to_windows_clipboard(text: str) -> bool:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GlobalAlloc.restype = kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.argtypes = kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalFree.argtypes = [ctypes.c_void_p]
    user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
    user32.SetClipboardData.restype = ctypes.c_void_p

    def put(clipboard_format: int, data: bytes) -> None:
        memory = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
        pointer = memory and kernel32.GlobalLock(memory)
        if not pointer:
            error = ctypes.get_last_error()
            kernel32.GlobalFree(memory)
            raise ctypes.WinError(error)
        ctypes.memmove(pointer, data, len(data))
        kernel32.GlobalUnlock(memory)
        if not user32.SetClipboardData(clipboard_format, memory):  # owns memory on success
            kernel32.GlobalFree(memory)
            raise ctypes.WinError(ctypes.get_last_error())

    # Another app may hold the clipboard for a moment; giving up would print the secret.
    for _ in range(20):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        user32.EmptyClipboard()
        put(13, (text + "\0").encode("utf-16-le"))  # CF_UNICODETEXT
        for name in _WINDOWS_PRIVATE_FORMATS:
            put(user32.RegisterClipboardFormatW(name), bytes(4))  # DWORD 0
    except OSError:
        user32.EmptyClipboard()  # never leave the secret without its privacy flags
        return False
    finally:
        user32.CloseClipboard()
    return True


def copy_secret_to_clipboard(output: Output, text: str, label: str) -> bool:
    """Copy a secret to the clipboard, confirming without echoing it.

    Returns False (after a warning) when no clipboard tool is available, in
    which case the caller should fall back to printing.
    """
    if copy_to_clipboard(text):
        output.message(f"{label} copied to clipboard (not printed)")
        return True
    tools = "Windows clipboard" if sys.platform == "win32" else "pbcopy, wl-copy, xclip, or xsel"
    output.message(
        f"[{STYLE_WARNING}]warning:[/{STYLE_WARNING}] no clipboard available ({tools}) — "
        "printing instead"
    )
    return False
