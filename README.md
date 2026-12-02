# Bittensor for Windows

A fork of the [Bittensor monorepo](https://github.com/RaoFoundation/subtensor)
that runs the Python SDK and **`btcli` natively on Windows — no WSL needed**.

Upstream supports Linux and macOS only: PyPI has no Windows wheel for the
`bittensor-core` Rust extension, and several parts of the SDK assume POSIX.
This fork fixes those parts and builds Windows wheels in CI. Everything else
tracks upstream unchanged.

> [!WARNING]
> **Use at your own risk.** This is a personal project I made for myself and
> share as-is. I don't spend much time reviewing the underlying libraries: I
> scan dependency updates for anything malicious, but I can't guarantee that
> nothing harmful ever slips through. btcli handles wallet keys and funds, so
> please be careful if you use it, and review the code and dependencies
> yourself before trusting it with anything valuable.

## Install on Windows

You need Python 3.10–3.13 (64-bit) from [python.org](https://www.python.org/downloads/windows/).

**From a release (recommended).** Download the two wheels from the latest
[release](https://github.com/wouterharinghuizen/bittensor-windows/releases/latest)
(`bittensor_core-*-win_amd64.whl` and `bittensor-*-py3-none-any.whl`), then:

```powershell
py -m venv $HOME\.bittensor\venv
& $HOME\.bittensor\venv\Scripts\Activate.ps1
pip install .\bittensor_core-*-win_amd64.whl
pip install .\bittensor-*-py3-none-any.whl
btcli --version
```

**From source.** Install [Rust](https://rustup.rs) and the
[Visual Studio Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/)
("Desktop development with C++") plus [Strawberry Perl](https://strawberryperl.com)
(needed to build the vendored OpenSSL), then from a clone of this repository:

```powershell
$env:OPENSSL_SRC_PERL = "C:\Strawberry\perl\bin\perl.exe"
pip install "maturin>=1.7,<2.0"
maturin build --release -m sdk/bittensor-core-py/Cargo.toml --out dist
pip wheel ./sdk/python --no-deps -w dist
pip install (Get-ChildItem dist\bittensor_core-*.whl).FullName
pip install (Get-ChildItem dist\bittensor-*.whl).FullName
```

Check an installation end to end with
`python sdk/python/scripts/windows_smoke_test.py --network`.

## What this fork changes

| Area | Problem on Windows | Fix |
| --- | --- | --- |
| Keyfiles | `os.fchmod` does not exist before Python 3.13, so creating any wallet or key crashed | Skip the chmod; files under the user profile inherit an owner-only ACL |
| Text files | Default encoding is cp1252, so config, keystore and password files with non-ASCII text broke | Read and write as UTF-8 explicitly |
| Piped passwords | `getpass` reads the console, never redirected stdin, so scripted input hung | Read the line from stdin when it is not a terminal |
| Extension bridge | `os.kill(pid, 0)` *terminates* the process on Windows, so the status check killed the bridge; the daemon also stayed tied to the console | Probe with `OpenProcess`/`GetExitCodeProcess`; spawn with `DETACHED_PROCESS` |
| Clipboard | Only macOS/Linux clipboard tools were known | Use `clip.exe` with UTF-16 input |
| Redirected output | Pipes and files default to cp1252, so `btcli … > file` crashed on `τ` | Write stdout/stderr as UTF-8 |
| Per-key password env vars | Names kept the drive colon and `\`, e.g. `BT_PW_C:\…` | Map every separator to `_` (Linux names unchanged) |
| `--extension-browser` | Looked for Linux binaries on PATH, so it always fell back to the default browser | Find the browser via the registry's App Paths |
| Wheels | No `bittensor-core` Windows wheel on PyPI | CI builds the abi3 wheel with MSVC and tests it on CPython 3.10, 3.12 and 3.13 |

Mining and validating are still best done on Linux; this fork targets wallet,
staking, transfer, subnet and governance work from a Windows machine.

## License

Same as upstream: Apache-2.0 (see [LICENSE](./LICENSE)). All upstream history
and authorship are preserved; the Windows changes are separate commits on top.

---

```commandline             _      _
███████╗██╗   ██╗██████╗ ████████╗███████╗███╗   ██╗███████╗ ██████╗ ██████╗
██╔════╝██║   ██║██╔══██╗╚══██╔══╝██╔════╝████╗  ██║██╔════╝██╔═══██╗██╔══██╗
███████╗██║   ██║██████╔╝   ██║   █████╗  ██╔██╗ ██║███████╗██║   ██║██████╔╝
╚════██║██║   ██║██╔══██╗   ██║   ██╔══╝  ██║╚██╗██║╚════██║██║   ██║██╔══██╗
███████║╚██████╔╝██████╔╝   ██║   ███████╗██║ ╚████║███████║╚██████╔╝██║  ██║
╚══════╝ ╚═════╝ ╚═════╝    ╚═╝   ╚══════╝╚═╝  ╚═══╝╚══════╝ ╚═════╝ ╚═╝  ╚═╝

```

# Subtensor

[![CodeQL](https://github.com/RaoFoundation/subtensor/actions/workflows/github-code-scanning/codeql/badge.svg)](https://github.com/RaoFoundation/subtensor/actions)
[![Discord Chat](https://img.shields.io/discord/308323056592486420.svg)](https://discord.gg/bittensor)

The Bittensor monorepo. It contains the **subtensor** chain (a Substrate-based
blockchain), the **Python SDK and `btcli`**, the **documentation**, and the
**website** that renders it — all in one place so a single change can be
validated end-to-end before it ships.

**Full documentation:** [bittensor.com/docs](https://bittensor.com/docs)

That site is the source of truth for using Bittensor: install, wallets,
staking, subnets, EVM, every transaction and query, error codes, and
contributor guides. The markdown lives in [`docs/`](./docs/) and is published
by [`website/`](./website/).

## What Bittensor is

Bittensor is an open network where independent **subnets** produce digital
commodities — compute, inference, storage, prediction — and the chain pays
participants in **TAO** in proportion to the value they contribute. **Miners**
produce, **validators** score, **subnet owners** define incentive mechanisms,
and **stakers** back validators.

The **subtensor** chain is the trust layer: it runs consensus, records subnet
and neuron state, handles staking and emissions, and moves value. Work itself
happens off-chain inside subnets; the chain coordinates and pays for it.
Subtensor also exposes a full **EVM** (Frontier) and **ink!/wasm** smart
contracts alongside native Substrate extrinsics.

## What's in this repo

| Area | Path | What it is |
|------|------|------------|
| Chain runtime | [`pallets/`](./pallets/), [`runtime/`](./runtime/) | FRAME pallets and the composed runtime. `pallets/subtensor/` is the core (staking, subnets, emissions, weights). |
| Node | [`node/`](./node/) | The `node-subtensor` binary: networking, RPC, chain specs. |
| EVM | [`precompiles/`](./precompiles/) | Precompiles that expose substrate functionality to EVM contracts. |
| Wasm contracts | [`chain-extensions/`](./chain-extensions/), [`ink-contract/`](./ink-contract/) | Chain extensions and ink! contract sources. |
| Shared Rust | [`common/`](./common/), [`primitives/`](./primitives/), [`support/`](./support/) | Shared types, math primitives, lints, macros, weight tooling. |
| Client core | [`sdk/bittensor-core/`](./sdk/bittensor-core/) | The Rust core for Bittensor clients (keypairs, keyfiles, SCALE codec, extrinsic assembly, RFC-0078 digest, drand timelock, ML-KEM) — built against the same crate revisions as the chain; Python bindings in [`sdk/bittensor-core-py/`](./sdk/bittensor-core-py/). |
| Python SDK | [`sdk/python/`](./sdk/python/) | The `bittensor` package and `btcli` CLI. Generated from chain metadata so reads, writes, and docs cannot drift. |
| Documentation | [`docs/`](./docs/) | Source for bittensor.com/docs. `docs/tx/`, `docs/query/`, and `docs/errors/` are generated — do not hand-edit. |
| Website | [`website/`](./website/) | Yarn + Turbo monorepo; `apps/bittensor-website` renders marketing pages and these docs. |
| Tests | [`ts-tests/`](./ts-tests/), [`clones/`](./clones/), [`eco-tests/`](./eco-tests/) | Moonwall/zombienet integration tests, mainnet-clone regression harness, indexer contract tests. |
| Operations | [`chainspecs/`](./chainspecs/), [`scripts/`](./scripts/), [`Dockerfile`](./Dockerfile) | Chain specs, CI/dev scripts, production and localnet Docker images. |

Deeper map: [Repository layout](https://bittensor.com/docs/internals/repo-layout).

## How the monorepo fits together

A runtime change can break the SDK, the docs, or live mainnet state. This
repo keeps those surfaces in sync:

1. **Metadata-driven SDK.** The Python layer (`bittensor.storage`, `runtime_api`,
   `calls`, `constants`) is emitted from a node's runtime metadata. Hand-written
   **reads** and **intents** sit on top; the CLI (`btcli query …`, `btcli tx …`)
   is generated from the same registries. CI proves every chain call is either
   wrapped by an intent or explicitly marked raw-only.

2. **Docs generated from the same registries.** Transaction, query, and error
   reference pages in `docs/` are built from the SDK catalogs, so
   bittensor.com/docs always matches what `btcli` and `import bittensor` expose.

3. **CI validates the whole stack.** On every PR, Rust checks run alongside a
   [mainnet-clone upgrade](https://bittensor.com/docs/internals/mainnet-clone)
   (your runtime applied to a copy of live state), Python SDK suites, and a docs
   build. Runtime migrations are replayed with try-runtime.

4. **Release train.** Merging to `main` builds the runtime once (deterministic
   srtool build) and promotes it devnet → testnet → mainnet. The SDK and docs
   publish after the chain upgrade lands. See
   [Release process](https://bittensor.com/docs/internals/release-process).

## Where to start

Pick the path that matches what you are doing — the linked docs have the detail.

| You want to… | Start here |
|--------------|------------|
| Install the SDK and run your first query/tx | [Quickstart](https://bittensor.com/docs/quickstart) |
| Use `btcli` or the Python API day-to-day | [CLI](https://bittensor.com/docs/cli) · [SDK README](./sdk/python/README.md) |
| Build an agent on top of the chain | [For agents](https://bittensor.com/docs/agents) · [`/catalog/intents.json`](https://bittensor.com/catalog/intents.json) |
| Understand subnets, TAO, epochs, wallets | [Concepts](https://bittensor.com/docs/concepts/network) |
| Run a local chain for development | [Local development](https://bittensor.com/docs/guides/local-development) |
| Operate a mainnet/testnet node | [Running a node](https://bittensor.com/docs/guides/running-a-node) |
| Develop or change the chain/runtime | [Rust setup](https://bittensor.com/docs/internals/rust-setup) · [Testing](https://bittensor.com/docs/internals/testing) |
| Contribute a PR | [Contributing](https://bittensor.com/docs/internals/contributing) · [CONTRIBUTING.md](./CONTRIBUTING.md) |

### Minimal local chain (Docker)

```bash
docker run --rm --name local_chain \
  -p 9944:9944 -p 9945:9945 \
  ghcr.io/raofoundation/subtensor-localnet:devnet
```

Use `:testnet` for the commit deployed to testnet, `:mainnet` for the commit
running on mainnet, or `:main` for the current main-branch candidate;
`:latest` is an alias for `:main`. The `:devnet`, `:testnet`, and `:mainnet`
tags move only after that commit is verified on the corresponding live
network. Immutable `:sha-<commit>` and `:v<spec_version>` release tags are
also published for reproducible CI.

Then connect with `btcli --network local query is-fast-blocks` or
`bittensor.Client("local")`. See
[local development](https://bittensor.com/docs/guides/local-development)
for building from source, the Alice dev account, and faucet behavior.

### Minimal chain build (from source)

```bash
./scripts/init.sh        # Rust toolchain + wasm target
./scripts/localnet.sh    # build and launch a fast-blocks localnet
```

The node binary is `node-subtensor` (`cargo build --release` →
`./target/release/node-subtensor`). Extrinsic and query reference:
[Transactions](https://bittensor.com/docs/tx) ·
[Queries](https://bittensor.com/docs/query).

### Minimal SDK dev (from this repo)

```bash
cd sdk/python
just sync    # uv environment; builds bittensor-core from ../bittensor-core-py (in sdk/)
just check   # lint, typecheck, unit tests, codegen gates (same as CI)
```

Chain-facing SDK coverage lives in the Rust core e2e suite:
`cargo test -p bittensor-core --test e2e -- --nocapture`. See
[SDK tests](https://bittensor.com/docs/internals/sdk-tests).

## Chain architecture (high level)

```
                    ┌─────────────────────────────────────┐
                    │           node-subtensor            │
                    │  (libp2p, RPC, tx pool, executor)   │
                    └─────────────────┬───────────────────┘
                                      │ executes
                    ┌─────────────────▼───────────────────┐
                    │     node-subtensor-runtime (wasm)     │
                    │  ┌─────────────┐  ┌────────────────┐  │
                    │  │ pallet-     │  │ Frontier EVM   │  │
                    │  │ subtensor   │  │ + precompiles  │  │
                    │  │ + swap,     │  │ + pallet-      │  │
                    │  │   shield,   │  │   contracts    │  │
                    │  │   proxy, …  │  └────────────────┘  │
                    │  └─────────────┘                       │
                    └───────────────────────────────────────┘
```

- **Runtime** (`runtime/src/lib.rs`): composes pallets, defines
  `spec_version`, hosts migrations and runtime APIs.
- **Core pallet** (`pallets/subtensor/`): subnets, registration, staking,
  weights, emissions, delegates, commitments.
- **EVM**: Substrate accounts (ss58) and EVM accounts (h160) are separate
  signing domains on the same chain; precompiles bridge staking and balances
  into Solidity. Guide: [EVM](https://bittensor.com/docs/guides/evm).
- **Networks**: `finney` (mainnet), `test` (testnet), `local` (dev node).
  Public endpoints and lite vs archive nodes:
  [The network](https://bittensor.com/docs/concepts/network).

## Contributing

Open PRs against `main`. Runtime-affecting changes need tests, a `spec_version`
bump (or the `no-spec-version-bump` label), and three positive reviews. Full
lifecycle and release train:
[Contributing](https://bittensor.com/docs/internals/contributing).

## License

See [LICENSE](./LICENSE). Individual crates may declare their own SPDX
identifier in `Cargo.toml` / `pyproject.toml`.

## Community

- [Discord](https://discord.gg/bittensor)
- [GitHub](https://github.com/RaoFoundation/subtensor)
