// Copyright (c) 2026
// Distributed under the MIT software license, see the accompanying
// file COPYING or https://opensource.org/license/mit/.

#include <consensus/params.h>
#include <crypto/pqc.h>
#include <crypto/sha256.h>
#include <addresstype.h>
#include <coins.h>
#include <key.h>
#include <policy/policy.h>
#include <pubkey.h>
#include <script/interpreter.h>
#include <script/script.h>
#include <script/script_error.h>

#include <boost/test/unit_test.hpp>

#include <algorithm>
#include <array>
#include <span>
#include <string_view>
#include <vector>

BOOST_AUTO_TEST_SUITE(pqc_tests)

namespace {
struct PqcWitnessScriptCase
{
    CTransaction credit_tx;
    CScript script_pub_key;
    CMutableTransaction spend_tx;
    CAmount amount;
    CScriptWitness witness;
};

struct OqsSchemeTestCase
{
    uint8_t scheme_id;
    std::string_view name;
};

static constexpr std::array<OqsSchemeTestCase, 4> OQS_SCHEMES{{
    {static_cast<uint8_t>(pqc::SchemeId::DILITHIUM2), "Dilithium2"},
    {static_cast<uint8_t>(pqc::SchemeId::FALCON512), "Falcon-512"},
    {static_cast<uint8_t>(pqc::SchemeId::MAYO1), "MAYO-1"},
    {static_cast<uint8_t>(pqc::SchemeId::SPHINCS_SHA2_128F), "SPHINCS+-SHA2-128f-simple"},
}};

PqcWitnessScriptCase BuildValidDummyPqcWitnessCase()
{
    static ECC_Context ecc_context{};

    static constexpr uint8_t pqc_scheme_id{static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256)};

    CKey internal_key;
    const std::vector<uint8_t> pqc_pubkey(32, 0x42);
    const uint256 commit = ComputePQCCommitment(pqc_scheme_id, pqc_pubkey);

    XOnlyPubKey internal_xonly;
    std::optional<std::pair<XOnlyPubKey, bool>> tweaked;
    for (int i = 0; i < 64; ++i) {
        internal_key = GenerateRandomKey(/*compressed=*/true);
        BOOST_REQUIRE(internal_key.IsValid());
        const CPubKey internal_pubkey = internal_key.GetPubKey();
        BOOST_REQUIRE(internal_pubkey.IsFullyValid());
        internal_xonly = XOnlyPubKey{internal_pubkey};
        tweaked = internal_xonly.CreateTapTweak(&commit);
        if (tweaked.has_value() && !tweaked->second) break;
        tweaked = std::nullopt;
    }
    BOOST_REQUIRE(tweaked.has_value());

    const XOnlyPubKey output_key = tweaked->first;
    const CScript script_pub_key = GetScriptForDestination(WitnessUnknown{
        EXPERIMENTAL_PQC_WITNESS_VERSION,
        ToByteVector(output_key),
    });

    static constexpr CAmount amount{1 * COIN};
    CMutableTransaction credit_tx;
    credit_tx.vin.emplace_back();
    credit_tx.vout.emplace_back(amount, script_pub_key);

    CMutableTransaction spend_tx;
    spend_tx.vin.emplace_back(COutPoint{credit_tx.GetHash(), 0});
    spend_tx.vout.emplace_back(amount - 1000, CScript{} << OP_TRUE);

    const CTransaction tx_to_sign{spend_tx};
    PrecomputedTransactionData txdata;
    txdata.InitPqcTaproot(tx_to_sign, {credit_tx.vout[0]});

    ScriptExecutionData execdata;
    execdata.m_annex_init = true;
    execdata.m_annex_present = false;

    uint256 sighash;
    BOOST_REQUIRE(SignatureHashSchnorr(
        sighash,
        execdata,
        tx_to_sign,
        /*in_pos=*/0,
        /*hash_type=*/0,
        SigVersion::TAPROOT,
        txdata,
        MissingDataBehavior::FAIL));

    std::array<unsigned char, 64> schnorr_sig;
    BOOST_REQUIRE(internal_key.SignSchnorr(sighash, schnorr_sig, &commit, uint256{}));

    std::vector<uint8_t> pqc_sig;
    const auto msg = std::span<const uint8_t>{sighash.begin(), sighash.size()};
    BOOST_REQUIRE(pqc::Sign(pqc_scheme_id, pqc_pubkey, msg, pqc_sig));

