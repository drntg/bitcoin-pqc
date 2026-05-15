#include <crypto/pqc.h>

#include <crypto/sha256.h>
#include <uint256.h>

#include <algorithm>
#include <array>
#include <memory>
#include <utility>

#include <oqs/oqs.h>

namespace pqc {
namespace {

constexpr Limits FixedLimits(size_t pubkey_len, size_t seckey_len, size_t sig_len)
{
    return Limits{
        .pubkey_min = pubkey_len,
        .pubkey_max = pubkey_len,
        .seckey_min = seckey_len,
        .seckey_max = seckey_len,
        .sig_min = sig_len,
        .sig_max = sig_len,
        .sig_is_fixed_length = true,
    };
}

constexpr Limits VariableSigLimits(size_t pubkey_len, size_t seckey_len, size_t sig_min, size_t sig_max)
{
    return Limits{
        .pubkey_min = pubkey_len,
        .pubkey_max = pubkey_len,
        .seckey_min = seckey_len,
        .seckey_max = seckey_len,
        .sig_min = sig_min,
        .sig_max = sig_max,
        .sig_is_fixed_length = false,
    };
}

constexpr std::array<SchemeDefinition, 5> SCHEME_DEFINITIONS{{
    {
        .scheme_id = static_cast<uint8_t>(SchemeId::DUMMY_SHA256),
        .scheme_name = "dummy-sha256",
        .scheme_meaning = "Repository-defined dummy scheme: signature = SHA256(\"PQC-DUMMY\" || key || msg) and secret key bytes must equal public key bytes.",
        .provider_kind = ProviderKind::DUMMY,
        .backend_symbol = "dummy-sha256",
        .limits = Limits{
            .pubkey_min = 1,
            .pubkey_max = 64,
            .seckey_min = 1,
            .seckey_max = 64,
            .sig_min = 32,
            .sig_max = 32,
            .sig_is_fixed_length = true,
        },
    },
    {
        .scheme_id = static_cast<uint8_t>(SchemeId::DILITHIUM2),
        .scheme_name = "dilithium2",
        .scheme_meaning = "Exact liboqs Dilithium2 scheme with backend symbol \"Dilithium2\".",
        .provider_kind = ProviderKind::OQS,
        .backend_symbol = "Dilithium2",
        .limits = FixedLimits(/*pubkey_len=*/1312, /*seckey_len=*/2528, /*sig_len=*/2420),
    },
    {
        .scheme_id = static_cast<uint8_t>(SchemeId::FALCON512),
        .scheme_name = "falcon-512",
        .scheme_meaning = "Exact liboqs Falcon-512 scheme with backend symbol \"Falcon-512\".",
        .provider_kind = ProviderKind::OQS,
        .backend_symbol = "Falcon-512",
        .limits = VariableSigLimits(/*pubkey_len=*/897, /*seckey_len=*/1281, /*sig_min=*/1, /*sig_max=*/752),
    },
    {
        .scheme_id = static_cast<uint8_t>(SchemeId::MAYO1),
        .scheme_name = "mayo-1",
        .scheme_meaning = "Exact liboqs MAYO-1 scheme with backend symbol \"MAYO-1\".",
        .provider_kind = ProviderKind::OQS,
        .backend_symbol = "MAYO-1",
        .limits = FixedLimits(/*pubkey_len=*/1168, /*seckey_len=*/24, /*sig_len=*/321),
    },
    {
        .scheme_id = static_cast<uint8_t>(SchemeId::SPHINCS_SHA2_128F),
        .scheme_name = "sphincs-sha2-128f-simple",
        .scheme_meaning = "Exact liboqs SPHINCS+-SHA2-128f-simple scheme with backend symbol \"SPHINCS+-SHA2-128f-simple\".",
        .provider_kind = ProviderKind::OQS,
        .backend_symbol = "SPHINCS+-SHA2-128f-simple",
        .limits = FixedLimits(/*pubkey_len=*/32, /*seckey_len=*/64, /*sig_len=*/17088),
    },
}};

bool InRange(size_t value, size_t min, size_t max)
{
    return value >= min && value <= max;
}

const SchemeDefinition* FindSchemeDefinition(uint8_t scheme_id)
{
    for (const auto& scheme : SCHEME_DEFINITIONS) {
        if (scheme.scheme_id == scheme_id) return &scheme;
    }
    return nullptr;
}

bool RuntimeMetadataMatchesSchemeDefinition(const SchemeDefinition& scheme, std::string_view backend_symbol, size_t pubkey_len, size_t seckey_len, size_t sig_len)
{
    return backend_symbol == scheme.backend_symbol &&
           pubkey_len == scheme.limits.pubkey_max &&
           seckey_len == scheme.limits.seckey_max &&
           sig_len == scheme.limits.sig_max;
}

class SchemeProvider
{
public:
    virtual ~SchemeProvider() = default;
    virtual std::optional<Limits> GetLimits(const SchemeDefinition& scheme) const = 0;
    virtual bool Verify(const SchemeDefinition& scheme, std::span<const uint8_t> pubkey, std::span<const uint8_t> sig, std::span<const uint8_t> msg) const = 0;
    virtual bool Sign(const SchemeDefinition& scheme, std::span<const uint8_t> seckey, std::span<const uint8_t> msg, std::vector<uint8_t>& sig_out) const = 0;
    virtual bool GenerateKeypair(const SchemeDefinition& scheme, std::vector<uint8_t>& pubkey_out, std::vector<uint8_t>& seckey_out) const = 0;
};

std::vector<uint8_t> DummySig(std::span<const uint8_t> pubkey, std::span<const uint8_t> msg)
{
    static constexpr std::array<unsigned char, 9> DOMAIN{'P', 'Q', 'C', '-', 'D', 'U', 'M', 'M', 'Y'};
    CSHA256 hasher;
    hasher.Write(DOMAIN.data(), DOMAIN.size());
    hasher.Write(pubkey.data(), pubkey.size());
    hasher.Write(msg.data(), msg.size());
    uint256 out;
    hasher.Finalize(out.begin());
    return std::vector<uint8_t>(out.begin(), out.end());
}

class DummyProvider final : public SchemeProvider
{
public:
    std::optional<Limits> GetLimits(const SchemeDefinition& scheme) const override
    {
        if (scheme.provider_kind != ProviderKind::DUMMY) return std::nullopt;
        return scheme.limits;
    }

