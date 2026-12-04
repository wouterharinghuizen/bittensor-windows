"""Audit what btcli ships against OSV: known vulnerabilities and malicious packages.

    python sdk/python/scripts/audit_dependencies.py --requirements requirements.txt \
        --requirements .github/ci-tools.txt --cargo-tree tree.txt

``--requirements`` (repeatable) takes pinned requirements files: what is shipped,
and the build tools that run with write access to it. ``--cargo-tree`` is
``cargo tree -p bittensor-core-py -e normal,build --prefix none -f "{p}"``, i.e. the
crates actually compiled into bittensor-core for this platform.

Fails on any malicious-package report, and on any vulnerability not listed in
REVIEWED with the reason the affected code doesn't handle btcli's secrets.
Advisories that only say a crate is unmaintained or deprecated are printed but
don't fail.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.request

OSV = "https://api.osv.dev/v1"

# Advisories in upstream's pinned crates, reviewed for this port. Bumping these
# crates means forking upstream's crypto core, so they are reported upstream.
REVIEWED = {
    "RUSTSEC-2025-0020": "pyo3 PyString::from_object: not called by bittensor-core-py",
    "GHSA-pph8-gcv7-4qj5": "pyo3 PyString::from_object: not called by bittensor-core-py",
    "GHSA-36hh-v3qg-5jq4": "pyo3 PyList/PyTuple iterator nth: not called by bittensor-core-py",
    "RUSTSEC-2026-0177": "pyo3 PyCFunction::new_closure: not called by bittensor-core-py",
    "GHSA-chgr-c6px-7xpp": "pyo3 PyCFunction::new_closure: not called by bittensor-core-py",
    "RUSTSEC-2026-0386": "tokio AsyncFd: Unix-only API, unused",
    "RUSTSEC-2026-0620": "curve25519-dalek AVX-512 backend: needs nightly, not compiled",
    "RUSTSEC-2026-0204": "crossbeam-epoch fmt::Pointer on invalid pointers: never formatted",
    "RUSTSEC-2026-0387": (
        "crypto-bigint timing, via sp-core's k256: with std, sp-core signs and derives "
        "ECDSA keys with the C secp256k1 library; its k256 paths are no_std (Wasm) only"
    ),
}


def _post(path: str, payload: dict) -> dict:
    request = urllib.request.Request(
        f"{OSV}/{path}", json.dumps(payload).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def _get(path: str) -> dict:
    with urllib.request.urlopen(f"{OSV}/{path}", timeout=60) as response:
        return json.load(response)


def packages(requirements: list[str], cargo_tree: str) -> set[tuple[str, str, str]]:
    found = set()
    for path in requirements:
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                if match := re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;\\]+)", line):
                    found.add(("PyPI", *match.groups()))
    with open(cargo_tree, encoding="utf-8") as handle:
        for line in handle:
            line = line.replace("(*)", "").replace("(proc-macro)", "").strip()
            if match := re.fullmatch(r"(\S+) v(\S+)", line):  # git/path sources keep a "(…)"
                found.add(("crates.io", *match.groups()))
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--requirements", action="append", required=True)
    parser.add_argument("--cargo-tree", required=True)
    args = parser.parse_args()

    deps = sorted(packages(args.requirements, args.cargo_tree))
    print(f"auditing {len(deps)} packages against OSV")
    hits: dict[str, list[str]] = {}
    for start in range(0, len(deps), 500):
        chunk = deps[start : start + 500]
        queries = [{"package": {"ecosystem": e, "name": n}, "version": v} for e, n, v in chunk]
        results = _post("querybatch", {"queries": queries})["results"]
        for (ecosystem, name, version), result in zip(chunk, results):
            for vuln in result.get("vulns", []):
                hits.setdefault(vuln["id"], []).append(f"{ecosystem} {name} {version}")

    failed = False
    for vuln_id, where in sorted(hits.items()):
        detail = _get(f"vulns/{vuln_id}")
        informational = {
            (affected.get("database_specific") or {}).get("informational")
            for affected in detail.get("affected", [])
        }
        ids = [vuln_id, *(detail.get("aliases") or [])]
        if any(i.startswith("MAL-") for i in ids):
            verdict, failed = "MALICIOUS", True
        elif vuln_id in REVIEWED:
            verdict = f"reviewed: {REVIEWED[vuln_id]}"
        elif informational & {"unmaintained", "deprecated"}:
            verdict = f"note: {', '.join(sorted(informational - {None}))}"
        else:
            verdict, failed = "FAIL: unreviewed", True
        print(f"{vuln_id:22} {', '.join(where)}\n    {detail.get('summary', '')}\n    -> {verdict}")
        if verdict.startswith(("FAIL", "MALICIOUS")) and os.getenv("GITHUB_ACTIONS"):
            # Annotations show on the run page, unlike logs, without signing in.
            print(f"::error title={vuln_id}::{', '.join(where)}: {detail.get('summary', '')}")
    print("audit FAILED" if failed else "audit passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
