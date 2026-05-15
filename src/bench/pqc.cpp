// Copyright (c) 2026
// Distributed under the MIT software license, see the accompanying
// file COPYING or http://www.opensource.org/licenses/mit-license.php.

#include <addresstype.h>
#include <bench/bench.h>
#include <crypto/pqc.h>
#include <hash.h>
#include <key.h>
#include <primitives/transaction.h>
#include <pubkey.h>
#include <script/interpreter.h>
#include <script/script.h>
#include <uint256.h>

#include <array>
#include <cassert>
#include <optional>
#include <span>
#include <utility>
#include <vector>

namespace {

enum class BenchMetric {
    KEYGEN,
    SIGN,
    VERIFY,
    VERIFY_SCRIPT,
};

struct ScriptBenchCase
{
    CScript script_pub_key;
    CMutableTransaction spend_tx;
    CAmount amount;
    CScriptWitness witness;
    PrecomputedTransactionData txdata;
    script_verify_flags flags;
};

static constexpr std::array<uint8_t, 32> BENCH_MSG{
    0x43, 0x4f, 0x44, 0x45, 0x58, 0x2d, 0x50, 0x51,
    0x43, 0x2d, 0x42, 0x45, 0x4e, 0x43, 0x48, 0x2d,
    0x4d, 0x53, 0x47, 0x2d, 0x33, 0x32, 0x42, 0x59,
    0x54, 0x45, 0x53, 0x2d, 0x21, 0x21, 0x21, 0x21,
};

uint64_t BitcoinMinEpochIterations(BenchMetric metric)
{
    switch (metric) {
    case BenchMetric::KEYGEN:
        return 8000;
    case BenchMetric::SIGN:
        return 2000;
    case BenchMetric::VERIFY:
        return 5000;
    case BenchMetric::VERIFY_SCRIPT:
        return 5000;
    }
    assert(false);
}

uint64_t PqcMinEpochIterations(uint8_t scheme_id, BenchMetric metric)
{
    const auto scheme = static_cast<pqc::SchemeId>(scheme_id);
    switch (metric) {
    case BenchMetric::KEYGEN:
        switch (scheme) {
        case pqc::SchemeId::DUMMY_SHA256:
            return 50'000'000;
        case pqc::SchemeId::DILITHIUM2:
            return 6000;
        case pqc::SchemeId::FALCON512:
            return 32;
        case pqc::SchemeId::MAYO1:
            return 12'000;
        case pqc::SchemeId::SPHINCS_SHA2_128F:
            return 600;
        }
        break;
    case BenchMetric::SIGN:
        switch (scheme) {
        case pqc::SchemeId::DUMMY_SHA256:
            return 2'000'000;
        case pqc::SchemeId::DILITHIUM2:
            return 2500;
        case pqc::SchemeId::FALCON512:
            return 800;
        case pqc::SchemeId::MAYO1:
            return 3000;
        case pqc::SchemeId::SPHINCS_SHA2_128F:
            return 150;
        }
        break;
    case BenchMetric::VERIFY:
        switch (scheme) {
        case pqc::SchemeId::DUMMY_SHA256:
            return 2'000'000;
        case pqc::SchemeId::DILITHIUM2:
            return 7000;
        case pqc::SchemeId::FALCON512:
            return 5000;
        case pqc::SchemeId::MAYO1:
            return 10'000;
        case pqc::SchemeId::SPHINCS_SHA2_128F:
            return 400;
        }
        break;
    case BenchMetric::VERIFY_SCRIPT:
        switch (scheme) {
        case pqc::SchemeId::DUMMY_SHA256:
            return 5000;
        case pqc::SchemeId::DILITHIUM2:
            return 2500;
        case pqc::SchemeId::FALCON512:
            return 2000;
        case pqc::SchemeId::MAYO1:
            return 2500;
        case pqc::SchemeId::SPHINCS_SHA2_128F:
            return 500;
        }
        break;
    }
    return 1000;
}

ECC_Context& GetBenchECC()
{
    static ECC_Context ecc_context{};
    return ecc_context;
}

std::pair<std::vector<uint8_t>, std::vector<uint8_t>> GeneratePqcKeyMaterial(uint8_t scheme_id)
{
    std::vector<uint8_t> pubkey;
    std::vector<uint8_t> seckey;
    const bool ok = pqc::GenerateKeypair(scheme_id, pubkey, seckey);
    assert(ok);
    return {std::move(pubkey), std::move(seckey)};
}

std::optional<ScriptBenchCase> BuildPqcScriptBenchCase(uint8_t scheme_id)
{
    (void)GetBenchECC();

    const auto limits = pqc::GetLimits(scheme_id);
    if (!limits.has_value()) return std::nullopt;

    const auto [pqc_pubkey, pqc_seckey] = GeneratePqcKeyMaterial(scheme_id);
    const uint256 commit = ComputePQCCommitment(scheme_id, pqc_pubkey);

    CKey internal_key;
    XOnlyPubKey internal_xonly;
    std::optional<std::pair<XOnlyPubKey, bool>> tweaked;
    for (int i = 0; i < 64; ++i) {
        internal_key = GenerateRandomKey(/*compressed=*/true);
        const CPubKey internal_pubkey = internal_key.GetPubKey();
        if (!internal_pubkey.IsFullyValid()) continue;
        internal_xonly = XOnlyPubKey{internal_pubkey};
        tweaked = internal_xonly.CreateTapTweak(&commit);
        if (tweaked.has_value() && !tweaked->second) break;
        tweaked = std::nullopt;
    }
    assert(tweaked.has_value());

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
    const bool sighash_ok = SignatureHashSchnorr(
        sighash,
        execdata,
        tx_to_sign,
        /*in_pos=*/0,
        /*hash_type=*/0,
        SigVersion::TAPROOT,
        txdata,
        MissingDataBehavior::FAIL);
    assert(sighash_ok);

    std::array<unsigned char, 64> schnorr_sig;
    const bool schnorr_ok = internal_key.SignSchnorr(sighash, schnorr_sig, &commit, uint256{});
    assert(schnorr_ok);

    std::vector<uint8_t> pqc_sig;
    const auto msg = std::span<const uint8_t>{sighash.begin(), sighash.size()};
    const bool pqc_ok = pqc::Sign(scheme_id, pqc_seckey, msg, pqc_sig);
    assert(pqc_ok);

    CScriptWitness witness;
    witness.stack.reserve(5);
    witness.stack.emplace_back(schnorr_sig.begin(), schnorr_sig.end());
    witness.stack.emplace_back(internal_xonly.begin(), internal_xonly.end());
    witness.stack.emplace_back(std::vector<unsigned char>{scheme_id});
    witness.stack.emplace_back(pqc_pubkey.begin(), pqc_pubkey.end());
    witness.stack.emplace_back(pqc_sig.begin(), pqc_sig.end());

    return ScriptBenchCase{
        .script_pub_key = script_pub_key,
        .spend_tx = std::move(spend_tx),
        .amount = amount,
        .witness = std::move(witness),
        .txdata = std::move(txdata),
        .flags = SCRIPT_VERIFY_P2SH | SCRIPT_VERIFY_WITNESS | SCRIPT_VERIFY_TAPROOT | SCRIPT_VERIFY_EXPERIMENTAL_PQC,
    };
}

ScriptBenchCase BuildTaprootScriptBenchCase()
{
    (void)GetBenchECC();

    const CKey internal_key = GenerateRandomKey(/*compressed=*/true);
    const XOnlyPubKey internal_xonly{internal_key.GetPubKey()};
    const auto tweaked = internal_xonly.CreateTapTweak(nullptr);
    assert(tweaked.has_value());
    const XOnlyPubKey output_key = tweaked->first;
    const CScript script_pub_key = GetScriptForDestination(WitnessV1Taproot{output_key});

    static constexpr CAmount amount{1 * COIN};
    CMutableTransaction credit_tx;
    credit_tx.vin.emplace_back();
    credit_tx.vout.emplace_back(amount, script_pub_key);

    CMutableTransaction spend_tx;
    spend_tx.vin.emplace_back(COutPoint{credit_tx.GetHash(), 0});
    spend_tx.vout.emplace_back(amount - 1000, CScript{} << OP_TRUE);

    const CTransaction tx_to_sign{spend_tx};
    PrecomputedTransactionData txdata;
    txdata.Init(tx_to_sign, {credit_tx.vout[0]}, /*force=*/true);

    ScriptExecutionData execdata;
    execdata.m_annex_init = true;
    execdata.m_annex_present = false;

    uint256 sighash;
    const bool sighash_ok = SignatureHashSchnorr(
        sighash,
        execdata,
        tx_to_sign,
        /*in_pos=*/0,
        /*hash_type=*/0,
        SigVersion::TAPROOT,
        txdata,
        MissingDataBehavior::FAIL);
    assert(sighash_ok);

    const uint256 merkle_root;
    std::array<unsigned char, 64> schnorr_sig;
    const bool sign_ok = internal_key.SignSchnorr(sighash, schnorr_sig, &merkle_root, uint256{});
    assert(sign_ok);

    CScriptWitness witness;
    witness.stack.emplace_back(schnorr_sig.begin(), schnorr_sig.end());
    spend_tx.vout[0].nValue = amount - 1000;

    return ScriptBenchCase{
        .script_pub_key = script_pub_key,
        .spend_tx = std::move(spend_tx),
        .amount = amount,
        .witness = std::move(witness),
        .txdata = std::move(txdata),
        .flags = SCRIPT_VERIFY_P2SH | SCRIPT_VERIFY_WITNESS | SCRIPT_VERIFY_TAPROOT,
    };
}

ScriptBenchCase BuildSegWitV0ScriptBenchCase()
{
    (void)GetBenchECC();

    const CKey key = GenerateRandomKey(/*compressed=*/true);
    const CPubKey pubkey = key.GetPubKey();
    uint160 pubkey_hash;
    CHash160().Write(std::span{pubkey.begin(), pubkey.size()}).Finalize(pubkey_hash);

    const CScript script_pub_key = GetScriptForDestination(WitnessV0KeyHash{pubkey});

    static constexpr CAmount amount{1 * COIN};
    CMutableTransaction credit_tx;
    credit_tx.vin.emplace_back();
    credit_tx.vout.emplace_back(amount, script_pub_key);

    CMutableTransaction spend_tx;
    spend_tx.vin.emplace_back(COutPoint{credit_tx.GetHash(), 0});
    spend_tx.vout.emplace_back(amount - 1000, CScript{} << OP_TRUE);

    const CScript wit_script_pub_key = CScript{} << OP_DUP << OP_HASH160 << ToByteVector(pubkey_hash) << OP_EQUALVERIFY << OP_CHECKSIG;
    std::vector<unsigned char> ecdsa_sig;
    const bool sign_ok = key.Sign(
        SignatureHash(wit_script_pub_key, spend_tx, 0, SIGHASH_ALL, amount, SigVersion::WITNESS_V0),
        ecdsa_sig);
    assert(sign_ok);
    ecdsa_sig.push_back(static_cast<unsigned char>(SIGHASH_ALL));

    CScriptWitness witness;
    witness.stack.emplace_back(ecdsa_sig.begin(), ecdsa_sig.end());
    witness.stack.emplace_back(pubkey.begin(), pubkey.end());

    const CTransaction tx_to_verify{spend_tx};
    PrecomputedTransactionData txdata;
    txdata.Init(tx_to_verify, {credit_tx.vout[0]}, /*force=*/true);

    return ScriptBenchCase{
        .script_pub_key = script_pub_key,
        .spend_tx = std::move(spend_tx),
        .amount = amount,
        .witness = std::move(witness),
        .txdata = std::move(txdata),
        .flags = SCRIPT_VERIFY_P2SH | SCRIPT_VERIFY_WITNESS,
    };
}

void BenchBitcoinTaprootKeygen(benchmark::Bench& bench)
{
    (void)GetBenchECC();
    bench.minEpochIterations(BitcoinMinEpochIterations(BenchMetric::KEYGEN)).batch(1).unit("keypair").run([&] {
        const CKey key = GenerateRandomKey(/*compressed=*/true);
        const CPubKey pubkey = key.GetPubKey();
        const XOnlyPubKey xonly{pubkey};
        ankerl::nanobench::doNotOptimizeAway(key);
        ankerl::nanobench::doNotOptimizeAway(pubkey);
        ankerl::nanobench::doNotOptimizeAway(xonly);
    });
}

void BenchBitcoinTaprootSign(benchmark::Bench& bench)
{
    (void)GetBenchECC();
    const CKey key = GenerateRandomKey(/*compressed=*/true);
    const uint256 merkle_root;
    std::array<unsigned char, 64> sig;

    bench.minEpochIterations(BitcoinMinEpochIterations(BenchMetric::SIGN)).batch(1).unit("sig").run([&] {
        const bool ok = key.SignSchnorr(uint256{BENCH_MSG}, sig, &merkle_root, uint256{});
        assert(ok);
        ankerl::nanobench::doNotOptimizeAway(sig);
    });
}

void BenchBitcoinTaprootVerify(benchmark::Bench& bench)
{
    (void)GetBenchECC();
    const CKey key = GenerateRandomKey(/*compressed=*/true);
    const XOnlyPubKey internal_xonly{key.GetPubKey()};
    const auto tweaked = internal_xonly.CreateTapTweak(nullptr);
    assert(tweaked.has_value());
    const XOnlyPubKey pubkey = tweaked->first;
    const uint256 merkle_root;
    std::array<unsigned char, 64> sig;
    const bool sign_ok = key.SignSchnorr(uint256{BENCH_MSG}, sig, &merkle_root, uint256{});
    assert(sign_ok);

    bench.minEpochIterations(BitcoinMinEpochIterations(BenchMetric::VERIFY)).batch(1).unit("verify").run([&] {
        const bool ok = pubkey.VerifySchnorr(uint256{BENCH_MSG}, sig);
        assert(ok);
        ankerl::nanobench::doNotOptimizeAway(ok);
    });
}

void BenchBitcoinTaprootVerifyScript(benchmark::Bench& bench)
{
    const auto script_case = BuildTaprootScriptBenchCase();

    bench.minEpochIterations(BitcoinMinEpochIterations(BenchMetric::VERIFY_SCRIPT)).batch(1).unit("input").run([&] {
        ScriptError err{SCRIPT_ERR_UNKNOWN_ERROR};
        const bool ok = VerifyScript(
            CScript{},
            script_case.script_pub_key,
            &script_case.witness,
            script_case.flags,
            MutableTransactionSignatureChecker(&script_case.spend_tx, 0, script_case.amount, script_case.txdata, MissingDataBehavior::ASSERT_FAIL),
            &err);
        assert(ok);
        assert(err == SCRIPT_ERR_OK);
        ankerl::nanobench::doNotOptimizeAway(ok);
    });
}

void BenchBitcoinSegWitV0Keygen(benchmark::Bench& bench)
{
    (void)GetBenchECC();
    bench.minEpochIterations(BitcoinMinEpochIterations(BenchMetric::KEYGEN)).batch(1).unit("keypair").run([&] {
        const CKey key = GenerateRandomKey(/*compressed=*/true);
        const CPubKey pubkey = key.GetPubKey();
        ankerl::nanobench::doNotOptimizeAway(key);
        ankerl::nanobench::doNotOptimizeAway(pubkey);
    });
}

void BenchBitcoinSegWitV0Sign(benchmark::Bench& bench)
{
    (void)GetBenchECC();
    const CKey key = GenerateRandomKey(/*compressed=*/true);
    std::vector<unsigned char> sig;

    bench.minEpochIterations(BitcoinMinEpochIterations(BenchMetric::SIGN)).batch(1).unit("sig").run([&] {
        sig.clear();
        const bool ok = key.Sign(uint256{BENCH_MSG}, sig);
        assert(ok);
        ankerl::nanobench::doNotOptimizeAway(sig);
    });
}

void BenchBitcoinSegWitV0Verify(benchmark::Bench& bench)
{
    (void)GetBenchECC();
    const CKey key = GenerateRandomKey(/*compressed=*/true);
    const CPubKey pubkey = key.GetPubKey();
    std::vector<unsigned char> sig;
    const bool sign_ok = key.Sign(uint256{BENCH_MSG}, sig);
    assert(sign_ok);

    bench.minEpochIterations(BitcoinMinEpochIterations(BenchMetric::VERIFY)).batch(1).unit("verify").run([&] {
        const bool ok = pubkey.Verify(uint256{BENCH_MSG}, sig);
        assert(ok);
        ankerl::nanobench::doNotOptimizeAway(ok);
    });
}

void BenchBitcoinSegWitV0VerifyScript(benchmark::Bench& bench)
{
    const auto script_case = BuildSegWitV0ScriptBenchCase();

    bench.minEpochIterations(BitcoinMinEpochIterations(BenchMetric::VERIFY_SCRIPT)).batch(1).unit("input").run([&] {
        ScriptError err{SCRIPT_ERR_UNKNOWN_ERROR};
        const bool ok = VerifyScript(
            CScript{},
            script_case.script_pub_key,
            &script_case.witness,
            script_case.flags,
            MutableTransactionSignatureChecker(&script_case.spend_tx, 0, script_case.amount, script_case.txdata, MissingDataBehavior::ASSERT_FAIL),
            &err);
        assert(ok);
        assert(err == SCRIPT_ERR_OK);
        ankerl::nanobench::doNotOptimizeAway(ok);
    });
}

void BenchPqcKeygen(benchmark::Bench& bench, uint8_t scheme_id)
{
    if (!pqc::GetLimits(scheme_id).has_value()) return;
    bench.minEpochIterations(PqcMinEpochIterations(scheme_id, BenchMetric::KEYGEN)).batch(1).unit("keypair").run([&] {
        std::vector<uint8_t> pubkey;
        std::vector<uint8_t> seckey;
        const bool ok = pqc::GenerateKeypair(scheme_id, pubkey, seckey);
        assert(ok);
        ankerl::nanobench::doNotOptimizeAway(pubkey);
        ankerl::nanobench::doNotOptimizeAway(seckey);
    });
}

void BenchPqcSign(benchmark::Bench& bench, uint8_t scheme_id)
{
    if (!pqc::GetLimits(scheme_id).has_value()) return;
    const auto [pubkey, seckey] = GeneratePqcKeyMaterial(scheme_id);
    (void)pubkey;
    bench.minEpochIterations(PqcMinEpochIterations(scheme_id, BenchMetric::SIGN)).batch(1).unit("sig").run([&] {
        std::vector<uint8_t> sig;
        const bool ok = pqc::Sign(scheme_id, seckey, BENCH_MSG, sig);
        assert(ok);
        ankerl::nanobench::doNotOptimizeAway(sig);
    });
}

void BenchPqcVerify(benchmark::Bench& bench, uint8_t scheme_id)
{
    if (!pqc::GetLimits(scheme_id).has_value()) return;
    const auto [pubkey, seckey] = GeneratePqcKeyMaterial(scheme_id);
    std::vector<uint8_t> sig;
    const bool sign_ok = pqc::Sign(scheme_id, seckey, BENCH_MSG, sig);
    assert(sign_ok);

    bench.minEpochIterations(PqcMinEpochIterations(scheme_id, BenchMetric::VERIFY)).batch(1).unit("verify").run([&] {
        const bool ok = pqc::Verify(scheme_id, pubkey, sig, BENCH_MSG);
        assert(ok);
        ankerl::nanobench::doNotOptimizeAway(ok);
    });
}

void BenchPqcVerifyScript(benchmark::Bench& bench, uint8_t scheme_id)
{
    const auto script_case = BuildPqcScriptBenchCase(scheme_id);
    if (!script_case.has_value()) return;

    bench.minEpochIterations(PqcMinEpochIterations(scheme_id, BenchMetric::VERIFY_SCRIPT)).batch(1).unit("input").run([&] {
        ScriptError err{SCRIPT_ERR_UNKNOWN_ERROR};
        const bool ok = VerifyScript(
            CScript{},
            script_case->script_pub_key,
            &script_case->witness,
            script_case->flags,
            MutableTransactionSignatureChecker(&script_case->spend_tx, 0, script_case->amount, script_case->txdata, MissingDataBehavior::ASSERT_FAIL),
            &err);
        assert(ok);
        assert(err == SCRIPT_ERR_OK);
        ankerl::nanobench::doNotOptimizeAway(ok);
    });
}

#define PQC_BENCHES(NAME, SCHEME)                                                     \
    static void PQCKeyGen_##NAME(benchmark::Bench& bench) { BenchPqcKeygen(bench, static_cast<uint8_t>(SCHEME)); }        \
    static void PQCSign_##NAME(benchmark::Bench& bench) { BenchPqcSign(bench, static_cast<uint8_t>(SCHEME)); }            \
    static void PQCVerify_##NAME(benchmark::Bench& bench) { BenchPqcVerify(bench, static_cast<uint8_t>(SCHEME)); }        \
    static void PQCVerifyScript_##NAME(benchmark::Bench& bench) { BenchPqcVerifyScript(bench, static_cast<uint8_t>(SCHEME)); } \
    BENCHMARK(PQCKeyGen_##NAME);                                                                                           \
    BENCHMARK(PQCSign_##NAME);                                                                                             \
    BENCHMARK(PQCVerify_##NAME);                                                                                           \
    BENCHMARK(PQCVerifyScript_##NAME)

PQC_BENCHES(Dummy, pqc::SchemeId::DUMMY_SHA256);
PQC_BENCHES(Dilithium2, pqc::SchemeId::DILITHIUM2);
PQC_BENCHES(Falcon512, pqc::SchemeId::FALCON512);
PQC_BENCHES(MAYO1, pqc::SchemeId::MAYO1);
PQC_BENCHES(SPHINCS128f, pqc::SchemeId::SPHINCS_SHA2_128F);

static void BTCKeyGen_Taproot(benchmark::Bench& bench) { BenchBitcoinTaprootKeygen(bench); }
static void BTCSign_Taproot(benchmark::Bench& bench) { BenchBitcoinTaprootSign(bench); }
static void BTCVerify_Taproot(benchmark::Bench& bench) { BenchBitcoinTaprootVerify(bench); }
static void BTCVerifyScript_Taproot(benchmark::Bench& bench) { BenchBitcoinTaprootVerifyScript(bench); }
static void BTCKeyGen_SegWitV0(benchmark::Bench& bench) { BenchBitcoinSegWitV0Keygen(bench); }
static void BTCSign_SegWitV0(benchmark::Bench& bench) { BenchBitcoinSegWitV0Sign(bench); }
static void BTCVerify_SegWitV0(benchmark::Bench& bench) { BenchBitcoinSegWitV0Verify(bench); }
static void BTCVerifyScript_SegWitV0(benchmark::Bench& bench) { BenchBitcoinSegWitV0VerifyScript(bench); }
BENCHMARK(BTCKeyGen_SegWitV0);
BENCHMARK(BTCSign_SegWitV0);
BENCHMARK(BTCVerify_SegWitV0);
BENCHMARK(BTCVerifyScript_SegWitV0);
BENCHMARK(BTCKeyGen_Taproot);
BENCHMARK(BTCSign_Taproot);
BENCHMARK(BTCVerify_Taproot);
BENCHMARK(BTCVerifyScript_Taproot);

#undef PQC_BENCHES

} // namespace