    CScriptWitness witness;
    witness.stack.reserve(5);
    witness.stack.emplace_back(schnorr_sig.begin(), schnorr_sig.end());
    witness.stack.emplace_back(internal_xonly.begin(), internal_xonly.end());
    witness.stack.emplace_back(std::vector<unsigned char>{pqc_scheme_id});
    witness.stack.emplace_back(pqc_pubkey.begin(), pqc_pubkey.end());
    witness.stack.emplace_back(pqc_sig.begin(), pqc_sig.end());

    return {
        .credit_tx = CTransaction{credit_tx},
        .script_pub_key = script_pub_key,
        .spend_tx = std::move(spend_tx),
        .amount = amount,
        .witness = std::move(witness),
    };
}

ScriptError VerifyPqcWitnessCase(const PqcWitnessScriptCase& test_case, const CScriptWitness& witness, bool expect_success)
{
    const CTransaction tx_to_verify{test_case.spend_tx};
    PrecomputedTransactionData txdata;
    txdata.InitPqcTaproot(tx_to_verify, {CTxOut{test_case.amount, test_case.script_pub_key}});

    ScriptError err{SCRIPT_ERR_UNKNOWN_ERROR};
    const bool verified = VerifyScript(
        CScript{},
        test_case.script_pub_key,
        &witness,
        SCRIPT_VERIFY_P2SH | SCRIPT_VERIFY_WITNESS | SCRIPT_VERIFY_TAPROOT | SCRIPT_VERIFY_EXPERIMENTAL_PQC,
        MutableTransactionSignatureChecker(&test_case.spend_tx, 0, test_case.amount, txdata, MissingDataBehavior::ASSERT_FAIL),
        &err);
    BOOST_CHECK_EQUAL(verified, expect_success);
    return err;
}
} // namespace

BOOST_AUTO_TEST_CASE(dummy_scheme_sign_verify)
{
    static constexpr std::array<uint8_t, 32> key{1, 2, 3};
    static constexpr std::array<uint8_t, 32> msg{9, 8, 7};
    static constexpr uint8_t dummy_scheme_id{static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256)};

    std::vector<uint8_t> sig;
    BOOST_CHECK(pqc::Sign(dummy_scheme_id, key, msg, sig));
    BOOST_CHECK(!sig.empty());
    BOOST_CHECK(pqc::Verify(dummy_scheme_id, key, sig, msg));

    auto bad_msg = msg;
    bad_msg[0] ^= 0x01;
    BOOST_CHECK(!pqc::Verify(dummy_scheme_id, key, sig, bad_msg));
}

BOOST_AUTO_TEST_CASE(dummy_scheme_known_answer_and_negative_vectors)
{
    static constexpr std::array<uint8_t, 32> key{1, 2, 3};
    static constexpr std::array<uint8_t, 32> msg{9, 8, 7};
    static constexpr uint8_t dummy_scheme_id{static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256)};
    static constexpr std::array<uint8_t, 32> expected{
        0x86, 0x40, 0xc8, 0x2e, 0xa6, 0x9c, 0x0a, 0xbe,
        0xd3, 0x52, 0x16, 0x49, 0x9d, 0x00, 0x2e, 0x5f,
        0x99, 0x28, 0x03, 0x35, 0xb8, 0x27, 0xff, 0x00,
        0x62, 0x80, 0x3c, 0xd7, 0x01, 0x90, 0x9d, 0x12,
    };

    std::vector<uint8_t> sig;
    BOOST_REQUIRE(pqc::Sign(dummy_scheme_id, key, msg, sig));
    BOOST_REQUIRE_EQUAL(sig.size(), expected.size());
    BOOST_CHECK_EQUAL_COLLECTIONS(sig.begin(), sig.end(), expected.begin(), expected.end());

    std::vector<uint8_t> truncated(sig.begin(), sig.end() - 1);
    BOOST_CHECK(!pqc::Verify(dummy_scheme_id, key, truncated, msg));

    auto oversized = sig;
    oversized.push_back(0x00);
    BOOST_CHECK(!pqc::Verify(dummy_scheme_id, key, oversized, msg));

    auto corrupted = sig;
    corrupted[0] ^= 0x01;
    BOOST_CHECK(!pqc::Verify(dummy_scheme_id, key, corrupted, msg));

    std::vector<uint8_t> too_long_key(65, 0x11);
    BOOST_CHECK(!pqc::Sign(dummy_scheme_id, too_long_key, msg, sig));
}

