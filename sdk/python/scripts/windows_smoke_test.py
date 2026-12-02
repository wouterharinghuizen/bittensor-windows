"""End-to-end smoke test for ``btcli`` on native Windows (no WSL).

Covers the paths that break on Windows: keyfile writes, password-encrypted
coldkeys, config/address-book JSON IO, CLI start-up, and (with ``--network``)
a live finney query over the asyncio websocket transport.

Everything runs against a throwaway wallet directory and config file, so the
real ``~/.bittensor`` is never touched.

    python scripts/windows_smoke_test.py            # offline
    python scripts/windows_smoke_test.py --network  # also query finney
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile

PASSWORD = "Smoke-test-only-Passw0rd!"


def step(message: str) -> None:
    print(f"\n=== {message}", flush=True)


def btcli(env: dict[str, str], *args: str, stdin: str | None = None) -> str:
    """Run btcli; global flags (--json, --yes, --network) go before the subcommand."""
    print("$ btcli " + " ".join(args), flush=True)
    proc = subprocess.run(
        [sys.executable, "-m", "bittensor.cli.main", *args],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=300,
    )
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr, file=sys.stderr)
        raise SystemExit(f"btcli {' '.join(args)} exited with {proc.returncode}")
    return proc.stdout


def main() -> None:
    # This script's own log output goes to a cp1252 pipe on CI runners. btcli
    # itself is run without PYTHONIOENCODING on purpose, so its UTF-8 output
    # handling is what gets tested.
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    tmp = tempfile.mkdtemp(prefix="btcli-win-smoke-")
    try:
        env = dict(os.environ)
        env.update(
            {
                "BT_WALLET_PATH": os.path.join(tmp, "wallets"),
                "BT_WALLET": "smoke",
                "BT_WALLET_HOTKEY": "default",
                "BTCLI_CONFIG": os.path.join(tmp, "config.json"),
                "BTCLI_PROXIES_PATH": os.path.join(tmp, "proxies.json"),
                "BTCLI_ADDRESSES_PATH": os.path.join(tmp, "addresses.json"),
                "BTCLI_MULTISIGS_PATH": os.path.join(tmp, "multisigs.json"),
            }
        )
        password_file = os.path.join(tmp, "password.txt")
        with open(password_file, "w", encoding="utf-8") as handle:
            handle.write(PASSWORD)

        step("btcli --version / --help")
        print(btcli(env, "--version").strip())
        btcli(env, "--help")

        step("wallet create (unencrypted coldkey)")
        btcli(env, "--yes", "wallet", "create", "--no-password", "--n-words", "12")
        coldkeypub = os.path.join(tmp, "wallets", "smoke", "coldkeypub.txt")
        assert os.path.isfile(coldkeypub), coldkeypub

        step("wallet create (password-encrypted coldkey, password piped on stdin)")
        enc_env = dict(env, BT_WALLET="smoke_enc")
        btcli(
            enc_env, "--yes", "wallet", "create", "--n-words", "12",
            stdin=f"{PASSWORD}\n{PASSWORD}\n",
        )

        enc_env["BT_WALLET_PASSWORD_FILE"] = password_file

        step("wallet sign with the encrypted coldkey (unlocked from a password file)")
        signed = json.loads(
            btcli(enc_env, "--json", "--yes", "wallet", "sign", "--message", "windows ✓")
        )
        print(signed)
        # Rich output through a pipe: the TAO symbol must survive.
        out = btcli(env, "wallet", "list", "--offline")
        print("plain listing bytes ok:", len(out.encode("utf-8")))

        step("wallet list --offline --json")
        listing = btcli(env, "--json", "wallet", "list", "--offline")
        parsed = json.dumps(json.loads(listing))
        assert "smoke" in parsed and "smoke_enc" in parsed, listing

        if "--network" in sys.argv:
            step("subnets list on finney (asyncio + websockets)")
            data = json.loads(btcli(env, "--json", "--network", "finney", "subnets", "list"))
            print("subnets payload keys:", list(data)[:5] if isinstance(data, dict) else len(data))

        print("\nAll Windows smoke tests passed.")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
