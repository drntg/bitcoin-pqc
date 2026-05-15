# Experimental PQC Integration

This repository contains a research fork that adds an experimental PQC-backed
spend path using a native `witness v2` / `32-byte` output format.

This document explains what the experiment changes, what it intentionally does
not try to solve, and how to evaluate it safely.

## What This Fork Changes

The fork adds four distinct layers:

1. `crypto/pqc.*`
- canonical PQC scheme registry keyed by stable `pqc_scheme_id`
- scheme-driven signing/verification/keygen API
- dummy SHA256 scheme for integration testing
- optional `liboqs` implementation support for the exact Dilithium, Falcon, MAYO, and SPHINCS+ schemes named by the registry

2. script / consensus path
- new interpreter logic for native witness v2 / 32-byte PQC spends
- reuse of Taproot key-path Schnorr and sighash semantics
- versioned PQC commitment envelope bound into the TapTweak

3. mempool / policy path
- policy exception allowing this specific witness v2 form when activated
- witness standardness limits for PQC stack items

4. wallet / RPC path
- `getnewpqcaddress`
- `spendpqc`
- persistence of PQC metadata keyed by witness program `Q`

## Default Behavior

Experimental PQC code paths are always compiled in this research fork.
Experimental wallet RPCs (`getnewpqcaddress`, `spendpqc`) are always registered.
- PQC code paths are compiled
- behavior still remains inactive until runtime activation is reached

Runtime activation is disabled by default even though the PQC code is compiled in.

Runtime activation is currently intended for regtest use.

Example:

```bash
bitcoind -regtest -testactivationheight=pqc@1
```

What activation changes:

- mempool policy accepts the specific PQC witness v2 prevout type
- mempool script checks enable `SCRIPT_VERIFY_EXPERIMENTAL_PQC`
- block validation enables `SCRIPT_VERIFY_EXPERIMENTAL_PQC`

Without activation:

- PQC wallet RPCs can still construct addresses and spends
- unknown witness v2 outputs stay on the default forward-compatible path
- policy continues to reject these spends as non-standard

## Why This Is Fork-Breaking

This is not just a wallet extension.

The fork changes consensus-relevant script validation by adding new semantics
for one class of witness v2 programs. That means:

- blocks accepted by this fork can be rejected by upstream Bitcoin Core
- this is a consensus fork relative to upstream behavior
- it is suitable for research networks, not mainnet deployment

For a real Bitcoin deployment path, this would require:

- a full BIP-level specification
- activation design
- extensive review
- compatibility analysis
- broad ecosystem support

## Relationship To Taproot

The design deliberately reuses part of the Taproot model:

- output program is a 32-byte x-only pubkey `Q`
- spend uses BIP340 Schnorr verification against `Q`
- sighash path reuses Taproot key-path semantics
- PQC data are committed through a TapTweak-like commitment value

What is new:

- witness version `2` instead of `1`
- extra witness items carrying PQC metadata and PQC signature
- additional PQC verification over the same sighash

This makes the experiment easier to implement and compare against Taproot, but
it is still custom consensus behavior.

## Canonical Scheme Model

`pqc_scheme_id` is a repository-level protocol identifier.

The canonical scheme registry in `src/crypto/pqc.*` is the single source of truth
for:

- scheme meaning
- public-key, secret-key, and signature length limits
- fixed-length versus variable-length signature semantics
- exact backend symbol used for OQS-backed schemes
- which implementation family a scheme uses

There is no public runtime backend-selection API anymore. The code is
scheme-driven: the selected `pqc_scheme_id` determines the implementation family
through the canonical registry.

`liboqs` runtime metadata are used only as a validation check that the runtime
implementation still matches the repository's canonical scheme definition. They
are not treated as protocol truth.

## Cryptographic Scope

Current schemes:

- `dummy-sha256`
  - not real PQC
  - repository-defined integration-test scheme
- optional OQS-backed canonical schemes
  - `dilithium2`
  - `falcon-512`
  - `mayo-1`
  - `sphincs-sha2-128f-simple`
  - real signature-scheme integration with exact repo-defined scheme meaning

Important limitation:

- the wallet currently persists PQC secret key bytes directly as experimental
  metadata
- this is acceptable for a research fork, but not a finished production wallet
  design

## Current Validation Split

### Consensus

Consensus currently lives in the interpreter path and checks:

- witness structure
- tweak relation
- Schnorr signature
- PQC signature

### Policy

Policy currently checks:

- whether this witness v2 form is allowed in mempool policy at the next height
- whether witness stack sizes and lengths stay within bounded limits
- whether annexed PQC spends are rejected as non-standard

### Wallet

Wallet RPCs handle:

- address construction
- metadata persistence
- sighash/signature assembly
- transaction broadcast

Wallet and PSBT paths carry `pqc_scheme_id` explicitly and construct the same
versioned commitment envelope as the interpreter path.

## Commitment Envelope

The committed TapTweak value is no longer the older narrow construction based on
a scheme byte plus a public-key hash.

The canonical commitment model is a fixed-width versioned envelope containing:

- `commitment_version`
- `scheme_id`
- `flags`
- `extension_root_present`
- `key_commitment`
- `extension_root`

The technical wire format lives in `doc/pqc-spec.md`, and implementation/tests
serialize the same envelope structure directly.

This split matters for the thesis because wallet success is not the same thing
as consensus validity, and policy acceptability is a third layer again.

## Current Automated Validation

The branch currently has automated coverage in these layers:

- crypto scheme tests in `src/test/pqc_tests.cpp`
- policy gating test in `src/test/transaction_tests.cpp`
- wallet metadata reload test in `src/wallet/test/wallet_tests.cpp`
- end-to-end functional coverage in `test/functional/wallet_pqc.py`

The functional test currently verifies:

- RPC availability before activation
- policy-level reject cases before activation
- wallet-level reject cases
- OQS-backed address generation
- funding and confirmation
- restart safety
- successful `spendpqc`
- witness structure and observed OQS witness sizes
- confirmation in a mined block

The PQC unit tests additionally verify:

- the scheme-driven architecture
- the canonical scheme registry contents
- rejection of runtime metadata mismatches
- absence of silent cross-scheme fallback
- versioned commitment envelope serialization

## What Is Still Missing

The experiment is not finished just because the happy path works.

Still missing or incomplete:

- fuzzing of the witness parser / verifier path
- repeated report-grade benchmark results and tighter integration of the existing
  benchmark pipeline into the primary PQC design write-up
- formal write-up of tradeoffs against upstream-compatible alternatives
- stronger wallet hardening around corruption and crash scenarios

## Practical Evaluation Workflow

Recommended workflow after each PQC-related change:

1. build the tree normally
2. verify upstream behavior remains unchanged
3. if available, verify `liboqs` detection and the OQS-backed paths
4. run targeted unit tests
5. run targeted wallet tests
6. run `test/functional/wallet_pqc.py`
7. record any witness size or performance changes

Example targeted checks:

```bash
./build-pqc/bin/test_bitcoin --run_test=pqc_tests --catch_system_errors=no
./build-pqc/bin/test_bitcoin --run_test=wallet_tests/LoadPQCMetadata --catch_system_errors=no
python3 test/functional/wallet_pqc.py --configfile build-pqc/test/config.ini
```

The `pqc` name is handled by the same buried-deployment override path as `segwit`, `csv`, or `cltv`.

## Build

```bash
cmake -S . -B build
cmake --build build -j
```

## Scope and risk

This is a research fork and is not intended for Bitcoin mainnet deployment.

Current PQC cryptography in `src/crypto/pqc.*` is a research integration and
must still be treated as experimental even when `liboqs` is available.

## Baseline validation checklist

Run this checklist after each PQC-related change:

1. Build and run unit/functional tests.
2. Run targeted PQC tests plus full regression tests.
3. Verify non-PQC transaction behavior remains unchanged on equivalent chains.

## liboqs backends (auto-detected)

```bash
cmake -S . -B build
```

If `liboqs` headers/library are found, OQS-backed canonical schemes are enabled
automatically when the exact backend symbols and runtime metadata match the
registry. If not found, build continues and only the repository-defined dummy
scheme remains available.

## Positioning For The Thesis

The correct way to present this work is:

- as a research fork
- with explicit consensus changes
- with a conservative comparison against upstream Bitcoin design principles
- with measurements and reject-case coverage, not just a demo transaction

The strongest thesis framing is not "I added PQC to Bitcoin Core".
It is:

- "I implemented and evaluated an experimental PQC witness design in a Bitcoin
  Core research fork, while isolating consensus, policy, and wallet changes and
  measuring their effects."