BOOST_AUTO_TEST_CASE(scheme_registry_records_provider_mapping)
{
    const auto* dummy = pqc::GetSchemeDefinition(static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256));
    BOOST_REQUIRE(dummy != nullptr);
    BOOST_CHECK(dummy->provider_kind == pqc::ProviderKind::DUMMY);

    for (const auto& scheme : OQS_SCHEMES) {
        const auto* definition = pqc::GetSchemeDefinition(scheme.scheme_id);
        BOOST_REQUIRE(definition != nullptr);
        BOOST_CHECK(definition->provider_kind == pqc::ProviderKind::OQS);
    }
}

BOOST_AUTO_TEST_CASE(canonical_scheme_registry_is_stable)
{
    const auto schemes = pqc::GetSchemeDefinitions();
    BOOST_REQUIRE_EQUAL(schemes.size(), 5U);

    const auto* dummy = pqc::GetSchemeDefinition(static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256));
    BOOST_REQUIRE(dummy != nullptr);
    BOOST_CHECK_EQUAL(std::string_view{dummy->scheme_name}, std::string_view{"dummy-sha256"});
    BOOST_CHECK(dummy->provider_kind == pqc::ProviderKind::DUMMY);
    BOOST_CHECK_EQUAL(dummy->limits.pubkey_min, 1U);
    BOOST_CHECK_EQUAL(dummy->limits.pubkey_max, 64U);
    BOOST_CHECK_EQUAL(dummy->limits.seckey_min, 1U);
    BOOST_CHECK_EQUAL(dummy->limits.seckey_max, 64U);
    BOOST_CHECK_EQUAL(dummy->limits.sig_min, 32U);
    BOOST_CHECK_EQUAL(dummy->limits.sig_max, 32U);
    BOOST_CHECK(dummy->limits.sig_is_fixed_length);

    const auto* dilithium = pqc::GetSchemeDefinition(static_cast<uint8_t>(pqc::SchemeId::DILITHIUM2));
    BOOST_REQUIRE(dilithium != nullptr);
    BOOST_CHECK_EQUAL(std::string_view{dilithium->scheme_name}, std::string_view{"dilithium2"});
    BOOST_CHECK(dilithium->provider_kind == pqc::ProviderKind::OQS);
    BOOST_CHECK_EQUAL(std::string_view{dilithium->backend_symbol}, std::string_view{"Dilithium2"});
    BOOST_CHECK_EQUAL(dilithium->limits.pubkey_max, 1312U);
    BOOST_CHECK_EQUAL(dilithium->limits.seckey_max, 2528U);
    BOOST_CHECK_EQUAL(dilithium->limits.sig_min, 2420U);
    BOOST_CHECK_EQUAL(dilithium->limits.sig_max, 2420U);
    BOOST_CHECK(dilithium->limits.sig_is_fixed_length);

    const auto* falcon = pqc::GetSchemeDefinition(static_cast<uint8_t>(pqc::SchemeId::FALCON512));
    BOOST_REQUIRE(falcon != nullptr);
    BOOST_CHECK_EQUAL(std::string_view{falcon->scheme_name}, std::string_view{"falcon-512"});
    BOOST_CHECK(falcon->provider_kind == pqc::ProviderKind::OQS);
    BOOST_CHECK_EQUAL(std::string_view{falcon->backend_symbol}, std::string_view{"Falcon-512"});
    BOOST_CHECK_EQUAL(falcon->limits.pubkey_max, 897U);
    BOOST_CHECK_EQUAL(falcon->limits.seckey_max, 1281U);
    BOOST_CHECK_EQUAL(falcon->limits.sig_min, 1U);
    BOOST_CHECK_EQUAL(falcon->limits.sig_max, 752U);
    BOOST_CHECK(!falcon->limits.sig_is_fixed_length);

    const auto* mayo = pqc::GetSchemeDefinition(static_cast<uint8_t>(pqc::SchemeId::MAYO1));
    BOOST_REQUIRE(mayo != nullptr);
    BOOST_CHECK_EQUAL(std::string_view{mayo->scheme_name}, std::string_view{"mayo-1"});
    BOOST_CHECK(mayo->provider_kind == pqc::ProviderKind::OQS);
    BOOST_CHECK_EQUAL(std::string_view{mayo->backend_symbol}, std::string_view{"MAYO-1"});
    BOOST_CHECK_EQUAL(mayo->limits.pubkey_max, 1168U);
    BOOST_CHECK_EQUAL(mayo->limits.seckey_max, 24U);
    BOOST_CHECK_EQUAL(mayo->limits.sig_max, 321U);
    BOOST_CHECK(mayo->limits.sig_is_fixed_length);

    const auto* sphincs = pqc::GetSchemeDefinition(static_cast<uint8_t>(pqc::SchemeId::SPHINCS_SHA2_128F));
    BOOST_REQUIRE(sphincs != nullptr);
    BOOST_CHECK_EQUAL(std::string_view{sphincs->scheme_name}, std::string_view{"sphincs-sha2-128f-simple"});
    BOOST_CHECK(sphincs->provider_kind == pqc::ProviderKind::OQS);
    BOOST_CHECK_EQUAL(std::string_view{sphincs->backend_symbol}, std::string_view{"SPHINCS+-SHA2-128f-simple"});
    BOOST_CHECK_EQUAL(sphincs->limits.pubkey_max, 32U);
    BOOST_CHECK_EQUAL(sphincs->limits.seckey_max, 64U);
    BOOST_CHECK_EQUAL(sphincs->limits.sig_max, 17088U);
    BOOST_CHECK(sphincs->limits.sig_is_fixed_length);
}

