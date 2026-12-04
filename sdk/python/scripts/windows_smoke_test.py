"""End-to-end smoke test for ``btcli`` on native Windows (no WSL).

Drives the installed btcli through the paths that differ on Windows: keyfile
ACLs, password-encrypted coldkeys unlocked from a pipe, a file and the
per-key env var, UTF-8 through redirected streams, the bridge daemon
lifecycle, the private clipboard and (with ``--network``) a live finney query.

Everything runs against a throwaway directory, so the real ``~/.bittensor``
is never touched.

    python scripts/windows_smoke_test.py            # offline
    python scripts/windows_smoke_test.py --network  # also query finney
"""

from __future__ import annotations

import ctypes
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

from bittensor.cli import secrets
from bittensor.extension import session
from bittensor.keyfiles import Keyfile
from bittensor.sp_core import encode_password_for_environment

PASSWORD = "Smoke-test pässwörd τ"  # non-ASCII: piped and typed must agree


def step(message: str) -> None:
    print(f"\n=== {message}", flush=True)


def btcli(env: dict[str, str], *args: str, stdin: str | None = None, ok: bool = True) -> str:
    """Run btcli; global flags (--json, --yes, --network) go before the subcommand."""
    print("$ btcli " + " ".join(args), flush=True)
    proc = subprocess.run(
        [sys.executable, "-m", "bittensor.cli.main", *args],
        input=(stdin or "").encode("utf-8"),
        capture_output=True,
        env=env,
        timeout=300,
    )
    out = proc.stdout.decode("utf-8")  # strict: btcli must emit valid UTF-8
    if (proc.returncode == 0) != ok:
        print(out, proc.stderr.decode("utf-8", "replace"), sep="\n", file=sys.stderr)
        raise SystemExit(f"btcli {' '.join(args)} exited with {proc.returncode}")
    return out


def assert_owner_only(path: str) -> None:
    """The ACL must be protected (no inherited entries) and hold only owner and SYSTEM."""
    acl = subprocess.run(["icacls", path], capture_output=True, text=True, check=True).stdout
    entries = [line for line in acl.splitlines() if ":(" in line]
    assert len(entries) == 2 and not any("(I)" in e for e in entries), acl


def main() -> None:
    # This script's own log goes to a cp1252 pipe on CI runners. btcli runs
    # without PYTHONIOENCODING on purpose, so its own UTF-8 handling is tested.
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    tmp = tempfile.mkdtemp(prefix="btcli-win-smoke-")
    try:
        # Make the parent readable by all local users, as C:\ or a second drive
        # is, so the test proves keys don't merely inherit a private profile ACL.
        subprocess.run(
            ["icacls", tmp, "/grant", "*S-1-5-32-545:(OI)(CI)RX"], check=True, capture_output=True
        )
        wallets = os.path.join(tmp, "wallets")
        env = dict(
            os.environ,
            BT_WALLET_PATH=wallets,
            BT_WALLET="smoke",
            BT_WALLET_HOTKEY="default",
            BTCLI_CONFIG=os.path.join(tmp, "config.json"),
            BTCLI_PROXIES_PATH=os.path.join(tmp, "proxies.json"),
            BTCLI_ADDRESSES_PATH=os.path.join(tmp, "addresses.json"),
            BTCLI_MULTISIGS_PATH=os.path.join(tmp, "multisigs.json"),
        )
        password_file = os.path.join(tmp, "password.txt")
        # With a byte order mark, as Windows PowerShell 5.1 and older Notepad write it.
        with open(password_file, "w", encoding="utf-8-sig") as handle:
            handle.write(PASSWORD)

        step("btcli --version / --help")
        print(btcli(env, "--version").strip())
        btcli(env, "--help")

        step("wallet create (unencrypted) -> owner-only ACLs")
        btcli(env, "--yes", "wallet", "create", "--no-password", "--n-words", "12")
        for path in ("smoke", "smoke/coldkey", "smoke/coldkeypub.txt", "smoke/hotkeys/default"):
            assert_owner_only(os.path.join(wallets, path))

        step("wallet create (encrypted, non-ASCII password piped on stdin)")
        enc_env = dict(env, BT_WALLET="smoke_enc")
        btcli(
            enc_env,
            "--yes",
            "wallet",
            "create",
            "--n-words",
            "12",
            stdin=f"{PASSWORD}\n{PASSWORD}\n",
        )
        coldkey = Keyfile(os.path.join(wallets, "smoke_enc", "coldkey"))
        assert coldkey.is_encrypted(), "coldkey was written unencrypted"

        step("unlock: piped password, password file, BT_PW_ env var; and verify")
        sign = ("--json", "--yes", "wallet", "sign", "--message", "windows ✓")
        signed = json.loads(btcli(enc_env, *sign, stdin=f"{PASSWORD}\n"))
        btcli(dict(enc_env, BT_WALLET_PASSWORD_FILE=password_file), *sign)
        name = coldkey.env_var_name()
        btcli(dict(enc_env, **{name: encode_password_for_environment(name, PASSWORD)}), *sign)
        verified = btcli(
            env,
            "--json",
            "wallet",
            "verify",
            "--message",
            "windows ✓",
            "--signature",
            signed["signed_message"],
            "--ss58",
            signed["signer_address"],
            "--crypto-type",
            "sr25519",
        )
        assert json.loads(verified)["valid"] is True, verified

        step("no password source and empty stdin fails fast instead of hanging")
        btcli(enc_env, *sign, ok=False)  # stdin is an empty pipe, so EOF

        step("wallet list through a pipe (rich output) and as JSON")
        assert "smoke_enc" in btcli(env, "wallet", "list", "--offline")
        listing = json.dumps(json.loads(btcli(env, "--json", "wallet", "list", "--offline")))
        assert "smoke" in listing and "smoke_enc" in listing, listing

        step("extension bridge daemon: start, detect, stop")
        os.environ["BITTENSOR_EXTENSION_BRIDGE_PID"] = os.path.join(tmp, "bridge.pid")
        os.environ["BITTENSOR_EXTENSION_BRIDGE_TOKEN"] = token = os.path.join(tmp, "bridge.token")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        session.start_bridge_daemon(port=port)
        for _ in range(150):
            if session._read_daemon_pid() and session._port_in_use("127.0.0.1", port):
                break
            time.sleep(0.1)
        pid = session._read_daemon_pid()
        assert pid and session._process_alive(pid), "bridge daemon did not start"
        assert_owner_only(token)
        assert session.stop_bridge_daemon()
        time.sleep(1)
        assert not session._process_alive(pid) and not os.path.exists(token)

        step("clipboard keeps secrets out of history and cloud sync")
        if secrets.copy_to_clipboard("smoke ✓"):
            user32 = ctypes.WinDLL("user32")
            for fmt in secrets._WINDOWS_PRIVATE_FORMATS:
                assert user32.IsClipboardFormatAvailable(user32.RegisterClipboardFormatW(fmt)), fmt
            secrets.copy_to_clipboard("")
        else:
            print("skipped: no clipboard in this (service) session")

        if "--network" in sys.argv:
            step("subnets list on finney (asyncio + websockets)")
            data = json.loads(btcli(env, "--json", "--network", "finney", "subnets", "list"))
            assert data, "empty subnet list"
            print("subnets:", len(data) if isinstance(data, list) else list(data)[:5])

        print("\nAll Windows smoke tests passed.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
