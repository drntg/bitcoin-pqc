// Copyright (c) 2026
// Distributed under the MIT software license, see the accompanying
// file COPYING or https://opensource.org/license/mit/.
//
// NOTE: This module is an EXPERIMENTAL placeholder interface for PQC verification/signing.
// It currently supports:
// - DUMMY backend: deterministic hash-based "signature" for integration testing.
// - OQS backend: optional liboqs integration for selected real PQC schemes.

#ifndef BITCOIN_CRYPTO_PQC_H
#define BITCOIN_CRYPTO_PQC_H

#include <span>
#include <vector>
#include <optional>

#include <cstddef>
#include <cstdint>
#include <string_view>

namespace pqc {

/** Stable experimental protocol scheme identifiers. */
enum class SchemeId : uint8_t {
    DUMMY_SHA256 = 0x01,
    DILITHIUM2 = 0x10,
    FALCON512 = 0x11,
    MAYO1 = 0x12,
    SPHINCS_SHA2_128F = 0x13,
};

/** Canonical implementation family used for a protocol scheme.
 *  This is descriptive registry metadata, not a runtime selection knob. */
enum class ProviderKind : uint8_t {
    DUMMY = 0,
    OQS = 1,
};

struct Limits {
    size_t pubkey_min;
    size_t pubkey_max;
    size_t seckey_min;
    size_t seckey_max;
    size_t sig_min;
    size_t sig_max;
    bool sig_is_fixed_length;
};

struct SchemeDefinition {
    uint8_t scheme_id;
    const char* scheme_name;
    const char* scheme_meaning;
    ProviderKind provider_kind;
    const char* backend_symbol;
    Limits limits;
};

/** Return the canonical scheme registry for this repository. */
std::span<const SchemeDefinition> GetSchemeDefinitions();

/** Return the canonical scheme definition for a scheme id; returns nullptr if unknown. */
const SchemeDefinition* GetSchemeDefinition(uint8_t scheme_id);

/** Return true when a scheme is both canonically defined and available in the current runtime. */
bool IsSchemeAvailable(uint8_t scheme_id);

/** Return true if runtime metadata matches the canonical scheme definition. */
bool RuntimeMetadataMatchesScheme(uint8_t scheme_id, std::string_view backend_symbol, size_t pubkey_len, size_t seckey_len, size_t sig_len);

/** Return limits for a given scheme id; returns nullopt if unsupported/unavailable. */
std::optional<Limits> GetLimits(uint8_t scheme_id);

/** Generate keypair for selected scheme. */
bool GenerateKeypair(uint8_t scheme_id, std::vector<uint8_t>& pubkey_out, std::vector<uint8_t>& seckey_out);

/** Verify a PQC signature over msg (typically 32-byte sighash). */
bool Verify(uint8_t scheme_id, std::span<const uint8_t> pubkey, std::span<const uint8_t> sig, std::span<const uint8_t> msg);

/** Create a PQC signature over msg using secret key bytes. */
bool Sign(uint8_t scheme_id, std::span<const uint8_t> seckey, std::span<const uint8_t> msg, std::vector<uint8_t>& sig_out);

} // namespace pqc

#endif // BITCOIN_CRYPTO_PQC_H