BOOST_AUTO_TEST_CASE(getlimits_returns_canonical_constants)
{
    for (const auto& scheme : pqc::GetSchemeDefinitions()) {
        const auto limits = pqc::GetLimits(scheme.scheme_id);
        if (!limits.has_value()) {
            BOOST_CHECK(!pqc::IsSchemeAvailable(scheme.scheme_id));
            continue;
        }
        BOOST_CHECK_EQUAL(limits->pubkey_min, scheme.limits.pubkey_min);
        BOOST_CHECK_EQUAL(limits->pubkey_max, scheme.limits.pubkey_max);
        BOOST_CHECK_EQUAL(limits->seckey_min, scheme.limits.seckey_min);
        BOOST_CHECK_EQUAL(limits->seckey_max, scheme.limits.seckey_max);
        BOOST_CHECK_EQUAL(limits->sig_min, scheme.limits.sig_min);
        BOOST_CHECK_EQUAL(limits->sig_max, scheme.limits.sig_max);
        BOOST_CHECK_EQUAL(limits->sig_is_fixed_length, scheme.limits.sig_is_fixed_length);
    }
}

BOOST_AUTO_TEST_CASE(scheme_operations_do_not_fallback_across_schemes)
{
    static constexpr uint8_t dummy_scheme_id{static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256)};
    static constexpr uint8_t dilithium_scheme_id{static_cast<uint8_t>(pqc::SchemeId::DILITHIUM2)};
    static constexpr std::array<uint8_t, 32> msg{0x11, 0x22, 0x33};

    std::vector<uint8_t> dummy_pubkey;
    std::vector<uint8_t> dummy_seckey;
    BOOST_REQUIRE(pqc::GenerateKeypair(dummy_scheme_id, dummy_pubkey, dummy_seckey));
    BOOST_REQUIRE_EQUAL(dummy_pubkey.size(), 32U);
    BOOST_CHECK_EQUAL_COLLECTIONS(dummy_pubkey.begin(), dummy_pubkey.end(), dummy_seckey.begin(), dummy_seckey.end());

    std::vector<uint8_t> sig;
    BOOST_REQUIRE(pqc::Sign(dummy_scheme_id, dummy_seckey, msg, sig));
    BOOST_CHECK(pqc::Verify(dummy_scheme_id, dummy_pubkey, sig, msg));

    BOOST_CHECK(!pqc::GenerateKeypair(0xff, dummy_pubkey, dummy_seckey));
    BOOST_CHECK(!pqc::Sign(0xff, dummy_seckey, msg, sig));
    BOOST_CHECK(!pqc::Verify(0xff, dummy_pubkey, sig, msg));

    std::vector<uint8_t> wrong_size_key(dummy_seckey.size(), 0x42);
    BOOST_CHECK(!pqc::Sign(dilithium_scheme_id, wrong_size_key, msg, sig));
    BOOST_CHECK(!pqc::Verify(dilithium_scheme_id, wrong_size_key, sig, msg));
}

