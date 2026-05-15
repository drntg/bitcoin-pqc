# PQC Design Audit Memo

## Scope

Reviewed after the redesign:

- `doc/pqc-spec.md`
- `src/crypto/pqc.h`
- `src/crypto/pqc.cpp`
- `src/script/interpreter.h`
- `src/script/interpreter.cpp`
- `src/policy/policy.cpp`
- `src/psbt.cpp`
- `src/wallet/rpc/pqc.cpp`
- `src/test/pqc_tests.cpp`
- `test/functional/wallet_pqc.py`

## Bottom Line

The redesign fixes two of the sharpest protocol-structure problems in the
original branch:

1. `pqc_algo_id` is no longer a build-dependent alias into `liboqs`
2. the PQC commitment is no longer the narrow `algo_id || SHA256(pubkey)` model

That is a real improvement. It moves the branch from "backend-dependent
prototype plumbing" toward "cleaner research candidate framing".

It does not solve the larger open issues around witness-version rationale,
resource pricing, or long-term deployment.

## Original Problems

### 1. Build-dependent meaning of the suite byte

Before the redesign, the 1-byte field in the witness behaved like a local
backend selector:

- `0x10` could resolve to `Dilithium2` or `ML-DSA-44`
- `0x11` could resolve to `Falcon-512` or `Falcon-padded-512`
- `0x13` could resolve to different SPHINCS+ families
- length limits came from local `OQS_SIG->length_*`

That meant the protocol meaning of the byte was not stable across builds.

### 2. Commitment envelope too narrow

Before the redesign, the committed value was effectively:

`TaggedHash("PQCCommit", algo_id || SHA256(pqc_pubkey))`

That did bind the revealed PQC public key to the output key `Q`, but it lacked:

- explicit commitment versioning
- explicit suite namespace separation
- reserved flags
- an optional fallback/extension root
- a clean path for future public-key encoding changes

## New Mitigations

### 1. Canonical suite registry

The repository now defines an explicit canonical suite table.

Each suite definition fixes:

- `suite_id`
- canonical `suite_name`
- precise suite meaning
- exact backend symbol
- canonical public key length
- canonical secret key length
- canonical signature length or range
- whether the signature is fixed-length

The implementation now:

- uses canonical repo-level constants for `pqc::GetLimits()`
- validates runtime metadata against that canonical table
- rejects a suite as unavailable if runtime metadata do not match
- avoids silent cross-suite fallback
- exposes a suite-driven public API instead of a misleading runtime backend
  selection surface

Important consequence:

- `0x10` is now exactly `Dilithium2`
- it is not treated as `ML-DSA-44`
- the same strict rule applies to Falcon and SPHINCS+ alternates

### 2. Versioned commitment envelope

The commitment is now:

`TaggedHash("PQCCommit", commitment_payload)`

with a fixed-width structured payload containing:

- `commitment_version`
- `suite_id`
- `flags`
- `extension_root_present`
- `key_commitment`
- `extension_root`

`key_commitment` is defined as a hash of a canonical public key encoding, not
just a raw hash over opaque bytes.

Current spends still use zero flags and no extension root, but those fields now
have fixed wire positions and explicit semantics.

## What Was Actually Improved

These are real improvements, not cosmetic ones:

- suite ids now have stable protocol meaning at the repository/spec level
- policy and witness checks now use canonical suite limits instead of local
  runtime lengths as protocol truth
- runtime mismatch between canonical table and backend metadata now disables the
  suite instead of silently redefining it
- the commitment now has explicit versioning and reserved extension space
- the commitment namespace is cleaner for future public-key encoding revisions

## What Remains Open

These issues are still open after the redesign:

### 1. Witness-version framing

The branch still assigns a bespoke meaning to native `witness v2` / `32-byte`
outputs. The redesign improves internal structure, but it does not by itself
justify the long-term use of witness version `2`.

### 2. Validation-cost / DoS pricing

There is still no convincing pricing model for expensive PQC verification.

The redesign stabilizes suite semantics, but it does not define:

- PQC sigop-equivalent charging
- benchmark-backed validation budgets
- miner/relay policy cost alignment

This remains a major blocker for any serious candidate proposal.

### 3. No fallback or recovery spend path yet

The new envelope reserves space for an optional extension root, but current
spends still do not use it. So the redesign creates cleaner space for a future
fallback story, but does not implement one.

### 4. Dependency on external suite implementations remains operationally fragile

The protocol meaning is now fixed in the repository, which is good. But real
operation still depends on the availability of exact backend implementations in
`liboqs`. The redesign mitigates ambiguity, not ecosystem churn.

## Assessment

Before the redesign:

- good prototype plumbing
- unstable suite semantics
- underpowered commitment envelope

After the redesign:

- materially better protocol hygiene
- materially better commitment structure
- still not enough for a serious deployment proposal

That is the right way to describe the current state.
