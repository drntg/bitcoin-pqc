#!/usr/bin/env python3
# Copyright (c) 2026
# Distributed under the MIT software license.

import argparse
import json
import math
import shutil
import subprocess
import tempfile
import time
from pathlib import Path


PQC_SCHEMES = [
    {"scheme_id": 0x10, "scheme_name": "Dilithium2"},
    {"scheme_id": 0x11, "scheme_name": "Falcon-512"},
    {"scheme_id": 0x12, "scheme_name": "MAYO-1"},
    {"scheme_id": 0x13, "scheme_name": "SPHINCS+-SHA2-128f-simple"},
]

BITCOIN_SEGWITV0 = {"case_id": 0x00, "case_name": "Bitcoin SegWit v0", "address_type": "bech32"}
BITCOIN_TAPROOT = {"case_id": 0x01, "case_name": "Bitcoin Taproot", "address_type": "bech32m"}
SPEND_AMOUNT_BTC = "0.99999000"
MAX_FUNDING_TXS_PER_BLOCK = 20


def run_cmd(args, capture_json=False):
    try:
        result = subprocess.run(args, check=True, text=True, capture_output=True)
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr.strip() if exc.stderr else ""
        stdout = exc.stdout.strip() if exc.stdout else ""
        detail = stderr or stdout or "no command output"
        raise RuntimeError(f"command failed: {' '.join(args)}\n{detail}") from exc
    stdout = result.stdout.strip()
    if capture_json:
        return json.loads(stdout) if stdout else None
    return stdout


def cli(bitcoin_cli, datadir, *args, wallet=None, capture_json=True):
    cmd = [bitcoin_cli, "-regtest", f"-datadir={datadir}"]
    if wallet is not None:
        cmd.append(f"-rpcwallet={wallet}")
    cmd.extend(args)
    return run_cmd(cmd, capture_json=capture_json)


def varint_size(value):
    if value < 0xFD:
        return 1
    if value <= 0xFFFF:
        return 3
    if value <= 0xFFFFFFFF:
        return 5
    return 9


def witness_size(decoded_tx):
    witness = decoded_tx["vin"][0]["txinwitness"]
    total = varint_size(len(witness))
    for item in witness:
        raw = bytes.fromhex(item)
        total += varint_size(len(raw)) + len(raw)
    return total


def find_vout_for_address(decoded_tx, address):
    for vout in decoded_tx["vout"]:
        if vout["scriptPubKey"].get("address") == address:
            return int(vout["n"])
    raise RuntimeError(f"address {address} not found in tx {decoded_tx['txid']}")


def get_wallet_decoded_tx(bitcoin_cli, datadir, wallet, txid):
    tx = cli(bitcoin_cli, datadir, "gettransaction", txid, wallet=wallet)
    return cli(bitcoin_cli, datadir, "decoderawtransaction", tx["hex"], wallet=wallet)


def lock_wallet_outpoints(bitcoin_cli, datadir, wallet, outpoints):
    if not outpoints:
        return
    cli(
        bitcoin_cli,
        datadir,
        "lockunspent",
        "false",
        json.dumps([{"txid": txid, "vout": vout} for txid, vout in outpoints]),
        wallet=wallet,
    )


def time_call(fn):
    start = time.perf_counter()
    result = fn()
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    return result, elapsed_ms


def mine_block(cli_path, datadir, wallet, miner_address):
    block_hashes, elapsed_ms = time_call(lambda: cli(cli_path, datadir, "generatetoaddress", "1", miner_address, wallet=wallet))
    block = cli(cli_path, datadir, "getblock", block_hashes[0], "2", wallet=wallet)
    return block, elapsed_ms


def ensure_wallet(bitcoin_cli, datadir, name):
    try:
        cli(bitcoin_cli, datadir, "createwallet", name)
    except RuntimeError:
        try:
            cli(bitcoin_cli, datadir, "loadwallet", name)
        except RuntimeError:
            pass