BOOST_AUTO_TEST_CASE(runtime_metadata_mismatch_is_rejected)
{
    const auto* dilithium = pqc::GetSchemeDefinition(static_cast<uint8_t>(pqc::SchemeId::DILITHIUM2));
    BOOST_REQUIRE(dilithium != nullptr);
    BOOST_CHECK(pqc::RuntimeMetadataMatchesScheme(dilithium->scheme_id, dilithium->backend_symbol, 1312, 2528, 2420));
    BOOST_CHECK(!pqc::RuntimeMetadataMatchesScheme(dilithium->scheme_id, "ML-DSA-44", 1312, 2528, 2420));
    BOOST_CHECK(!pqc::RuntimeMetadataMatchesScheme(dilithium->scheme_id, dilithium->backend_symbol, 1313, 2528, 2420));
    BOOST_CHECK(!pqc::RuntimeMetadataMatchesScheme(dilithium->scheme_id, dilithium->backend_symbol, 1312, 2560, 2420));
    BOOST_CHECK(!pqc::RuntimeMetadataMatchesScheme(dilithium->scheme_id, dilithium->backend_symbol, 1312, 2528, 2419));
    BOOST_CHECK(!pqc::GetLimits(0xff).has_value());
}

BOOST_AUTO_TEST_CASE(commitment_envelope_serialization_and_versioning)
{
    const std::vector<uint8_t> pqc_pubkey{0x01, 0x02, 0x03, 0x04};
    const auto envelope = BuildPQCCommitmentEnvelope(static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256), pqc_pubkey);
    const auto payload = SerializePQCCommitmentEnvelope(envelope);

    BOOST_CHECK_EQUAL(payload.size(), PQC_COMMITMENT_ENVELOPE_SIZE);
    BOOST_CHECK_EQUAL(payload[0], PQC_COMMITMENT_VERSION);
    BOOST_CHECK_EQUAL(payload[1], static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256));
    BOOST_CHECK_EQUAL(payload[2], PQC_COMMITMENT_FLAGS_NONE);
    BOOST_CHECK_EQUAL(payload[3], 0x00);
    BOOST_CHECK_EQUAL_COLLECTIONS(payload.begin() + 4, payload.begin() + 36, envelope.key_commitment.begin(), envelope.key_commitment.end());
    BOOST_CHECK(std::all_of(payload.begin() + 36, payload.end(), [](unsigned char byte) { return byte == 0; }));
}

BOOST_AUTO_TEST_CASE(commitment_envelope_handles_optional_extension_root)
{
    const std::vector<uint8_t> pqc_pubkey(32, 0x44);
    uint256 extension_root;
    extension_root.begin()[0] = 0x12;
    extension_root.begin()[31] = 0x34;

    const auto envelope = BuildPQCCommitmentEnvelope(static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256), pqc_pubkey, /*flags=*/0x80, extension_root);
    const auto payload = SerializePQCCommitmentEnvelope(envelope);

    BOOST_CHECK_EQUAL(payload[2], 0x80);
    BOOST_CHECK_EQUAL(payload[3], 0x01);
    BOOST_CHECK_EQUAL_COLLECTIONS(payload.begin() + 36, payload.end(), extension_root.begin(), extension_root.end());
}

BOOST_AUTO_TEST_CASE(commitment_is_not_legacy_scheme_byte_plus_pubkey_hash)
{
    const std::vector<uint8_t> pqc_pubkey(32, 0x42);
    const uint256 new_commit = ComputePQCCommitment(static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256), pqc_pubkey);

    uint256 pqc_pk_hash;
    CSHA256().Write(pqc_pubkey.data(), pqc_pubkey.size()).Finalize(pqc_pk_hash.begin());
    std::array<unsigned char, 33> legacy_payload{};
    legacy_payload[0] = static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256);
    std::copy(pqc_pk_hash.begin(), pqc_pk_hash.end(), legacy_payload.begin() + 1);
    HashWriter legacy_hash{TaggedHash("PQCCommit")};
    legacy_hash.write(std::as_bytes(std::span{legacy_payload}));
    const uint256 old_commit = legacy_hash.GetSHA256();

    BOOST_CHECK(new_commit != old_commit);
}


