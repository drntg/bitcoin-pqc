#!/usr/bin/env python3
# Copyright (c) 2026
# Distributed under the MIT software license.

import argparse
import csv
import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path


BENCH_NAME_TO_CASE = {
    "SegWitV0": "Bitcoin SegWit v0",
    "Taproot": "Bitcoin Taproot",
    "Dilithium2": "Dilithium2",
    "Falcon512": "Falcon-512",
    "MAYO1": "MAYO-1",
    "SPHINCS128f": "SPHINCS+-SHA2-128f-simple",
}

EXCLUDED_CASES = {"Dummy"}

BENCH_PREFIX_TO_METRIC = {
    "BTCKeyGen_": "keygen",
    "BTCSign_": "sign",
    "BTCVerify_": "verify",
    "BTCVerifyScript_": "verify_script",
    "PQCKeyGen_": "keygen",
    "PQCSign_": "sign",
    "PQCVerify_": "verify",
    "PQCVerifyScript_": "verify_script",
}

METRIC_PREFIXES = ("keygen", "sign", "verify", "verify_script")


def parse_bench_json(path):
    with open(path, encoding="utf-8") as fh:
        payload = json.load(fh)

    rows = {}
    for result in payload.get("results", []):
        name = result["name"].strip()
        for prefix, metric in BENCH_PREFIX_TO_METRIC.items():
            if not name.startswith(prefix):
                continue
            suffix = name[len(prefix):]
            case_name = BENCH_NAME_TO_CASE.get(suffix)
            if case_name is None:
                continue
            error_pct = float(result.get("medianAbsolutePercentError(elapsed)", 0.0)) * 100.0
            rows.setdefault(case_name, {})[metric] = {
                "median_s": float(result["median(elapsed)"]),
                "error_pct": error_pct,
                "min_epoch_iterations": int(result.get("minEpochIterations", 0)),
                "epochs": int(result.get("epochs", 0)),
                "total_time_s": float(result.get("totalTime", 0.0)),
                "unstable": int(error_pct >= 5.0),
            }
            break
    return rows


def filter_regtest_rows(regtest_rows):
    filtered = dict(regtest_rows)
    filtered["cases"] = [
        row for row in regtest_rows["cases"]
        if row.get("case_name") not in EXCLUDED_CASES
    ]
    return filtered


def filter_bench_rows(bench_rows):
    return {
        name: metrics for name, metrics in bench_rows.items()
        if name not in EXCLUDED_CASES
    }


def us(seconds):
    return seconds * 1_000_000.0


def git_commit():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def machine_info():
    return {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "processor": platform.processor() or "unknown",
    }


