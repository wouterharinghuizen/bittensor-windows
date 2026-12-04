# Security

btcli handles wallet keys and funds, so please report security problems
privately rather than in a public issue.

## Reporting

Use [GitHub's private vulnerability reporting](https://github.com/wouterharinghuizen/bittensor-windows/security/advisories/new)
for this repository. Include the btcli version (`btcli --version`), your
Windows and Python versions, and the steps to reproduce. Never include a
mnemonic, private key or password, not even a test one you still use.

This is a one-person project shared as-is, so there is no response-time
promise, but reports about key handling, the release files or the install
path come first.

## Scope

- **In scope:** the Windows changes in this fork, the CI workflow, the release
  files and their `requirements.txt`, and the dependency audit.
- **Upstream:** problems that also affect Linux or macOS are in the shared
  Bittensor code. Report them to
  [RaoFoundation/subtensor](https://github.com/RaoFoundation/subtensor) as well.

## Verifying what you install

- Install with `pip install --require-hashes` from a release's
  `requirements.txt` (see the README). A file that doesn't match the audited
  hash is refused.
- `gh attestation verify <file> --repo wouterharinghuizen/bittensor-windows`
  confirms that a release file was built by this repository's CI.
- `SHA256SUMS` on each release lists every file's hash.