BOOST_AUTO_TEST_CASE(oqs_backend_roundtrip_when_available)
{
    const bool any_oqs_scheme_available = std::any_of(OQS_SCHEMES.begin(), OQS_SCHEMES.end(), [](const auto& scheme) {
        return pqc::GetLimits(scheme.scheme_id).has_value();
    });
    if (!any_oqs_scheme_available) {
        BOOST_TEST_MESSAGE("No OQS-backed canonical scheme is available in this build/runtime; skipping roundtrip tests");
        return;
    }

    static constexpr std::array<uint8_t, 32> msg{4, 5, 6};
    for (const auto& scheme : OQS_SCHEMES) {
        if (!pqc::GetLimits(scheme.scheme_id).has_value()) {
            BOOST_TEST_MESSAGE(std::string(scheme.name) + " unavailable in this build/runtime; skipping roundtrip test");
            continue;
        }
        std::vector<uint8_t> pubkey;
        std::vector<uint8_t> seckey;
        BOOST_REQUIRE_MESSAGE(pqc::GenerateKeypair(scheme.scheme_id, pubkey, seckey), std::string(scheme.name) + ": keypair generation failed");

        std::vector<uint8_t> sig;
        BOOST_REQUIRE_MESSAGE(pqc::Sign(scheme.scheme_id, seckey, msg, sig), std::string(scheme.name) + ": signing failed");
        BOOST_CHECK_MESSAGE(pqc::Verify(scheme.scheme_id, pubkey, sig, msg), std::string(scheme.name) + ": verify failed");
    }
}

BOOST_AUTO_TEST_CASE(oqs_negative_vectors_when_available)
{
    const bool any_oqs_scheme_available = std::any_of(OQS_SCHEMES.begin(), OQS_SCHEMES.end(), [](const auto& scheme) {
        return pqc::GetLimits(scheme.scheme_id).has_value();
    });
    if (!any_oqs_scheme_available) {
        BOOST_TEST_MESSAGE("No OQS-backed canonical scheme is available in this build/runtime; skipping negative tests");
        return;
    }

    static constexpr std::array<uint8_t, 32> msg{0xaa, 0xbb, 0xcc};
    for (const auto& scheme : OQS_SCHEMES) {
        if (!pqc::GetLimits(scheme.scheme_id).has_value()) {
            BOOST_TEST_MESSAGE(std::string(scheme.name) + " unavailable in this build/runtime; skipping negative tests");
            continue;
        }
        std::vector<uint8_t> pubkey;
        std::vector<uint8_t> seckey;
        BOOST_REQUIRE_MESSAGE(pqc::GenerateKeypair(scheme.scheme_id, pubkey, seckey), std::string(scheme.name) + ": keypair generation failed");

        std::vector<uint8_t> sig;
        BOOST_REQUIRE_MESSAGE(pqc::Sign(scheme.scheme_id, seckey, msg, sig), std::string(scheme.name) + ": signing failed");
        BOOST_REQUIRE_MESSAGE(pqc::Verify(scheme.scheme_id, pubkey, sig, msg), std::string(scheme.name) + ": baseline verify failed");

        std::vector<uint8_t> truncated(sig.begin(), sig.end() - 1);
        BOOST_CHECK_MESSAGE(!pqc::Verify(scheme.scheme_id, pubkey, truncated, msg), std::string(scheme.name) + ": truncated signature unexpectedly verified");

        auto oversized = sig;
        oversized.push_back(0x00);
        BOOST_CHECK_MESSAGE(!pqc::Verify(scheme.scheme_id, pubkey, oversized, msg), std::string(scheme.name) + ": oversized signature unexpectedly verified");

        auto corrupted = sig;
        corrupted[0] ^= 0x01;
        BOOST_CHECK_MESSAGE(!pqc::Verify(scheme.scheme_id, pubkey, corrupted, msg), std::string(scheme.name) + ": corrupted signature unexpectedly verified");

        std::vector<uint8_t> short_pubkey(pubkey.begin(), pubkey.end() - 1);
        BOOST_CHECK_MESSAGE(!pqc::Verify(scheme.scheme_id, short_pubkey, sig, msg), std::string(scheme.name) + ": short pubkey unexpectedly verified");

        auto corrupted_pubkey = pubkey;
        corrupted_pubkey[0] ^= 0x01;
        BOOST_CHECK_MESSAGE(!pqc::Verify(scheme.scheme_id, corrupted_pubkey, sig, msg), std::string(scheme.name) + ": corrupted pubkey unexpectedly verified");
    }
}

