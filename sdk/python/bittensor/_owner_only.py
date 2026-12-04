"""Owner-only access on Windows, where POSIX mode bits such as 0o600 are ignored.

Without this, a file inherits its directory's ACL. Under the user profile that
is private, but elsewhere (``C:\\wallets``, a second drive) it typically lets
every local user read and modify it.
"""

from __future__ import annotations

import os
from pathlib import Path

# Protected DACL (no inherited entries): full access for the owner and SYSTEM,
# inherited by anything later created inside a directory.
_OWNER_ONLY_SDDL = "D:P(A;OICI;FA;;;OW)(A;OICI;FA;;;SY)"
_NO_ACL_SUPPORT = (1, 50)  # ERROR_INVALID_FUNCTION / NOT_SUPPORTED, e.g. FAT32 or exFAT


def restrict_to_owner(path: str | os.PathLike[str]) -> None:
    """Give ``path`` an owner-only ACL on Windows; a no-op elsewhere."""
    if os.name != "nt":
        return
    import ctypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    descriptor = ctypes.c_void_p()
    if not advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        _OWNER_ONLY_SDDL, 1, ctypes.byref(descriptor), None
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        dacl_security_information = 4
        if not advapi32.SetFileSecurityW(os.fspath(path), dacl_security_information, descriptor):
            error = ctypes.get_last_error()
            if error not in _NO_ACL_SUPPORT:  # such volumes have no permissions at all
                raise ctypes.WinError(error)
    finally:
        ctypes.windll.kernel32.LocalFree(descriptor)


def make_private_dir(path: str | os.PathLike[str]) -> None:
    """``mkdir -p`` with mode 0o700; like POSIX, only a newly created leaf is restricted."""
    path = Path(path)
    created = not path.is_dir()
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if created:
        restrict_to_owner(path)
