#!/usr/bin/env python3
# Copyright (c) 2026
# Distributed under the MIT software license, see the accompanying
# file COPYING or http://www.opensource.org/licenses/mit-license.php.
"""Test experimental PQC wallet RPCs end-to-end.

This covers the wallet-convenience flow, the PSBT-based flow, and wallet
reload persistence for experimental PQC metadata.
"""

from decimal import Decimal

from test_framework.authproxy import JSONRPCException
from test_framework.blocktools import COINBASE_MATURITY
from test_framework.test_framework import BitcoinTestFramework, SkipTest
from test_framework.util import (
    assert_equal,
    assert_raises_rpc_error,
    find_vout_for_address,
)


class WalletPQCTest(BitcoinTestFramework):
    OQS_SCHEMES = [
        (16, "Dilithium2"),
        (17, "Falcon-512"),
        (18, "MAYO-1"),
        (19, "SPHINCS+-SHA2-128f-simple"),
    ]

    def set_test_params(self):
        self.setup_clean_chain = True
        self.num_nodes = 1
        self.extra_args = [["-fallbackfee=0.0001"]]
        self.supports_cli = False

    def skip_test_if_missing_module(self):
        self.skip_if_no_wallet()

    def wallet_rpc(self):
        return self.nodes[0].get_wallet_rpc(self.default_wallet_name)

    def restart_with_args(self, extra_args):
        self.restart_node(0, extra_args)
        assert_equal(self.nodes[0].listwallets(), [self.default_wallet_name])

    def first_available_oqs_address(self, wallet):
        last_error = None
        for scheme_id, scheme_name in self.OQS_SCHEMES:
            try:
                return scheme_id, scheme_name, wallet.getnewpqcaddress(str(scheme_id))
            except JSONRPCException as e:
                last_error = e
                if e.error["code"] == -8 and "Unknown/unsupported pqc_scheme_id" in e.error["message"]:
                    self.log.info(f"{scheme_name} not available in this build/runtime")
                    continue
                raise
        if last_error is not None:
            raise SkipTest("No OQS-backed PQC scheme is available in this build/runtime")
        raise SkipTest("No OQS-backed PQC scheme is available in this build/runtime")

    def run_test(self):
        self.log.info("Activate PQC, then mine mature funds for the wallet")
        self.restart_with_args(["-fallbackfee=0.0001", "-testactivationheight=pqc@1"])
        wallet = self.wallet_rpc()
        miner_address = wallet.getnewaddress()
        self.generatetoaddress(self.nodes[0], COINBASE_MATURITY + 1, miner_address)

        self.log.info("Exercise wallet-level reject cases before the happy path")
        assert_raises_rpc_error(-8, "Unknown/unsupported pqc_scheme_id", wallet.getnewpqcaddress, "255")
        assert_raises_rpc_error(-8, "Invalid pqc_pubkey_len for selected scheme", wallet.getnewpqcaddress, "1", "65")
        dummy_address = wallet.getnewpqcaddress("1", "32")
        assert_equal(dummy_address["pqc_scheme_id"], 1)
        assert "signing_data" not in dummy_address
        try:
            default_address = wallet.getnewpqcaddress()
            assert_equal(default_address["pqc_scheme_id"], 16)
            assert "signing_data" not in default_address
        except JSONRPCException as e:
            assert_equal(e.error["code"], -8)
            assert "Default pqc_scheme_id 16 (dilithium2) is unavailable" in e.error["message"]

        regular_address = wallet.getnewaddress()
        regular_txid = wallet.sendtoaddress(regular_address, Decimal("1"))
        regular_vout = find_vout_for_address(self.nodes[0], regular_txid, regular_address)
        self.generate(self.nodes[0], 1)
        assert_raises_rpc_error(
            -8,
            "UTXO is not a witness v2 32-byte program",
            wallet.spendpqc,
            regular_txid,
            str(regular_vout),
            wallet.getnewaddress(),
        )

        self.nodes[0].createwallet(wallet_name="observer", load_on_startup=False)
        observer = self.nodes[0].get_wallet_rpc("observer")
        _, _, foreign_pqc = self.first_available_oqs_address(observer)

        foreign_txid = wallet.sendtoaddress(foreign_pqc["address"], Decimal("1"))
        foreign_vout = find_vout_for_address(self.nodes[0], foreign_txid, foreign_pqc["address"])
        self.generate(self.nodes[0], 1)
        assert_raises_rpc_error(
            -5,
            "No PQC metadata found for this witness program",
            wallet.spendpqc,
            foreign_txid,
            str(foreign_vout),
            wallet.getnewaddress(),
        )

        self.log.info("Keep signing wallet-local: a foreign wallet cannot sign observer-owned PQC spends")
        foreign_destination = wallet.getnewaddress()
        pqc_psbt = observer.createpqcpsbt(
            foreign_txid,
            str(foreign_vout),
            foreign_destination,
            Decimal("0.00001"),
        )
        processed = wallet.walletprocesspsbt(psbt=pqc_psbt["psbt"])
        assert not processed["complete"]
        processed = observer.walletprocesspsbt(psbt=pqc_psbt["psbt"])
        assert processed["complete"]
        assert processed["hex"]
        foreign_spend_txid = self.nodes[0].sendrawtransaction(processed["hex"])
        assert_equal(foreign_spend_txid, pqc_psbt["txid"])
        decoded_foreign = self.nodes[0].decoderawtransaction(processed["hex"])
        witness = decoded_foreign["vin"][0]["txinwitness"]
        assert_equal(len(witness), 6)
        assert_equal(witness[1], foreign_pqc["internal_pubkey"])
        assert_equal(witness[3], f"{foreign_pqc['pqc_scheme_id']:02x}")
        assert_equal(witness[4], foreign_pqc["pqc_pubkey"])
        self.generate(self.nodes[0], 1)

        self.nodes[0].unloadwallet("observer")
        assert_equal(self.nodes[0].listwallets(), [self.default_wallet_name])

        self.log.info("Persist PQC metadata across unload/load before spending")
        self.nodes[0].createwallet(wallet_name="reload_owner", load_on_startup=False)
        reload_owner = self.nodes[0].get_wallet_rpc("reload_owner")
        reload_scheme_id, _, reload_pqc = self.first_available_oqs_address(reload_owner)
        reload_txid = wallet.sendtoaddress(reload_pqc["address"], Decimal("1"))
        reload_vout = find_vout_for_address(self.nodes[0], reload_txid, reload_pqc["address"])
        self.generate(self.nodes[0], 1)

        self.nodes[0].unloadwallet("reload_owner")
        assert_equal(self.nodes[0].listwallets(), [self.default_wallet_name])
        self.nodes[0].loadwallet("reload_owner")
        reload_owner = self.nodes[0].get_wallet_rpc("reload_owner")
        assert_equal(set(self.nodes[0].listwallets()), {self.default_wallet_name, "reload_owner"})

        reload_destination = wallet.getnewaddress()
        reload_psbt = reload_owner.createpqcpsbt(
            reload_txid,
            str(reload_vout),
            reload_destination,
            Decimal("0.00001"),
        )
        processed = wallet.walletprocesspsbt(psbt=reload_psbt["psbt"])
        assert not processed["complete"]
        processed = reload_owner.walletprocesspsbt(psbt=reload_psbt["psbt"])
        assert processed["complete"]
        assert processed["hex"]
        reload_spend_txid = self.nodes[0].sendrawtransaction(processed["hex"])
        assert_equal(reload_spend_txid, reload_psbt["txid"])
        assert reload_spend_txid in self.nodes[0].getrawmempool()
        decoded_reload = self.nodes[0].decoderawtransaction(processed["hex"])
        witness = decoded_reload["vin"][0]["txinwitness"]
        assert_equal(len(witness), 6)
        assert_equal(witness[1], reload_pqc["internal_pubkey"])
        assert_equal(witness[3], f"{reload_scheme_id:02x}")
        assert_equal(witness[4], reload_pqc["pqc_pubkey"])
        self.generate(self.nodes[0], 1)
        assert self.nodes[0].gettxout(reload_txid, reload_vout) is None

        self.nodes[0].unloadwallet("reload_owner")
        assert_equal(self.nodes[0].listwallets(), [self.default_wallet_name])

        self.log.info("Encrypt a PQC wallet, reload it locked, then unlock and spend")
        self.nodes[0].createwallet(wallet_name="encrypted_owner", load_on_startup=False)
        encrypted_owner = self.nodes[0].get_wallet_rpc("encrypted_owner")
        encrypted_scheme_id, _, encrypted_pqc = self.first_available_oqs_address(encrypted_owner)
        encrypted_txid = wallet.sendtoaddress(encrypted_pqc["address"], Decimal("1"))
        encrypted_vout = find_vout_for_address(self.nodes[0], encrypted_txid, encrypted_pqc["address"])
        self.generate(self.nodes[0], 1)

        passphrase = "pqc passphrase"
        encrypted_owner.encryptwallet(passphrase)
        assert_raises_rpc_error(
            -13,
            "Please enter the wallet passphrase",
            encrypted_owner.getnewpqcaddress,
            str(encrypted_scheme_id),
        )
        assert_raises_rpc_error(
            -13,
            "Please enter the wallet passphrase",
            encrypted_owner.spendpqc,
            encrypted_txid,
            str(encrypted_vout),
            wallet.getnewaddress(),
        )

        self.nodes[0].unloadwallet("encrypted_owner")
        assert_equal(self.nodes[0].listwallets(), [self.default_wallet_name])
        self.nodes[0].loadwallet("encrypted_owner")
        encrypted_owner = self.nodes[0].get_wallet_rpc("encrypted_owner")

        encrypted_destination = wallet.getnewaddress()
        encrypted_psbt = encrypted_owner.createpqcpsbt(
            encrypted_txid,
            str(encrypted_vout),
            encrypted_destination,
            Decimal("0.00001"),
        )
        assert_raises_rpc_error(
            -13,
            "Please enter the wallet passphrase",
            encrypted_owner.walletprocesspsbt,
            encrypted_psbt["psbt"],
        )

        encrypted_owner.walletpassphrase(passphrase, 60)
        post_encrypt_pqc = encrypted_owner.getnewpqcaddress(str(encrypted_scheme_id))
        assert_equal(post_encrypt_pqc["pqc_scheme_id"], encrypted_scheme_id)
        assert "signing_data" not in post_encrypt_pqc
        encrypted_owner.walletlock()
        assert_raises_rpc_error(
            -13,
            "Please enter the wallet passphrase",
            encrypted_owner.getnewpqcaddress,
            str(encrypted_scheme_id),
        )

        encrypted_owner.walletpassphrase(passphrase, 60)
        processed = encrypted_owner.walletprocesspsbt(encrypted_psbt["psbt"])
        assert processed["complete"]
        assert processed["hex"]
        encrypted_spend_txid = self.nodes[0].sendrawtransaction(processed["hex"])
        assert_equal(encrypted_spend_txid, encrypted_psbt["txid"])
        assert encrypted_spend_txid in self.nodes[0].getrawmempool()
        decoded_encrypted = self.nodes[0].decoderawtransaction(processed["hex"])
        witness = decoded_encrypted["vin"][0]["txinwitness"]
        assert_equal(len(witness), 6)
        assert_equal(witness[1], encrypted_pqc["internal_pubkey"])
        assert_equal(witness[3], f"{encrypted_scheme_id:02x}")
        assert_equal(witness[4], encrypted_pqc["pqc_pubkey"])
        encrypted_owner.walletlock()
        assert_raises_rpc_error(
            -13,
            "Please enter the wallet passphrase",
            encrypted_owner.getnewpqcaddress,
            str(encrypted_scheme_id),
        )
        self.generate(self.nodes[0], 1)
        assert self.nodes[0].gettxout(encrypted_txid, encrypted_vout) is None

        self.nodes[0].unloadwallet("encrypted_owner")
        assert_equal(self.nodes[0].listwallets(), [self.default_wallet_name])

        self.log.info("Create an OQS-backed PQC address and fund it")
        scheme_id, scheme_name, pqc_address = self.first_available_oqs_address(wallet)

        self.log.info(f"Selected {scheme_name} (scheme id {scheme_id}) for end-to-end PQC spend")
        assert_equal(pqc_address["pqc_scheme_id"], scheme_id)
        assert "signing_data" not in pqc_address
        funding_txid = wallet.sendtoaddress(pqc_address["address"], Decimal("1"))
        funding_vout = find_vout_for_address(self.nodes[0], funding_txid, pqc_address["address"])
        self.generate(self.nodes[0], 1)

        self.log.info("Spend the wallet-owned PQC UTXO through the convenience wrapper and inspect the witness")
        destination = wallet.getnewaddress()
        spend = wallet.spendpqc(funding_txid, str(funding_vout), destination)

        assert spend["txid"] in self.nodes[0].getrawmempool()
        assert spend["psbt"]

        decoded = self.nodes[0].decoderawtransaction(spend["hex"])
        witness = decoded["vin"][0]["txinwitness"]
        assert_equal(len(witness), 6)
        assert_equal(witness[1], pqc_address["internal_pubkey"])
        assert_equal(witness[3], f"{scheme_id:02x}")
        assert_equal(witness[4], pqc_address["pqc_pubkey"])
        assert_equal(len(bytes.fromhex(witness[4])), len(bytes.fromhex(pqc_address["pqc_pubkey"])))
        assert len(bytes.fromhex(witness[5])) > 0
        assert_equal(decoded["vout"][0]["scriptPubKey"]["address"], destination)

        self.log.info("Mine the spend and confirm it")
        self.generate(self.nodes[0], 1)
        tx = wallet.gettransaction(spend["txid"])
        assert_equal(tx["confirmations"], 1)
        assert self.nodes[0].gettxout(funding_txid, funding_vout) is None


if __name__ == '__main__':
    WalletPQCTest(__file__).main()