    bool Verify(const SchemeDefinition& scheme, std::span<const uint8_t> pubkey, std::span<const uint8_t> sig, std::span<const uint8_t> msg) const override
    {
        const auto limits = GetLimits(scheme);
        if (!limits.has_value()) return false;
        if (!InRange(pubkey.size(), limits->pubkey_min, limits->pubkey_max)) return false;
        if (!InRange(sig.size(), limits->sig_min, limits->sig_max)) return false;
        const auto expected = DummySig(pubkey, msg);
        return sig.size() == expected.size() && std::equal(sig.begin(), sig.end(), expected.begin());
    }

    bool Sign(const SchemeDefinition& scheme, std::span<const uint8_t> seckey, std::span<const uint8_t> msg, std::vector<uint8_t>& sig_out) const override
    {
        const auto limits = GetLimits(scheme);
        if (!limits.has_value()) return false;
        if (!InRange(seckey.size(), limits->seckey_min, limits->seckey_max)) return false;
        sig_out = DummySig(seckey, msg);
        if (!InRange(sig_out.size(), limits->sig_min, limits->sig_max)) {
            sig_out.clear();
            return false;
        }
        return true;
    }

    bool GenerateKeypair(const SchemeDefinition& scheme, std::vector<uint8_t>& pubkey_out, std::vector<uint8_t>& seckey_out) const override
    {
        if (scheme.provider_kind != ProviderKind::DUMMY) return false;
        pubkey_out.assign(32, 0x42);
        seckey_out = pubkey_out;
        return true;
    }
};

class OqsProvider final : public SchemeProvider
{
public:
    std::optional<Limits> GetLimits(const SchemeDefinition& scheme) const override
    {
        if (scheme.provider_kind != ProviderKind::OQS) return std::nullopt;
        if (!MakeValidatedSig(scheme)) return std::nullopt;
        return scheme.limits;
    }

    bool Verify(const SchemeDefinition& scheme, std::span<const uint8_t> pubkey, std::span<const uint8_t> sig, std::span<const uint8_t> msg) const override
    {
        if (!InRange(pubkey.size(), scheme.limits.pubkey_min, scheme.limits.pubkey_max)) return false;
        if (!InRange(sig.size(), scheme.limits.sig_min, scheme.limits.sig_max)) return false;
        auto oqs = MakeValidatedSig(scheme);
        if (!oqs) return false;
        return OQS_SIG_verify(oqs.get(), msg.data(), msg.size(), sig.data(), sig.size(), pubkey.data()) == OQS_SUCCESS;
    }

    bool Sign(const SchemeDefinition& scheme, std::span<const uint8_t> seckey, std::span<const uint8_t> msg, std::vector<uint8_t>& sig_out) const override
    {
        if (!InRange(seckey.size(), scheme.limits.seckey_min, scheme.limits.seckey_max)) return false;

        auto oqs = MakeValidatedSig(scheme);
        if (!oqs) return false;

        sig_out.assign(scheme.limits.sig_max, 0);
        size_t out_len{0};
        if (OQS_SIG_sign(oqs.get(), sig_out.data(), &out_len, msg.data(), msg.size(), seckey.data()) != OQS_SUCCESS) {
            sig_out.clear();
            return false;
        }
        if (!InRange(out_len, scheme.limits.sig_min, scheme.limits.sig_max)) {
            sig_out.clear();
            return false;
        }
        sig_out.resize(out_len);
        return true;
    }

