// Copyright (c) 2026
// Distributed under the MIT software license.

#include <consensus/amount.h>
#include <core_io.h>
#include <crypto/pqc.h>
#include <crypto/sha256.h>
#include <hash.h>
#include <key.h>
#include <key_io.h>
#include <node/types.h>
#include <primitives/transaction.h>
#include <psbt.h>
#include <random.h>
#include <rpc/util.h>
#include <script/interpreter.h>
#include <script/script.h>
#include <addresstype.h>
#include <span.h>
#include <uint256.h>
#include <univalue.h>
#include <util/strencodings.h>
#include <util/vector.h>

#include <wallet/rpc/util.h>
#include <wallet/wallet.h>

#include <array>
#include <map>
#include <optional>
#include <span>
#include <string>
#include <vector>

namespace wallet {

static int64_t GetIntLike(const UniValue& v, const char* name)
{
    if (v.isNum()) {
        return v.getInt<int64_t>();
    }
    if (v.isStr()) {
        const std::string& s = v.get_str();
        const auto parsed = ToIntegral<int64_t>(s);
        if (!parsed.has_value()) {
            throw JSONRPCError(RPC_INVALID_PARAMETER,
                strprintf("%s must be an integer (got \"%s\")", name, s));
        }
        return *parsed;
    }
    throw JSONRPCError(RPC_INVALID_PARAMETER,
        strprintf("%s must be an integer", name));
}

static PQCPSBTSigningData ToPSBTSigningData(const CWallet::PQCKeyData& data)
{
    return PQCPSBTSigningData{
        .internal_pubkey = data.internal_pubkey,
        .pqc_scheme_id = data.pqc_scheme_id,
        .pqc_pubkey = data.pqc_pubkey,
    };
}

static PQCPSBTSigningData ResolveSigningData(
    const std::shared_ptr<CWallet>& pwallet,
    const XOnlyPubKey& program_q)
{
    const auto meta_opt = pwallet->GetPQCKeyData(program_q);
    if (!meta_opt.has_value()) {
        throw JSONRPCError(RPC_INVALID_ADDRESS_OR_KEY,
            "No PQC metadata found for this witness program in this wallet");
    }
    return ToPSBTSigningData(*meta_opt);
}

static PartiallySignedTransaction CreatePQCSpendPSBT(
    const std::shared_ptr<CWallet>& pwallet,
    const COutPoint& outpoint,
    const Coin& coin,
    const CTxDestination& dest,
    const CAmount fee)
{
    int witver{0};
    std::vector<unsigned char> witprog;
    if (!coin.out.scriptPubKey.IsWitnessProgram(witver, witprog) ||
        !IsExperimentalPQCWitnessProgram(witver, witprog)) {
        throw JSONRPCError(RPC_INVALID_PARAMETER, "UTXO is not a witness v2 32-byte program");
    }

    const XOnlyPubKey program_q{witprog};
    const auto signing_data = ResolveSigningData(pwallet, program_q);

    const auto lim = pqc::GetLimits(signing_data.pqc_scheme_id);
    if (!lim.has_value() ||
        signing_data.pqc_pubkey.size() < lim->pubkey_min ||
        signing_data.pqc_pubkey.size() > lim->pubkey_max) {
        throw JSONRPCError(RPC_INVALID_PARAMETER, "Unsupported wallet PQC metadata or invalid pqc_pubkey length");
    }

    if (fee < 0) throw JSONRPCError(RPC_INVALID_PARAMETER, "Invalid fee");
    if (coin.out.nValue <= fee) throw JSONRPCError(RPC_WALLET_INSUFFICIENT_FUNDS, "UTXO value too small for requested fee");

    CMutableTransaction mtx;
    mtx.vin.emplace_back(outpoint);
    mtx.vout.emplace_back(coin.out.nValue - fee, GetScriptForDestination(dest));

    PartiallySignedTransaction psbtx(mtx);
    psbtx.inputs.at(0).witness_utxo = coin.out;
    SetPQCPSBTInputData(psbtx.inputs.at(0), signing_data);
    return psbtx;
}

static UniValue EncodePSBTResult(const PartiallySignedTransaction& psbtx)
{
    DataStream ss;
    ss << psbtx;
    UniValue out(UniValue::VOBJ);
    out.pushKV("psbt", EncodeBase64(ss.str()));
    out.pushKV("txid", psbtx.tx->GetHash().GetHex());
    return out;
}

RPCHelpMan getnewpqcaddress()
{
    return RPCHelpMan{
        "getnewpqcaddress",
        "Create a new experimental PQC witness v2 address (regtest-focused).\n"
        "The address is a witness v2 program OP_2 <32B> where the program is a Taproot-style tweaked x-only pubkey.\n"
        "Spends require a witness stack with Schnorr + PQC signatures as implemented in this experimental fork.\n"
        "Relay and mining acceptance still require runtime activation (regtest: -testactivationheight=pqc@<height>).",
        {
            {"pqc_scheme_id", RPCArg::Type::STR, RPCArg::Optional::OMITTED, "Stable PQC protocol scheme id (default 16 = dilithium2; 1 = dummy-sha256; 17 = falcon-512; 18 = mayo-1; 19 = sphincs-sha2-128f-simple). A known scheme may still be unavailable if the exact backend symbol is missing or mismatched at runtime."},
            {"pqc_pubkey_len", RPCArg::Type::STR, RPCArg::Optional::OMITTED, "Length of random PQC pubkey to generate (default 32, max 64 for dummy only)"},
        },
        RPCResult{RPCResult::Type::OBJ, "", "",
                  {
                      {RPCResult::Type::STR, "address", "bech32m address (witness v2)"},
                      {RPCResult::Type::STR_HEX, "scriptPubKey", "output script"},
                      {RPCResult::Type::STR_HEX, "program", "32-byte witness program (x-only pubkey Q)"},
                      {RPCResult::Type::STR_HEX, "internal_pubkey", "32-byte internal x-only pubkey P"},
                      {RPCResult::Type::NUM, "pqc_scheme_id", "Stable PQC protocol scheme id"},
                      {RPCResult::Type::STR, "pqc_scheme_name", "Canonical scheme name"},
                      {RPCResult::Type::STR_HEX, "pqc_pubkey", "PQC public key bytes"},
                      {RPCResult::Type::STR_HEX, "commit", "TaggedHash(\"PQCCommit\", versioned commitment envelope) used as Taproot merkle_root"},
                      {RPCResult::Type::STR_HEX, "commitment_payload", "Serialized versioned PQC commitment envelope"},
                  }},
        RPCExamples{HelpExampleCli("getnewpqcaddress", "1 32") + HelpExampleRpc("getnewpqcaddress", "1, 32")},
        [&](const RPCHelpMan& self, const JSONRPCRequest& request) -> UniValue {
            const std::shared_ptr<CWallet> pwallet = GetWalletForJSONRPCRequest(request);
            if (!pwallet) return UniValue::VNULL;
            EnsureWalletIsUnlocked(*pwallet);

            const bool explicit_scheme = request.params.size() > 0 && !request.params[0].isNull();
            const uint8_t scheme_id = explicit_scheme
                ? static_cast<uint8_t>(GetIntLike(request.params[0], "pqc_scheme_id"))
                : static_cast<uint8_t>(pqc::SchemeId::DILITHIUM2);
            const auto* scheme = pqc::GetSchemeDefinition(scheme_id);
            const auto lim = pqc::GetLimits(scheme_id);
            if (!explicit_scheme && !pqc::IsSchemeAvailable(scheme_id)) {
                throw JSONRPCError(RPC_INVALID_PARAMETER,
                    "Default pqc_scheme_id 16 (dilithium2) is unavailable in this build/runtime; specify pqc_scheme_id explicitly");
            }
            if (scheme == nullptr || !lim.has_value()) throw JSONRPCError(RPC_INVALID_PARAMETER, "Unknown/unsupported pqc_scheme_id");

            std::vector<uint8_t> pqc_pubkey;
            std::vector<uint8_t> pqc_seckey;
            if (scheme_id == static_cast<uint8_t>(pqc::SchemeId::DUMMY_SHA256)) {
                int pk_len = request.params.size() > 1 && !request.params[1].isNull()
                    ? (int)GetIntLike(request.params[1], "pqc_pubkey_len")
                    : 32;
                if (pk_len <= 0 || (size_t)pk_len < lim->pubkey_min || (size_t)pk_len > lim->pubkey_max) {
                    throw JSONRPCError(RPC_INVALID_PARAMETER, "Invalid pqc_pubkey_len for selected scheme");
                }
                pqc_pubkey.resize((size_t)pk_len);
                GetStrongRandBytes(pqc_pubkey);
                // Dummy backend expects seckey bytes to match pubkey input.
                pqc_seckey = pqc_pubkey;
            } else {
                if (request.params.size() > 1 && !request.params[1].isNull()) {
                    throw JSONRPCError(RPC_INVALID_PARAMETER, "pqc_pubkey_len is not supported for selected scheme");
                }
                if (!pqc::GenerateKeypair(scheme_id, pqc_pubkey, pqc_seckey)) {
                    throw JSONRPCError(RPC_INTERNAL_ERROR, strprintf(
                        "Failed to generate PQC keypair for scheme %u (%s unavailable or runtime metadata mismatch)",
                        scheme_id, scheme->scheme_name));
                }
            }

            // Generate an internal secp256k1 key. Retry until a valid tweak with even-y result
            // (parity == false) is produced, so the parity is implicitly 0 and need not be
            // transmitted in the witness stack.
            CKey internal_key;
            XOnlyPubKey internal_xonly;
            uint256 commit;
            std::optional<std::pair<XOnlyPubKey, bool>> tweaked;
            for (int i = 0; i < 64; ++i) {
                internal_key = GenerateRandomKey(/*compressed=*/true);
                internal_xonly = XOnlyPubKey(internal_key.GetPubKey());
                commit = ComputePQCCommitment(scheme_id, pqc_pubkey);
                tweaked = internal_xonly.CreateTapTweak(&commit);
                if (tweaked.has_value() && !tweaked->second) break;
                tweaked = std::nullopt;
            }
            if (!tweaked.has_value()) {
                throw JSONRPCError(RPC_INTERNAL_ERROR, "Failed to create even-parity TapTweak for generated key");
            }

            const XOnlyPubKey program_q = tweaked->first;

            // Store metadata in wallet.
            CWallet::PQCKeyData data;
            data.internal_key = internal_key;
            data.pqc_scheme_id = scheme_id;
            data.pqc_pubkey = pqc_pubkey;
            data.pqc_seckey = pqc_seckey;
            if (!pwallet->SetPQCKeyData(program_q, data)) {
                throw JSONRPCError(RPC_WALLET_ERROR, "Failed to persist PQC metadata in wallet");
            }

            // Construct destination and script.
            const auto dest = WitnessUnknown{2, ToByteVector(program_q)};
            const CScript spk = GetScriptForDestination(dest);

            UniValue out(UniValue::VOBJ);
            out.pushKV("address", EncodeDestination(dest));
            out.pushKV("scriptPubKey", HexStr(spk));
            const auto program_bytes = ToByteVector(program_q);
            const auto internal_bytes = ToByteVector(internal_xonly);
            out.pushKV("program", HexStr(MakeUCharSpan(program_bytes)));
            out.pushKV("internal_pubkey", HexStr(MakeUCharSpan(internal_bytes)));
            out.pushKV("pqc_scheme_id", (uint64_t)scheme_id);
            out.pushKV("pqc_scheme_name", scheme->scheme_name);
            out.pushKV("pqc_pubkey", HexStr(pqc_pubkey));
            out.pushKV("commit", commit.GetHex());
            out.pushKV("commitment_payload", HexStr(SerializePQCCommitmentEnvelope(BuildPQCCommitmentEnvelope(scheme_id, pqc_pubkey))));
            return out;
        }};
}

RPCHelpMan spendpqc()
{
    return RPCHelpMan{
        "spendpqc",
        "Spend a UTXO locked with an experimental PQC witness v2 output.\n"
        "This is a convenience wrapper around createpqcpsbt + PSBT signing/finalization + broadcast.\n"
        "Broadcast acceptance still requires runtime activation (regtest: -testactivationheight=pqc@<height>).",
        {
            {"txid", RPCArg::Type::STR_HEX, RPCArg::Optional::NO, "Transaction id"},
            {"vout", RPCArg::Type::STR, RPCArg::Optional::NO, "Output index (string or number)"},
            {"destination", RPCArg::Type::STR, RPCArg::Optional::NO, "Destination address"},
            {"fee", RPCArg::Type::AMOUNT, RPCArg::Optional::OMITTED, "Fee to pay (default 0.00001000)"},
        },
        RPCResult{RPCResult::Type::OBJ, "", "",
                  {
                      {RPCResult::Type::STR_HEX, "txid", "transaction id"},
                      {RPCResult::Type::STR_HEX, "hex", "raw transaction hex"},
                      {RPCResult::Type::STR, "psbt", "base64 PSBT used for signing/finalization"},
                  }},
        RPCExamples{HelpExampleCli("spendpqc", "<txid> 0 bcrt1... 0.00001")},
        [&](const RPCHelpMan& self, const JSONRPCRequest& request) -> UniValue {
            const std::shared_ptr<CWallet> pwallet = GetWalletForJSONRPCRequest(request);
            if (!pwallet) return UniValue::VNULL;
            EnsureWalletIsUnlocked(*pwallet);

            const Txid txid = Txid::FromHex(request.params[0].get_str()).value_or(Txid{});
            if (txid.IsNull()) throw JSONRPCError(RPC_INVALID_PARAMETER, "Invalid txid");
            const int64_t vout_i64 = GetIntLike(request.params[1], "vout");
            if (vout_i64 < 0 || vout_i64 > std::numeric_limits<uint32_t>::max()) {
                throw JSONRPCError(RPC_INVALID_PARAMETER, "vout out of range");
            }
            const uint32_t vout = static_cast<uint32_t>(vout_i64);
            const COutPoint outpoint{txid, vout};

            // Look up UTXO in chain/mempool.
            std::map<COutPoint, Coin> coins;
            coins.emplace(outpoint, Coin{});
            pwallet->chain().findCoins(coins);
            const auto it = coins.find(outpoint);
            if (it == coins.end() || it->second.IsSpent()) {
                throw JSONRPCError(RPC_INVALID_ADDRESS_OR_KEY, "UTXO not found or already spent");
            }
            const Coin& coin = it->second;

            // Parse destination.
            const CTxDestination dest = DecodeDestination(request.params[2].get_str());
            if (!IsValidDestination(dest)) throw JSONRPCError(RPC_INVALID_ADDRESS_OR_KEY, "Invalid destination address");

            const CAmount fee = request.params.size() > 3 && !request.params[3].isNull() ? AmountFromValue(request.params[3]) : 1000; // 1000 sats default

            PartiallySignedTransaction psbtx = CreatePQCSpendPSBT(pwallet, outpoint, coin, dest, fee);
            bool complete{false};
            const auto err = pwallet->FillPSBT(psbtx, complete, std::nullopt, /*sign=*/true, /*bip32derivs=*/false, nullptr, /*finalize=*/true);
            if (err) throw JSONRPCPSBTError(*err);

            CMutableTransaction mtx;
            if (!FinalizeAndExtractPSBT(psbtx, mtx)) {
                throw JSONRPCError(RPC_WALLET_ERROR, "Failed to finalize PQC PSBT");
            }
            const CTransactionRef tx = MakeTransactionRef(std::move(mtx));

            std::string err_string;
            if (!pwallet->chain().broadcastTransaction(tx, /*max_tx_fee=*/MAX_MONEY, node::TxBroadcast::MEMPOOL_AND_BROADCAST_TO_ALL, err_string)) {
                throw JSONRPCError(RPC_TRANSACTION_ERROR, err_string.empty() ? "Transaction broadcast failed" : err_string);
            }

            UniValue out(UniValue::VOBJ);
            out.pushKV("txid", tx->GetHash().GetHex());
            out.pushKV("hex", EncodeHexTx(*tx));
            UniValue psbt_result = EncodePSBTResult(psbtx);
            out.pushKV("psbt", psbt_result["psbt"]);
            return out;
        }};
}

RPCHelpMan createpqcpsbt()
{
    return RPCHelpMan{
        "createpqcpsbt",
        "Create a PSBT for spending an experimental PQC witness v2 UTXO.\n"
        "The PSBT carries PQC public metadata in proprietary input fields so it can be signed by the wallet that owns the corresponding PQC secret keys.",
        {
            {"txid", RPCArg::Type::STR_HEX, RPCArg::Optional::NO, "Transaction id"},
            {"vout", RPCArg::Type::STR, RPCArg::Optional::NO, "Output index (string or number)"},
            {"destination", RPCArg::Type::STR, RPCArg::Optional::NO, "Destination address"},
            {"fee", RPCArg::Type::AMOUNT, RPCArg::Optional::OMITTED, "Fee to pay (default 0.00001000)"},
        },
        RPCResult{RPCResult::Type::OBJ, "", "",
                  {
                      {RPCResult::Type::STR, "psbt", "base64 PSBT"},
                      {RPCResult::Type::STR_HEX, "txid", "unsigned transaction id"},
                  }},
        RPCExamples{HelpExampleCli("createpqcpsbt", "<txid> 0 bcrt1... 0.00001")},
        [&](const RPCHelpMan& self, const JSONRPCRequest& request) -> UniValue {
            const std::shared_ptr<CWallet> pwallet = GetWalletForJSONRPCRequest(request);
            if (!pwallet) return UniValue::VNULL;

            const Txid txid = Txid::FromHex(request.params[0].get_str()).value_or(Txid{});
            if (txid.IsNull()) throw JSONRPCError(RPC_INVALID_PARAMETER, "Invalid txid");
            const int64_t vout_i64 = GetIntLike(request.params[1], "vout");
            if (vout_i64 < 0 || vout_i64 > std::numeric_limits<uint32_t>::max()) {
                throw JSONRPCError(RPC_INVALID_PARAMETER, "vout out of range");
            }
            const uint32_t vout = static_cast<uint32_t>(vout_i64);
            const COutPoint outpoint{txid, vout};

            std::map<COutPoint, Coin> coins;
            coins.emplace(outpoint, Coin{});
            pwallet->chain().findCoins(coins);
            const auto it = coins.find(outpoint);
            if (it == coins.end() || it->second.IsSpent()) {
                throw JSONRPCError(RPC_INVALID_ADDRESS_OR_KEY, "UTXO not found or already spent");
            }

            const CTxDestination dest = DecodeDestination(request.params[2].get_str());
            if (!IsValidDestination(dest)) throw JSONRPCError(RPC_INVALID_ADDRESS_OR_KEY, "Invalid destination address");
            const CAmount fee = request.params.size() > 3 && !request.params[3].isNull() ? AmountFromValue(request.params[3]) : 1000;

            return EncodePSBTResult(CreatePQCSpendPSBT(pwallet, outpoint, it->second, dest, fee));
        }};
}

} // namespace wallet
