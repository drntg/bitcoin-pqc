# PQC Witness v2 Mini-Spec (Experimental)

This document describes the experimental PQC spend format implemented in this
repository after the protocol-scheme and commitment-envelope redesign.

It is still a fork-local research design, not a BIP proposal.

## Status

- Research-only.
- Not activated in upstream Bitcoin Core.
- Always compiled in this research fork.
- Runtime activation required on regtest via
  `-testactivationheight=pqc@<height>`.

## Activation

Runtime gate:

```bash
bitcoind -regtest -testactivationheight=pqc@<height>
```

Activation effects:

- mempool standardness accepts native `witness v2` / `32-byte` PQC prevouts
- mempool script checks add `SCRIPT_VERIFY_EXPERIMENTAL_PQC`
- block validation enforces `SCRIPT_VERIFY_EXPERIMENTAL_PQC`
- wallet RPCs remain available, but relay/mining acceptance still depends on
  activation

## Output Form

The locking output is a native non-P2SH witness program:

- witness version: `2`
- witness program length: `32`
- witness program bytes: x-only pubkey `Q`

`Q` is a Taproot-style tweak of an internal x-only pubkey `P` using a 32-byte
PQC commitment value.

## Canonical Protocol Scheme IDs

`pqc_scheme_id` is a stable protocol identifier defined by this repository. It is
not a build-dependent alias into `liboqs`.

Unknown ids are rejected.

### Canonical Scheme Table

| scheme_id | scheme_name | precise meaning | exact backend symbol | pubkey | seckey | signature |
| --- | --- | --- | --- | --- | --- | --- |
| `0x01` | `dummy-sha256` | Repository-defined dummy scheme: `sig = SHA256("PQC-DUMMY" \|\| key \|\| msg)` and secret key bytes must equal public key bytes | `dummy-sha256` | `1..64` | `1..64` | fixed `32` |
| `0x10` | `dilithium2` | Exact `liboqs` Dilithium2 scheme | `Dilithium2` | fixed `1312` | fixed `2528` | fixed `2420` |
| `0x11` | `falcon-512` | Exact `liboqs` Falcon-512 scheme | `Falcon-512` | fixed `897` | fixed `1281` | variable `1..752` |
| `0x12` | `mayo-1` | Exact `liboqs` MAYO-1 scheme | `MAYO-1` | fixed `1168` | fixed `24` | fixed `321` |
| `0x13` | `sphincs-sha2-128f-simple` | Exact `liboqs` SPHINCS+-SHA2-128f-simple scheme | `SPHINCS+-SHA2-128f-simple` | fixed `32` | fixed `64` | fixed `17088` |

Rules:

- There is no silent fallback between different schemes.
- There is no public runtime backend-selection API; scheme execution is derived
  from this canonical table.
- `0x10` is not an alias for `ML-DSA-44`.
- `0x11` is not an alias for `Falcon-padded-512`.
- `0x13` is not an alias for `SPHINCS+-SHAKE-128f-simple`.
- If the exact backend symbol is missing, disabled, or its runtime metadata do
  not match the canonical table, the scheme is treated as
  `unsupported/unavailable`.

## Runtime Validation Against `liboqs`

`liboqs` runtime metadata are not source of truth.

For OQS-backed schemes the implementation validates that runtime metadata match
the canonical table before using the scheme:

- `method_name` must equal the exact backend symbol in the table
- `length_public_key` must equal the canonical public key length
- `length_secret_key` must equal the canonical secret key length
- `length_signature` must equal the canonical signature max length

If any check fails, the scheme is rejected as unavailable.

`pqc::GetLimits()` returns the repository-level canonical limits for schemes that
pass that availability check. It does not derive protocol truth from
`OQS_SIG->length_*`.

## Witness Format

Only key-path style spends are defined for this experimental witness v2 form.

Exact witness stack size after annex handling: `6`

Items:

1. `schnorr_sig`
2. `internal_key`
3. `parity`
4. `pqc_scheme_id`
5. `pqc_pubkey`
6. `pqc_signature`

Field rules:

1. `schnorr_sig`
- BIP340/BIP341 Schnorr signature
- validated against witness program `Q`

2. `internal_key`
- 32-byte x-only pubkey `P`

3. `parity`
- exactly 1 byte
- must be `0x00` or `0x01`

4. `pqc_scheme_id`
- exactly 1 byte
- must map to a canonical scheme that is available in the current runtime

5. `pqc_pubkey`
- canonical public key byte encoding for the selected scheme
- length must satisfy canonical `pqc::GetLimits(scheme_id)`

6. `pqc_signature`
- scheme-native signature bytes
- length must satisfy canonical `pqc::GetLimits(scheme_id)`

Annex:

- not supported for this spend type
- consensus path initializes annex state as absent
- policy rejects annexed spends as non-standard

## Commitment Construction

The commitment is:

`TaggedHash("PQCCommit", commitment_payload)`

where `commitment_payload` is a fixed-width versioned envelope.

### Commitment Payload Format

Serialized payload size: `68` bytes.

| offset | size | field | meaning |
| --- | --- | --- | --- |
| 0 | 1 | `commitment_version` | current value `0x01` |
| 1 | 1 | `scheme_id` | stable PQC protocol scheme id |
| 2 | 1 | `flags` | reserved flag namespace, currently must be `0x00` in normal spends |
| 3 | 1 | `extension_root_present` | `0x00` = absent, `0x01` = present |
| 4 | 32 | `key_commitment` | hash of the canonical public key encoding |
| 36 | 32 | `extension_root` | optional 32-byte extension/fallback root; all-zero when absent |

Semantics:

- `commitment_version` is independent from `scheme_id`
- versioning is not hidden inside `scheme_id`
- `flags` has a fixed serialization position even though all bits are currently
  reserved
- `extension_root_present` is encoded explicitly
- when `extension_root_present = 0x00`, `extension_root` is serialized as 32
  zero bytes
- when `extension_root_present = 0x01`, `extension_root` must be exactly 32
  bytes

### `key_commitment`

`key_commitment` is defined as:

`SHA256(key_encoding_version || pubkey_len_be32 || pqc_pubkey)`

with:

- `key_encoding_version = 0x00`
- `pubkey_len_be32` = 4-byte big-endian public key length
- `pqc_pubkey` = canonical raw public key bytes for the chosen scheme

This commits to the public key bytes and leaves space for future public-key
encoding revisions without consuming new scheme ids.

### What Exactly Is Committed

The 32-byte commitment bound into the TapTweak commits to:

- commitment envelope version
- stable `scheme_id`
- reserved flags namespace
- whether an extension root is present
- the canonical public key commitment
- the extension root value when present

Current spends set:

- `commitment_version = 0x01`
- `flags = 0x00`
- `extension_root_present = 0x00`
- `extension_root = 32 * 0x00`

## Why This Envelope Is Better

The old model only committed:

`algo_id || SHA256(pqc_pubkey)`

The new envelope is better because it:

- separates scheme identity from commitment-format versioning
- commits to a structured namespace instead of ad-hoc concatenation
- reserves explicit space for future flags
- reserves explicit space for an optional fallback/extension root
- defines `key_commitment` as a hash of a canonical public key encoding, which
  gives a cleaner path for future encoding changes
- remains independent of local `liboqs` build choices

## Signature Message

This experiment still reuses Taproot key-path sighash semantics.

The validation path computes the message using:

- `SigVersion::TAPROOT`
- Taproot Schnorr sighash logic

The wallet/PSBT signing path prepares precomputed data through:

- `PrecomputedTransactionData::InitPqcTaproot(...)`

## Consensus Validation Rules

When `SCRIPT_VERIFY_EXPERIMENTAL_PQC` is active, the interpreter enforces the
following for native `witness v2` / `32-byte` / non-P2SH spends:

1. witness stack size must be exactly `6`
2. Schnorr signature must validate against `Q`
3. `internal_key` must be 32 bytes
4. `parity` must be one byte and equal to `0x00` or `0x01`
5. `pqc_scheme_id` must be a canonical available scheme
6. `pqc_pubkey` length must satisfy canonical scheme limits
7. `pqc_signature` length must satisfy canonical scheme limits
8. `commit = TaggedHash("PQCCommit", commitment_payload)` must satisfy
   `Q == tweak(P, commit)`
9. PQC signature must verify over the same Taproot sighash

## Policy Rules

Policy is intentionally stricter and separate from consensus.

For active PQC policy, native `witness v2` / `32-byte` spends must satisfy:

- no annex
- exactly 6 witness items
- `internal_key` length = 32
- `parity` length = 1
- `pqc_scheme_id` length = 1
- `pqc_pubkey` length within canonical `pqc::GetLimits(scheme_id)`
- `pqc_signature` length within canonical `pqc::GetLimits(scheme_id)`

## Wallet / PSBT Semantics

Wallet RPCs and PSBT proprietary fields carry `pqc_scheme_id`, not a
build-dependent backend alias.

The wallet and PSBT flows:

- use the canonical scheme registry for length checks
- refuse schemes that are known but unavailable
- derive the tweaked output key from the new versioned commitment envelope

## Upgrade Path

This redesign is still minimal, but the upgrade story is cleaner than before:

- `commitment_version` gives an explicit namespace for future payload revisions
- `key_commitment` has its own public-key encoding version inside the hashed
  preimage
- `flags` reserves additional semantics without overloading `scheme_id`
- `extension_root_present` + `extension_root` reserve space for optional
  fallback or extension commitments

What remains intentionally unchanged in this fork:

- witness version `2`
- fixed 6-item witness format
- no annex
- no script path
- no validation-cost pricing model for expensive PQC verification