def fund_outputs(bitcoin_cli, datadir, wallet, miner_address, source_address, count):
    outpoints = []
    funding_txids = []
    for i in range(count):
        funding_txids.append(cli(bitcoin_cli, datadir, "sendtoaddress", source_address, "1.0", wallet=wallet, capture_json=False))

        # Avoid long chains of unconfirmed change-spends when funding large batches.
        if (i + 1) % MAX_FUNDING_TXS_PER_BLOCK == 0:
            cli(bitcoin_cli, datadir, "generatetoaddress", "1", miner_address, wallet=wallet)
            chunk_outpoints = []
            for funding_txid in funding_txids:
                funding_decoded = get_wallet_decoded_tx(bitcoin_cli, datadir, wallet, funding_txid)
                funding_vout = find_vout_for_address(funding_decoded, source_address)
                chunk_outpoints.append((funding_txid, funding_vout))
            lock_wallet_outpoints(bitcoin_cli, datadir, wallet, chunk_outpoints)
            outpoints.extend(chunk_outpoints)
            funding_txids = []

    if funding_txids:
        cli(bitcoin_cli, datadir, "generatetoaddress", "1", miner_address, wallet=wallet)
        chunk_outpoints = []
        for funding_txid in funding_txids:
            funding_decoded = get_wallet_decoded_tx(bitcoin_cli, datadir, wallet, funding_txid)
            funding_vout = find_vout_for_address(funding_decoded, source_address)
            chunk_outpoints.append((funding_txid, funding_vout))
        lock_wallet_outpoints(bitcoin_cli, datadir, wallet, chunk_outpoints)
        outpoints.extend(chunk_outpoints)
    return outpoints


def create_baseline_signed_tx(bitcoin_cli, datadir, wallet, txid, vout, destination, amount_btc):
    inputs = json.dumps([{"txid": txid, "vout": vout}])
    outputs = json.dumps([{destination: float(amount_btc)}])
    raw = cli(bitcoin_cli, datadir, "createrawtransaction", inputs, outputs, wallet=wallet, capture_json=False)
    signed = cli(bitcoin_cli, datadir, "signrawtransactionwithwallet", raw, wallet=wallet)
    return {"hex": signed["hex"]}


def create_pqc_signed_tx(bitcoin_cli, datadir, wallet, txid, vout, destination):
    psbt = cli(bitcoin_cli, datadir, "createpqcpsbt", txid, str(vout), destination, wallet=wallet)
    processed = cli(bitcoin_cli, datadir, "walletprocesspsbt", psbt["psbt"], wallet=wallet)
    if "hex" in processed:
        return {"hex": processed["hex"], "psbt": processed["psbt"]}

    finalized = cli(bitcoin_cli, datadir, "finalizepsbt", processed["psbt"])
    if "hex" not in finalized:
        raise RuntimeError("finalizepsbt did not produce a complete transaction")
    return {"hex": finalized["hex"], "psbt": processed["psbt"]}


def broadcast_signed_tx(bitcoin_cli, datadir, wallet, signed_tx):
    return cli(bitcoin_cli, datadir, "sendrawtransaction", signed_tx["hex"], wallet=wallet, capture_json=False)


def spend_metadata(decoded_spend, signed_tx, pubkey_index, sig_index):
    witness = decoded_spend["vin"][0]["txinwitness"]
    return {
        "tx_hex": signed_tx["hex"],
        "pubkey_bytes": len(bytes.fromhex(witness[pubkey_index])),
        "signature_bytes": len(bytes.fromhex(witness[sig_index])),
        "witness_bytes": witness_size(decoded_spend),
        "tx_bytes": len(bytes.fromhex(signed_tx["hex"])),
        "tx_weight": decoded_spend["weight"],
        "tx_vsize": decoded_spend["vsize"],
    }