def load_metadata(path):
    if not path:
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def render_markdown_table(headers, rows, alignments):
    widths = [len(header) for header in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    def format_cell(cell, width, alignment):
        if alignment == "right":
            return cell.rjust(width)
        return cell.ljust(width)

    header_line = "| " + " | ".join(
        format_cell(header, widths[i], "left") for i, header in enumerate(headers)
    ) + " |"

    separator_cells = []
    for i, alignment in enumerate(alignments):
        if alignment == "right":
            separator_cells.append("-" * (widths[i] - 1) + ":")
        else:
            separator_cells.append(":" + "-" * (widths[i] - 1))
    separator_line = "| " + " | ".join(separator_cells) + " |"

    body_lines = []
    for row in rows:
        body_lines.append("| " + " | ".join(
            format_cell(cell, widths[i], alignments[i]) for i, cell in enumerate(row)
        ) + " |")

    return [header_line, separator_line, *body_lines]


def ratio_str(value, baseline):
    if baseline in (None, 0):
        return "n/a"
    return f"{value / baseline:.2f}x"


def percent_str(value, baseline):
    if baseline in (None, 0):
        return "n/a"
    return f"{(value / baseline) * 100.0:.1f}%"


def fill_block_or_fallback(case_row):
    fill = case_row.get("fill_block")
    if fill:
        return fill
    batch = case_row["batch_block"]
    return {
        "target_weight_delta": 0,
        "spend_count": batch.get("spend_count", batch.get("batch_size", 0)),
        "block_weight": batch["block_weight"],
        "block_weight_delta_vs_empty": batch["block_weight_delta_vs_empty"],
        "wallet_flow_wall_ms_avg": batch.get("wallet_flow_wall_ms_avg", batch.get("broadcast_wall_ms_avg", 0.0)),
        "mine_block_wall_ms": batch["mine_block_wall_ms"],
        "target_achieved_pct": 0.0,
        "max_estimated_spends_per_4mw_block": batch["max_estimated_spends_per_4mw_block"],
    }


def build_case_rows(bench_rows, regtest_rows):
    cases = [row for row in regtest_rows["cases"] if row.get("supported")]
    segwitv0 = next((row for row in cases if row["case_name"] == "Bitcoin SegWit v0"), None)
    taproot = next((row for row in cases if row["case_name"] == "Bitcoin Taproot"), None)
    segwitv0_bench = bench_rows.get("Bitcoin SegWit v0", {})
    taproot_bench = bench_rows.get("Bitcoin Taproot", {})
    segwitv0_single = segwitv0["single_spend"] if segwitv0 else None
    taproot_single = taproot["single_spend"] if taproot else None
    segwitv0_fill = fill_block_or_fallback(segwitv0) if segwitv0 else None
    taproot_fill = fill_block_or_fallback(taproot) if taproot else None

    rows = []
    for case in cases:
        name = case["case_name"]
        bench = bench_rows.get(name, {})
        single = case["single_spend"]
        batch = case["batch_block"]
        fill = fill_block_or_fallback(case)
        wallet_flow_ms = single.get("wallet_flow_wall_ms", single.get("spend_wall_ms", single.get("spend_rpc_wall_ms", 0.0)))
        row = {
            "case_id": case["case_id"],
            "case_name": name,
            "case_type": case.get("case_type", "baseline"),
            "pqc_scheme_id": case.get("pqc_scheme_id"),
            "pqc_scheme_name": case.get("pqc_scheme_name"),
            "pubkey_bytes": single["pubkey_bytes"],
            "signature_bytes": single["signature_bytes"],
            "witness_bytes": single["witness_bytes"],
            "tx_bytes": single["tx_bytes"],
            "tx_weight": single["tx_weight"],
            "tx_vsize": single["tx_vsize"],
            "construct_sign_wall_ms": single.get("construct_sign_wall_ms", wallet_flow_ms),
            "broadcast_wall_ms": single.get("broadcast_wall_ms", 0.0),
            "wallet_flow_wall_ms": wallet_flow_ms,
            "sample_block_batch_size": batch.get("spend_count", batch.get("batch_size", 0)),
            "sample_block_weight": batch["block_weight"],
            "sample_block_weight_delta_vs_empty": batch["block_weight_delta_vs_empty"],
            "sample_block_wallet_flow_wall_ms_avg": batch.get("wallet_flow_wall_ms_avg", batch.get("broadcast_wall_ms_avg", 0.0)),
            "sample_block_mine_block_wall_ms": batch["mine_block_wall_ms"],
            "fill_block_target_weight_delta": fill.get("target_weight_delta", 0),
            "fill_block_spend_count": fill.get("spend_count", 0),
            "fill_block_weight": fill.get("block_weight", 0),
            "fill_block_weight_delta_vs_empty": fill.get("block_weight_delta_vs_empty", 0),
            "fill_block_wallet_flow_wall_ms_avg": fill.get("wallet_flow_wall_ms_avg", 0.0),
            "fill_block_mine_block_wall_ms": fill.get("mine_block_wall_ms", 0.0),
            "fill_block_target_achieved_pct": fill.get("target_achieved_pct", 0.0),
            "max_estimated_spends_per_4mw_block": batch["max_estimated_spends_per_4mw_block"],
        }
        for metric in METRIC_PREFIXES:
            metric_values = bench.get(metric, {})
            row[f"{metric}_median_us"] = us(metric_values.get("median_s", 0.0))
            row[f"{metric}_error_pct"] = metric_values.get("error_pct", 0.0)
            row[f"{metric}_min_epoch_iterations"] = metric_values.get("min_epoch_iterations", 0)
            row[f"{metric}_unstable"] = metric_values.get("unstable", 0)

        verify_script_us = row["verify_script_median_us"]
        segwitv0_verify_script_us = us(segwitv0_bench.get("verify_script", {}).get("median_s", 0.0))
        taproot_verify_script_us = us(taproot_bench.get("verify_script", {}).get("median_s", 0.0))
        row["verify_script_vs_segwitv0"] = (
            verify_script_us / segwitv0_verify_script_us if segwitv0_verify_script_us else None
        )
        row["weight_delta_vs_segwitv0"] = row["tx_weight"] - segwitv0_single["tx_weight"] if segwitv0_single else None
        row["weight_vs_segwitv0"] = row["tx_weight"] / segwitv0_single["tx_weight"] if segwitv0_single else None
        row["capacity_vs_segwitv0_pct"] = (
            (row["max_estimated_spends_per_4mw_block"] / segwitv0_fill["max_estimated_spends_per_4mw_block"]) * 100.0
            if segwitv0_fill else None
        )
        row["fill_target_vs_segwitv0_pct"] = (
            (row["fill_block_weight_delta_vs_empty"] / segwitv0_fill["block_weight_delta_vs_empty"]) * 100.0
            if segwitv0_fill and segwitv0_fill["block_weight_delta_vs_empty"] else None
        )
        row["verify_script_vs_taproot"] = (
            verify_script_us / taproot_verify_script_us if taproot_verify_script_us else None
        )
        row["weight_delta_vs_taproot"] = row["tx_weight"] - taproot_single["tx_weight"] if taproot_single else None
        row["weight_vs_taproot"] = row["tx_weight"] / taproot_single["tx_weight"] if taproot_single else None
        row["capacity_vs_taproot_pct"] = (
            (row["max_estimated_spends_per_4mw_block"] / taproot_fill["max_estimated_spends_per_4mw_block"]) * 100.0
            if taproot_fill else None
        )
        row["fill_target_vs_taproot_pct"] = (
            (row["fill_block_weight_delta_vs_empty"] / taproot_fill["block_weight_delta_vs_empty"]) * 100.0
            if taproot_fill and taproot_fill["block_weight_delta_vs_empty"] else None
        )
        rows.append(row)
    return rows


def render_markdown(rows, environment, unsupported, metadata, output_md):
    segwit = next((row for row in rows if row["case_name"] == "Bitcoin SegWit v0"), None)
    taproot = next((row for row in rows if row["case_name"] == "Bitcoin Taproot"), None)
    git_meta = metadata.get("git", {})
    platform_meta = metadata.get("platform", {})
    cpu_meta = metadata.get("cpu", {})
    build_meta = metadata.get("build", {})
    run_meta = metadata.get("run", {})
    aggregation_meta = metadata.get("aggregation", {})

    lines = []
    lines.append("# PQC Benchmark Report")
    lines.append("")
    lines.append(f"- generated_utc: {datetime.now(timezone.utc).isoformat()}")
    lines.append(f"- git_commit: `{git_meta.get('commit', git_commit())}`")
    lines.append(f"- git_branch: `{git_meta.get('branch', 'unknown')}`")
    mi = machine_info()
    lines.append(f"- platform: `{platform_meta.get('platform', mi['platform'])}`")
    lines.append(f"- architecture: `{cpu_meta.get('architecture', platform_meta.get('machine', 'unknown'))}`")
    lines.append(f"- cpu_model: `{cpu_meta.get('cpu_model', platform_meta.get('processor', mi['processor']))}`")
    lines.append(f"- logical_cpus: `{cpu_meta.get('logical_cpus', 'unknown')}`")
    lines.append(f"- python: `{platform_meta.get('python', mi['python'])}`")
    lines.append(f"- repeats: `{run_meta.get('repeats', 1)}`")
    lines.append(f"- aggregation: `{aggregation_meta.get('center', 'single-run')}`")
    lines.append(f"- build_dir: `{build_meta.get('build_dir', 'unknown')}`")
    lines.append(f"- build_type: `{build_meta.get('cmake_cache', {}).get('CMAKE_BUILD_TYPE', 'unknown')}`")
    lines.append(f"- compiler: `{build_meta.get('compiler', {}).get('version', 'unknown')}`")
    lines.append(f"- liboqs_enabled: `{build_meta.get('liboqs', {}).get('enabled', False)}`")
    lines.append(f"- liboqs_library: `{build_meta.get('liboqs', {}).get('library', 'unknown')}`")
    lines.append(f"- configure_args: `-DBUILD_BENCH={build_meta.get('configure_args', {}).get('BUILD_BENCH', 'unknown')} -DBUILD_GUI={build_meta.get('configure_args', {}).get('BUILD_GUI', 'unknown')} -DENABLE_IPC={build_meta.get('configure_args', {}).get('ENABLE_IPC', 'unknown')}`")
    lines.append(f"- sample_batch_size: `{environment['batch_size']}`")
    lines.append(f"- measured_fill_target_weight_delta: `{environment.get('block_fill_target_weight_delta', 0)}`")
    lines.append(f"- empty_block_weight: `{environment['empty_block_weight']}`")
    lines.append(f"- empty_block_wall_ms: `{environment['empty_block_wall_ms']:.3f}`")
    lines.append("")
    lines.append("## Metric Semantics")
    lines.append("")
    lines.append("- `VerifyScript us`: pure script/interpreter validation for one input, sourced from `bench_bitcoin` `bench.json` median timings.")
    lines.append("- `err %`: nanobench median absolute percent error. Values at or above `5%` are flagged as unstable warnings.")
    lines.append("- `Construct+Sign ms`: wallet-side construction and signing/finalization wall clock.")
    lines.append("- `Broadcast ms`: mempool submission wall clock only.")
    lines.append("- `Wallet Flow ms`: `Construct+Sign ms + Broadcast ms` for one spend.")
    lines.append("- `Estimated Max / 4MW Block`: analytical estimate from sampled spend weight, not a measured full 4 MWU block.")
    lines.append("- `Filled Delta`: measured block delta over an empty mined block for the configured partial fill target.")
    lines.append("")

    lines.append("## Crypto And Validation")
    lines.append("")
    crypto_rows = []
    for row in rows:
        crypto_rows.append([
            row["case_name"],
            f"{row['keygen_median_us']:.3f}",
            f"{row['sign_median_us']:.3f}",
            f"{row['verify_median_us']:.3f}",
            f"{row['verify_script_median_us']:.3f}",
            f"{row['verify_script_error_pct']:.2f}",
            str(row["verify_script_min_epoch_iterations"]),
            "yes" if row["verify_script_unstable"] else "no",
            ratio_str(row["verify_script_median_us"], segwit["verify_script_median_us"] if segwit else None),
            ratio_str(row["verify_script_median_us"], taproot["verify_script_median_us"] if taproot else None),
        ])
    lines.extend(render_markdown_table(
        ["Case", "Keygen us", "Sign us", "Verify us", "VerifyScript us", "VerifyScript err %", "VerifyScript min iters", "VerifyScript unstable", "VerifyScript vs SegWit v0", "VerifyScript vs Taproot"],
        crypto_rows,
        ["left", "right", "right", "right", "right", "right", "right", "right", "right", "right"],
    ))
    lines.append("")

    lines.append("## Transaction Size And Wallet Flow")
    lines.append("")
    size_rows = []
    for row in rows:
        size_rows.append([
            row["case_name"],
            str(row["pubkey_bytes"]),
            str(row["signature_bytes"]),
            str(row["witness_bytes"]),
            str(row["tx_weight"]),
            str(row["tx_vsize"]),
            f"{row['construct_sign_wall_ms']:.3f}",
            f"{row['broadcast_wall_ms']:.3f}",
            f"{row['wallet_flow_wall_ms']:.3f}",
            f"{row['weight_delta_vs_segwitv0']:+d}" if row["weight_delta_vs_segwitv0"] is not None else "n/a",
            ratio_str(row["tx_weight"], segwit["tx_weight"] if segwit else None),
            f"{row['weight_delta_vs_taproot']:+d}" if row["weight_delta_vs_taproot"] is not None else "n/a",
            ratio_str(row["tx_weight"], taproot["tx_weight"] if taproot else None),
        ])
    lines.extend(render_markdown_table(
        ["Case", "Pubkey B", "Signature B", "Witness B", "Weight", "VSize", "Construct+Sign ms", "Broadcast ms", "Wallet Flow ms", "Delta Weight vs SegWit v0", "Weight vs SegWit v0", "Delta Weight vs Taproot", "Weight vs Taproot"],
        size_rows,
        ["left", "right", "right", "right", "right", "right", "right", "right", "right", "right", "right", "right", "right"],
    ))
    lines.append("")

    lines.append("## Block Impact")
    lines.append("")
    block_rows = []
    for row in rows:
        block_rows.append([
            row["case_name"],
            str(row["sample_block_batch_size"]),
            str(row["fill_block_target_weight_delta"]),
            str(row["fill_block_spend_count"]),
            str(row["fill_block_weight_delta_vs_empty"]),
            f"{row['fill_block_target_achieved_pct']:.1f}%",
            f"{row['fill_block_wallet_flow_wall_ms_avg']:.3f}",
            f"{row['fill_block_mine_block_wall_ms']:.3f}",
            str(row["max_estimated_spends_per_4mw_block"]),
            percent_str(row["capacity_vs_segwitv0_pct"], 100.0),
            percent_str(row["capacity_vs_taproot_pct"], 100.0),
        ])
    lines.extend(render_markdown_table(
        ["Case", "Sample Batch", "Fill Target Delta", "Fill Spend Count", "Filled Delta", "Target Achieved", "Fill Wallet Flow Avg ms", "Fill Mine ms", "Estimated Max / 4MW Block", "Capacity vs SegWit v0", "Capacity vs Taproot"],
        block_rows,
        ["left", "right", "right", "right", "right", "right", "right", "right", "right", "right", "right"],
    ))
    lines.append("")

    if unsupported:
        lines.append("## Unsupported Cases In This Build")
        lines.append("")
        for case in unsupported:
            lines.append(f"- `{case['case_name']}`: {case.get('error', 'unsupported')}")
        lines.append("")

    output_md.write_text("\n".join(lines), encoding="utf-8")


def write_summary_csv(rows, output_csv):
    fieldnames = [
        "case_id",
        "case_name",
        "case_type",
        "pqc_scheme_id",
        "pqc_scheme_name",
        "keygen_median_us",
        "keygen_error_pct",
        "keygen_min_epoch_iterations",
        "keygen_unstable",
        "sign_median_us",
        "sign_error_pct",
        "sign_min_epoch_iterations",
        "sign_unstable",
        "verify_median_us",
        "verify_error_pct",
        "verify_min_epoch_iterations",
        "verify_unstable",
        "verify_script_median_us",
        "verify_script_error_pct",
        "verify_script_min_epoch_iterations",
        "verify_script_unstable",
        "pubkey_bytes",
        "signature_bytes",
        "witness_bytes",
        "tx_bytes",
        "tx_weight",
        "tx_vsize",
        "construct_sign_wall_ms",
        "broadcast_wall_ms",
        "wallet_flow_wall_ms",
        "sample_block_batch_size",
        "sample_block_weight",
        "sample_block_weight_delta_vs_empty",
        "sample_block_wallet_flow_wall_ms_avg",
        "sample_block_mine_block_wall_ms",
        "fill_block_target_weight_delta",
        "fill_block_spend_count",
        "fill_block_weight",
        "fill_block_weight_delta_vs_empty",
        "fill_block_wallet_flow_wall_ms_avg",
        "fill_block_mine_block_wall_ms",
        "fill_block_target_achieved_pct",
        "max_estimated_spends_per_4mw_block",
        "verify_script_vs_segwitv0",
        "weight_delta_vs_segwitv0",
        "weight_vs_segwitv0",
        "capacity_vs_segwitv0_pct",
        "fill_target_vs_segwitv0_pct",
        "verify_script_vs_taproot",
        "weight_delta_vs_taproot",
        "weight_vs_taproot",
        "capacity_vs_taproot_pct",
        "fill_target_vs_taproot_pct",
    ]
    with open(output_csv, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            out = dict(row)
            for key, value in list(out.items()):
                if isinstance(value, float):
                    out[key] = f"{value:.6f}"
                elif value is None:
                    out[key] = ""
            writer.writerow(out)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bench-json", required=True)
    parser.add_argument("--regtest-json", required=True)
    parser.add_argument("--metadata-json")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    bench_rows = filter_bench_rows(parse_bench_json(args.bench_json))
    with open(args.regtest_json, encoding="utf-8") as fh:
        regtest_rows = filter_regtest_rows(json.load(fh))
    metadata = load_metadata(args.metadata_json) if args.metadata_json else {}

    rows = build_case_rows(bench_rows, regtest_rows)
    unsupported = [row for row in regtest_rows["cases"] if not row.get("supported")]

    report_md = output_dir / "summary.md"
    report_csv = output_dir / "summary.csv"
    report_json = output_dir / "summary.json"

    render_markdown(rows, regtest_rows["environment"], unsupported, metadata, report_md)
    write_summary_csv(rows, report_csv)
    report_json.write_text(json.dumps({
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": metadata.get("git", {}).get("commit", git_commit()),
        "machine": metadata.get("platform", machine_info()),
        "metadata": metadata,
        "environment": regtest_rows["environment"],
        "cases": rows,
        "unsupported_cases": unsupported,
        "bench": bench_rows,
        "regtest": regtest_rows,
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