    bool GenerateKeypair(const SchemeDefinition& scheme, std::vector<uint8_t>& pubkey_out, std::vector<uint8_t>& seckey_out) const override
    {
        auto oqs = MakeValidatedSig(scheme);
        if (!oqs) return false;

        pubkey_out.assign(scheme.limits.pubkey_max, 0);
        seckey_out.assign(scheme.limits.seckey_max, 0);
        if (OQS_SIG_keypair(oqs.get(), pubkey_out.data(), seckey_out.data()) != OQS_SUCCESS) {
            pubkey_out.clear();
            seckey_out.clear();
            return false;
        }
        return true;
    }

private:
    struct OQSSigDeleter {
        void operator()(OQS_SIG* ptr) const { OQS_SIG_free(ptr); }
    };

    static std::unique_ptr<OQS_SIG, OQSSigDeleter> MakeValidatedSig(const SchemeDefinition& scheme)
    {
        if (scheme.provider_kind != ProviderKind::OQS) return {};
        if (!OQS_SIG_alg_is_enabled(scheme.backend_symbol)) return {};

        auto sig = std::unique_ptr<OQS_SIG, OQSSigDeleter>(OQS_SIG_new(scheme.backend_symbol));
        if (!sig) return {};
        if (!RuntimeMetadataMatchesSchemeDefinition(
                scheme,
                sig->method_name != nullptr ? std::string_view{sig->method_name} : std::string_view{},
                sig->length_public_key,
                sig->length_secret_key,
                sig->length_signature)) {
            return {};
        }
        return sig;
    }
};

const DummyProvider DUMMY_PROVIDER;
const OqsProvider OQS_PROVIDER;

const SchemeProvider* ProviderForScheme(const SchemeDefinition& scheme)
{
    switch (scheme.provider_kind) {
    case ProviderKind::DUMMY:
        return &DUMMY_PROVIDER;
    case ProviderKind::OQS:
        return &OQS_PROVIDER;
    }
    return nullptr;
}

} // namespace

std::span<const SchemeDefinition> GetSchemeDefinitions()
{
    return SCHEME_DEFINITIONS;
}

const SchemeDefinition* GetSchemeDefinition(uint8_t scheme_id)
{
    return FindSchemeDefinition(scheme_id);
}

bool IsSchemeAvailable(uint8_t scheme_id)
{
    return GetLimits(scheme_id).has_value();
}

bool RuntimeMetadataMatchesScheme(uint8_t scheme_id, std::string_view backend_symbol, size_t pubkey_len, size_t seckey_len, size_t sig_len)
{
    const auto* scheme = FindSchemeDefinition(scheme_id);
    if (scheme == nullptr) return false;
    return RuntimeMetadataMatchesSchemeDefinition(*scheme, backend_symbol, pubkey_len, seckey_len, sig_len);
}

std::optional<Limits> GetLimits(uint8_t scheme_id)
{
    const auto* scheme = FindSchemeDefinition(scheme_id);
    if (scheme == nullptr) return std::nullopt;
    if (const auto* provider = ProviderForScheme(*scheme); provider != nullptr) return provider->GetLimits(*scheme);
    return std::nullopt;
}

bool Verify(uint8_t scheme_id, std::span<const uint8_t> pubkey, std::span<const uint8_t> sig, std::span<const uint8_t> msg)
{
    const auto* scheme = FindSchemeDefinition(scheme_id);
    if (scheme == nullptr) return false;
    if (const auto* provider = ProviderForScheme(*scheme); provider != nullptr) return provider->Verify(*scheme, pubkey, sig, msg);
    return false;
}

bool Sign(uint8_t scheme_id, std::span<const uint8_t> seckey, std::span<const uint8_t> msg, std::vector<uint8_t>& sig_out)
{
    const auto* scheme = FindSchemeDefinition(scheme_id);
    if (scheme == nullptr) return false;
    if (const auto* provider = ProviderForScheme(*scheme); provider != nullptr) return provider->Sign(*scheme, seckey, msg, sig_out);
    return false;
}

bool GenerateKeypair(uint8_t scheme_id, std::vector<uint8_t>& pubkey_out, std::vector<uint8_t>& seckey_out)
{
    const auto* scheme = FindSchemeDefinition(scheme_id);
    if (scheme == nullptr) return false;
    if (const auto* provider = ProviderForScheme(*scheme); provider != nullptr) return provider->GenerateKeypair(*scheme, pubkey_out, seckey_out);
    return false;
}

} // namespace pqc