def collect_single_spend(bitcoin_cli, datadir, wallet, miner_address, source_address, destination_address_type, create_signed_tx_fn, metadata_fn):
    funding_txid, funding_vout = fund_outputs(bitcoin_cli, datadir, wallet, miner_address, source_address, 1)[0]
    destination = cli(bitcoin_cli, datadir, "getnewaddress", "", destination_address_type, wallet=wallet, capture_json=False)

    signed_tx, construct_sign_wall_ms = time_call(
        lambda: create_signed_tx_fn(funding_txid, funding_vout, destination)
    )
    txid, broadcast_wall_ms = time_call(
        lambda: broadcast_signed_tx(bitcoin_cli, datadir, wallet, signed_tx)
    )
    decoded_spend = cli(bitcoin_cli, datadir, "decoderawtransaction", signed_tx["hex"], wallet=wallet)
    mined_block, mine_wall_ms = mine_block(bitcoin_cli, datadir, wallet, miner_address)

    metadata = metadata_fn(decoded_spend, signed_tx)
    return {
        "txid": txid,
        "construct_sign_wall_ms": construct_sign_wall_ms,
        "broadcast_wall_ms": broadcast_wall_ms,
        "wallet_flow_wall_ms": construct_sign_wall_ms + broadcast_wall_ms,
        "mine_block_wall_ms": mine_wall_ms,
        **metadata,
        "block_hash": mined_block["hash"],
        "block_weight": mined_block["weight"],
        "block_size": mined_block["size"],
        "block_tx_count": len(mined_block["tx"]),
    }