BOOST_AUTO_TEST_CASE(consensus_pqc_activation_height_logic)
{
    Consensus::Params params;
    params.PQCHeight = 120;

    BOOST_CHECK_EQUAL(params.DeploymentHeight(Consensus::DEPLOYMENT_PQC), 120);
}

BOOST_AUTO_TEST_CASE(consensus_pqc_witness_dummy_roundtrip)
{
    const auto test_case = BuildValidDummyPqcWitnessCase();
    const ScriptError err = VerifyPqcWitnessCase(test_case, test_case.witness, /*expect_success=*/true);
    BOOST_CHECK_EQUAL(err, SCRIPT_ERR_OK);
}

BOOST_AUTO_TEST_CASE(consensus_pqc_witness_reject_vectors)
{
    const auto test_case = BuildValidDummyPqcWitnessCase();

    {
        auto witness = test_case.witness;
        witness.stack.pop_back();
        const ScriptError err = VerifyPqcWitnessCase(test_case, witness, /*expect_success=*/false);
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }

    {
        auto witness = test_case.witness;
        witness.stack[1].pop_back();
        const ScriptError err = VerifyPqcWitnessCase(test_case, witness, /*expect_success=*/false);
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }

    // stack[2] = scheme_id: unknown scheme id
    {
        auto witness = test_case.witness;
        witness.stack[2] = {0xff};
        const ScriptError err = VerifyPqcWitnessCase(test_case, witness, /*expect_success=*/false);
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }

    // stack[2] = scheme_id: two bytes instead of one
    {
        auto witness = test_case.witness;
        witness.stack[2] = {0x01, 0x00};
        const ScriptError err = VerifyPqcWitnessCase(test_case, witness, /*expect_success=*/false);
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }

    // stack[3] = pqc_pubkey: empty pubkey
    {
        auto witness = test_case.witness;
        witness.stack[3].clear();
        const ScriptError err = VerifyPqcWitnessCase(test_case, witness, /*expect_success=*/false);
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }

    // stack[4] = pqc_sig: corrupted signature
    {
        auto witness = test_case.witness;
        witness.stack[4][0] ^= 0x01;
        const ScriptError err = VerifyPqcWitnessCase(test_case, witness, /*expect_success=*/false);
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }

    // stack[1] = internal_key P: corrupted P breaks tweak check
    {
        auto witness = test_case.witness;
        witness.stack[1][0] ^= 0x01;
        const ScriptError err = VerifyPqcWitnessCase(test_case, witness, /*expect_success=*/false);
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }

    // stack[0] = schnorr_sig: corrupted Schnorr signature
    {
        auto witness = test_case.witness;
        witness.stack[0][0] ^= 0x01;
        const ScriptError err = VerifyPqcWitnessCase(test_case, witness, /*expect_success=*/false);
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_SCHNORR_SIG);
    }

    // stack[3] = pqc_pubkey: oversized pubkey
    {
        auto witness = test_case.witness;
        witness.stack[3].resize(65, 0x42);
        const ScriptError err = VerifyPqcWitnessCase(test_case, witness, /*expect_success=*/false);
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }

    // stack[4] = pqc_sig: oversized signature
    {
        auto witness = test_case.witness;
        witness.stack[4].push_back(0x00);
        const ScriptError err = VerifyPqcWitnessCase(test_case, witness, /*expect_success=*/false);
        BOOST_CHECK_EQUAL(err, SCRIPT_ERR_WITNESS_PROGRAM_MISMATCH);
    }
}

BOOST_AUTO_TEST_CASE(policy_pqc_witness_signature_with_annex_tag_prefix_is_standard)
{
    const auto test_case = BuildValidDummyPqcWitnessCase();

    auto witness = test_case.witness;
    BOOST_REQUIRE_EQUAL(witness.stack.size(), 5U);
    BOOST_REQUIRE(!witness.stack[4].empty());
    witness.stack[4][0] = ANNEX_TAG;

    CCoinsView coins_dummy;
    CCoinsViewCache coins(&coins_dummy);
    AddCoins(coins, test_case.credit_tx, /*nHeight=*/1, /*check=*/false);

    auto spend_tx = test_case.spend_tx;
    spend_tx.vin[0].scriptWitness = witness;

    BOOST_CHECK(IsWitnessStandard(CTransaction{spend_tx}, coins, /*enable_pqc_v2=*/true));
}

BOOST_AUTO_TEST_SUITE_END()

