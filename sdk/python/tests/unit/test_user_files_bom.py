"""Files a user writes by hand may start with a UTF-8 byte order mark.

Windows PowerShell 5.1 (``Set-Content -Encoding utf8``, ``Out-File``) and older
Notepad add one, and ``str.strip()`` keeps it, so it must be decoded away.
"""

import json

import pytest

from bittensor import config
from bittensor.wallet import Wallet
from bittensor.wallets import resolve_wallet_password

BOM = "﻿"


@pytest.fixture(autouse=True)
def _no_password_env(monkeypatch):
    for name in ("BT_WALLET_PASSWORD", "BT_WALLET_PASSWORD_FILE"):
        monkeypatch.delenv(name, raising=False)


@pytest.mark.parametrize("prefix", ["", BOM])
def test_password_file_with_or_without_bom(tmp_path, prefix):
    password_file = tmp_path / "password.txt"
    password_file.write_text(f"{prefix}pässwörd τ\r\n", encoding="utf-8")
    wallet = Wallet("w", path=str(tmp_path / "wallets"))

    assert resolve_wallet_password(wallet, password_file=str(password_file)) == "pässwörd τ"


def test_config_file_with_bom(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    path.write_text(BOM + json.dumps({"network": "test"}), encoding="utf-8")
    monkeypatch.setenv("BTCLI_CONFIG", str(path))

    assert config.load().get("network") == "test"