def collect_multi_spend_block(bitcoin_cli, datadir, wallet, miner_address, source_address, destination_address_type, spend_count, create_signed_tx_fn, empty_block_weight):
    outpoints = fund_outputs(bitcoin_cli, datadir, wallet, miner_address, source_address, spend_count)

    spend_weights = []
    total_construct_sign_ms = 0.0
    total_broadcast_ms = 0.0
    for funding_txid, funding_vout in outpoints:
        destination = cli(bitcoin_cli, datadir, "getnewaddress", "", destination_address_type, wallet=wallet, capture_json=False)
        signed_tx, construct_sign_wall_ms = time_call(
            lambda txid=funding_txid, vout=funding_vout, dest=destination: create_signed_tx_fn(txid, vout, dest)
        )
        total_construct_sign_ms += construct_sign_wall_ms
        _, broadcast_wall_ms = time_call(
            lambda signed=signed_tx: broadcast_signed_tx(bitcoin_cli, datadir, wallet, signed)
        )
        total_broadcast_ms += broadcast_wall_ms
        decoded_spend = cli(bitcoin_cli, datadir, "decoderawtransaction", signed_tx["hex"], wallet=wallet)
        spend_weights.append(decoded_spend["weight"])

    mined_block, mine_wall_ms = mine_block(bitcoin_cli, datadir, wallet, miner_address)
    avg_spend_weight = sum(spend_weights) / len(spend_weights)
    usable_block_weight = max(1, 4_000_000 - empty_block_weight)
    wallet_flow_wall_ms_total = total_construct_sign_ms + total_broadcast_ms

    return {
        "spend_count": spend_count,
        "construct_sign_wall_ms_total": total_construct_sign_ms,
        "construct_sign_wall_ms_avg": total_construct_sign_ms / spend_count,
        "broadcast_wall_ms_total": total_broadcast_ms,
        "broadcast_wall_ms_avg": total_broadcast_ms / spend_count,
        "wallet_flow_wall_ms_total": wallet_flow_wall_ms_total,
        "wallet_flow_wall_ms_avg": wallet_flow_wall_ms_total / spend_count,
        "mine_block_wall_ms": mine_wall_ms,
        "block_hash": mined_block["hash"],
        "block_weight": mined_block["weight"],
        "block_size": mined_block["size"],
        "block_tx_count": len(mined_block["tx"]),
        "block_weight_delta_vs_empty": mined_block["weight"] - empty_block_weight,
        "avg_spend_weight": avg_spend_weight,
        "max_estimated_spends_per_4mw_block": int(usable_block_weight // avg_spend_weight),
    }


def collect_fill_block(bitcoin_cli, datadir, wallet, miner_address, source_address, destination_address_type, target_weight_delta, reference_spend_weight, create_signed_tx_fn, empty_block_weight):
    spend_count = max(1, math.ceil(target_weight_delta / max(1, reference_spend_weight)))
    measured = collect_multi_spend_block(
        bitcoin_cli,
        datadir,
        wallet,
        miner_address,
        source_address,
        destination_address_type,
        spend_count,
        create_signed_tx_fn,
        empty_block_weight,
    )
    achieved_pct = (measured["block_weight_delta_vs_empty"] / target_weight_delta) * 100.0 if target_weight_delta > 0 else 0.0
    measured["target_weight_delta"] = target_weight_delta
    measured["target_achieved_pct"] = achieved_pct
    measured["target_met"] = measured["block_weight_delta_vs_empty"] >= target_weight_delta
    return measured


def pqc_metadata(scheme_id, decoded_spend, signed_tx):
    metadata = spend_metadata(decoded_spend, signed_tx, pubkey_index=4, sig_index=5)
    metadata["pqc_scheme_id"] = scheme_id
    return metadata


def baseline_metadata(case_id, decoded_spend, signed_tx):
    witness = decoded_spend["vin"][0]["txinwitness"]
    pubkey_index = 1 if len(witness) > 1 else 0
    metadata = spend_metadata(decoded_spend, signed_tx, pubkey_index=pubkey_index, sig_index=0)
    metadata["case_id"] = case_id
    return metadata


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bitcoind", required=True)
    parser.add_argument("--bitcoin-cli", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--batch-size", type=int, default=10)
    parser.add_argument("--block-fill-target-weight-delta", type=int, default=250_000)
    parser.add_argument("--datadir")
    parser.add_argument("--keep-datadir", action="store_true")
    args = parser.parse_args()

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    datadir_tmp = None
    if args.datadir:
        datadir = Path(args.datadir)
        datadir.mkdir(parents=True, exist_ok=True)
    else:
        datadir_tmp = tempfile.TemporaryDirectory(prefix="pqc-bench-regtest-")
        datadir = Path(datadir_tmp.name)

    bitcoind = args.bitcoind
    bitcoin_cli = args.bitcoin_cli

    try:
        run_cmd([
            bitcoind,
            "-regtest",
            "-daemonwait",
            f"-datadir={datadir}",
            "-fallbackfee=0.0001",
            "-testactivationheight=pqc@1",
        ])

        wallet = "bench"
        ensure_wallet(bitcoin_cli, datadir, wallet)
        miner_address = cli(bitcoin_cli, datadir, "getnewaddress", "", "bech32", wallet=wallet, capture_json=False)
        cli(bitcoin_cli, datadir, "generatetoaddress", "110", miner_address, wallet=wallet)
        empty_block, empty_block_ms = mine_block(bitcoin_cli, datadir, wallet, miner_address)

        results = {
            "environment": {
                "bitcoind": bitcoind,
                "bitcoin_cli": bitcoin_cli,
                "datadir": str(datadir),
                "batch_size": args.batch_size,
                "block_fill_target_weight_delta": args.block_fill_target_weight_delta,
                "empty_block_weight": empty_block["weight"],
                "empty_block_size": empty_block["size"],
                "empty_block_wall_ms": empty_block_ms,
            },
            "cases": [],
        }

        segwitv0_address = cli(bitcoin_cli, datadir, "getnewaddress", "", BITCOIN_SEGWITV0["address_type"], wallet=wallet, capture_json=False)
        segwitv0_create = lambda txid, vout, destination: create_baseline_signed_tx(bitcoin_cli, datadir, wallet, txid, vout, destination, SPEND_AMOUNT_BTC)
        segwitv0_single = collect_single_spend(
            bitcoin_cli,
            datadir,
            wallet,
            miner_address,
            segwitv0_address,
            BITCOIN_SEGWITV0["address_type"],
            segwitv0_create,
            lambda decoded_spend, signed_tx: baseline_metadata(BITCOIN_SEGWITV0["case_id"], decoded_spend, signed_tx),
        )
        segwitv0_batch = collect_multi_spend_block(
            bitcoin_cli,
            datadir,
            wallet,
            miner_address,
            segwitv0_address,
            BITCOIN_SEGWITV0["address_type"],
            args.batch_size,
            segwitv0_create,
            empty_block["weight"],
        )
        segwitv0_fill = collect_fill_block(
            bitcoin_cli,
            datadir,
            wallet,
            miner_address,
            segwitv0_address,
            BITCOIN_SEGWITV0["address_type"],
            args.block_fill_target_weight_delta,
            segwitv0_single["tx_weight"],
            segwitv0_create,
            empty_block["weight"],
        )
        results["cases"].append({
            "case_id": BITCOIN_SEGWITV0["case_id"],
            "case_name": BITCOIN_SEGWITV0["case_name"],
            "case_type": "baseline",
            "supported": True,
            "single_spend": segwitv0_single,
            "batch_block": segwitv0_batch,
            "fill_block": segwitv0_fill,
        })

        taproot_address = cli(bitcoin_cli, datadir, "getnewaddress", "", BITCOIN_TAPROOT["address_type"], wallet=wallet, capture_json=False)
        taproot_create = lambda txid, vout, destination: create_baseline_signed_tx(bitcoin_cli, datadir, wallet, txid, vout, destination, SPEND_AMOUNT_BTC)
        taproot_single = collect_single_spend(
            bitcoin_cli,
            datadir,
            wallet,
            miner_address,
            taproot_address,
            BITCOIN_TAPROOT["address_type"],
            taproot_create,
            lambda decoded_spend, signed_tx: baseline_metadata(BITCOIN_TAPROOT["case_id"], decoded_spend, signed_tx),
        )
        taproot_batch = collect_multi_spend_block(
            bitcoin_cli,
            datadir,
            wallet,
            miner_address,
            taproot_address,
            BITCOIN_TAPROOT["address_type"],
            args.batch_size,
            taproot_create,
            empty_block["weight"],
        )
        taproot_fill = collect_fill_block(
            bitcoin_cli,
            datadir,
            wallet,
            miner_address,
            taproot_address,
            BITCOIN_TAPROOT["address_type"],
            args.block_fill_target_weight_delta,
            taproot_single["tx_weight"],
            taproot_create,
            empty_block["weight"],
        )
        results["cases"].append({
            "case_id": BITCOIN_TAPROOT["case_id"],
            "case_name": BITCOIN_TAPROOT["case_name"],
            "case_type": "baseline",
            "supported": True,
            "single_spend": taproot_single,
            "batch_block": taproot_batch,
            "fill_block": taproot_fill,
        })

        for suite in PQC_SCHEMES:
            try:
                pqc_address = cli(bitcoin_cli, datadir, "getnewpqcaddress", str(suite["scheme_id"]), wallet=wallet)
                pqc_create = lambda txid, vout, destination: create_pqc_signed_tx(bitcoin_cli, datadir, wallet, txid, vout, destination)
                single = collect_single_spend(
                    bitcoin_cli,
                    datadir,
                    wallet,
                    miner_address,
                    pqc_address["address"],
                    "bech32",
                    pqc_create,
                    lambda decoded_spend, signed_tx, scheme_id=suite["scheme_id"]: pqc_metadata(scheme_id, decoded_spend, signed_tx),
                )
                batch = collect_multi_spend_block(
                    bitcoin_cli,
                    datadir,
                    wallet,
                    miner_address,
                    pqc_address["address"],
                    "bech32",
                    args.batch_size,
                    pqc_create,
                    empty_block["weight"],
                )
                fill = collect_fill_block(
                    bitcoin_cli,
                    datadir,
                    wallet,
                    miner_address,
                    pqc_address["address"],
                    "bech32",
                    args.block_fill_target_weight_delta,
                    single["tx_weight"],
                    pqc_create,
                    empty_block["weight"],
                )
            except RuntimeError as e:
                results["cases"].append({
                    "case_id": suite["scheme_id"],
                    "case_name": suite["scheme_name"],
                    "case_type": "pqc_scheme",
                    "pqc_scheme_id": suite["scheme_id"],
                    "pqc_scheme_name": suite["scheme_name"],
                    "supported": False,
                    "error": str(e).strip() or "unsupported",
                })
                continue

            results["cases"].append({
                "case_id": suite["scheme_id"],
                "case_name": suite["scheme_name"],
                "case_type": "pqc_scheme",
                "pqc_scheme_id": suite["scheme_id"],
                "pqc_scheme_name": suite["scheme_name"],
                "supported": True,
                "single_spend": single,
                "batch_block": batch,
                "fill_block": fill,
            })

        output_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    finally:
        try:
            cli(bitcoin_cli, datadir, "stop", capture_json=False)
        except Exception:
            pass
        if datadir_tmp is None and not args.keep_datadir:
            shutil.rmtree(datadir, ignore_errors=True)
        if datadir_tmp is not None and not args.keep_datadir:
            datadir_tmp.cleanup()


if __name__ == "__main__":
    main()
