#!/usr/bin/env python3
# Copyright (c) 2026
# Distributed under the MIT software license.

import argparse
import csv
import json
import math
import platform
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path


BASE_FIELDS = [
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

TIME_FIELDS = {
    "keygen_median_us",
    "sign_median_us",
    "verify_median_us",
    "verify_script_median_us",
    "construct_sign_wall_ms",
    "broadcast_wall_ms",
    "wallet_flow_wall_ms",
    "sample_block_wallet_flow_wall_ms_avg",
    "sample_block_mine_block_wall_ms",
    "fill_block_wallet_flow_wall_ms_avg",
    "fill_block_mine_block_wall_ms",
}

PERCENT_FIELDS = {
    "keygen_error_pct",
    "sign_error_pct",
    "verify_error_pct",
    "verify_script_error_pct",
    "fill_block_target_achieved_pct",
    "capacity_vs_segwitv0_pct",
    "fill_target_vs_segwitv0_pct",
    "capacity_vs_taproot_pct",
    "fill_target_vs_taproot_pct",
}

INT_FIELDS = {
    "case_id",
    "pqc_scheme_id",
    "keygen_min_epoch_iterations",
    "keygen_unstable",
    "sign_min_epoch_iterations",
    "sign_unstable",
    "verify_min_epoch_iterations",
    "verify_unstable",
    "verify_script_min_epoch_iterations",
    "verify_script_unstable",
    "pubkey_bytes",
    "signature_bytes",
    "witness_bytes",
    "tx_bytes",
    "tx_weight",
    "tx_vsize",
    "sample_block_batch_size",
    "sample_block_weight",
    "sample_block_weight_delta_vs_empty",
    "fill_block_target_weight_delta",
    "fill_block_spend_count",
    "fill_block_weight",
    "fill_block_weight_delta_vs_empty",
    "max_estimated_spends_per_4mw_block",
    "weight_delta_vs_segwitv0",
    "weight_delta_vs_taproot",
}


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


def quantile(sorted_values, q):
    if len(sorted_values) == 1:
        return sorted_values[0]
    pos = (len(sorted_values) - 1) * q
    low = math.floor(pos)
    high = math.ceil(pos)
    if low == high:
        return sorted_values[low]
    frac = pos - low
    return sorted_values[low] * (1.0 - frac) + sorted_values[high] * frac


def sample_stddev(values):
    if len(values) < 2:
        return 0.0
    return statistics.stdev(values)


def ci95(values):
    if len(values) < 2:
        return values[0], values[0]
    mean = statistics.fmean(values)
    stddev = sample_stddev(values)
    half_width = 1.96 * stddev / math.sqrt(len(values))
    return mean - half_width, mean + half_width


def load_run_rows(path):
    with open(path, encoding="utf-8") as fh:
        payload = json.load(fh)
    return payload.get("cases", []), payload.get("environment", {})


def aggregate_numeric_field(values, field):
    sorted_values = sorted(values)
    median = statistics.median(sorted_values)
    q1 = quantile(sorted_values, 0.25)
    q3 = quantile(sorted_values, 0.75)
    stats = {
        "mean": statistics.fmean(sorted_values),
        "median": median,
        "min": min(sorted_values),
        "max": max(sorted_values),
        "stddev": sample_stddev(sorted_values),
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
    }
    ci_low, ci_high = ci95(sorted_values)
    stats["ci95_low"] = ci_low
    stats["ci95_high"] = ci_high
    if field in INT_FIELDS:
        return int(round(median)), stats
    return median, stats


def aggregate_runs(run_files):
    per_run = []
    environment = None
    for path in run_files:
        rows, env = load_run_rows(path)
        if environment is None:
            environment = env
        per_run.append({"path": str(path), "rows": rows})

    case_order = []
    for run in per_run:
        for row in run["rows"]:
            if row["case_name"] not in case_order:
                case_order.append(row["case_name"])

    aggregated = []
    for case_name in case_order:
        present_rows = []
        for run in per_run:
            row = next((item for item in run["rows"] if item["case_name"] == case_name), None)
            if row is not None:
                present_rows.append(row)
        if not present_rows:
            continue

        agg_row = {
            "case_name": case_name,
            "run_count": len(per_run),
            "present_in_runs": len(present_rows),
        }
        variability = {}
        for field in BASE_FIELDS:
            if field in {"case_name", "case_type", "pqc_scheme_name"}:
                agg_row[field] = present_rows[0].get(field)
                continue
            if field in {"pqc_scheme_id"}:
                agg_row[field] = present_rows[0].get(field)
                continue
            values = [row[field] for row in present_rows]
            agg_value, stats = aggregate_numeric_field(values, field)
            agg_row[field] = agg_value
            variability[field] = stats

        for prefix in ("keygen", "sign", "verify", "verify_script"):
            agg_row[f"{prefix}_unstable_runs"] = int(round(sum(row[f"{prefix}_unstable"] for row in present_rows)))

        aggregated.append({
            "row": agg_row,
            "stats": variability,
        })
    return aggregated, environment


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


def metric_str(value, is_int=False):
    if is_int:
        return str(int(round(value)))
    return f"{value:.3f}"


def render_markdown(aggregated_rows, environment, metadata, output_md):
    rows = [item["row"] for item in aggregated_rows]
    stats = {item["row"]["case_name"]: item["stats"] for item in aggregated_rows}
    segwit = next((row for row in rows if row["case_name"] == "Bitcoin SegWit v0"), None)
    taproot = next((row for row in rows if row["case_name"] == "Bitcoin Taproot"), None)
    run_count = rows[0]["run_count"] if rows else 0
    git_meta = metadata.get("git", {})
    platform_meta = metadata.get("platform", {})
    cpu_meta = metadata.get("cpu", {})
    build_meta = metadata.get("build", {})
    run_meta = metadata.get("run", {})
    aggregation_meta = metadata.get("aggregation", {})

    lines = []
    lines.append("# PQC Benchmark Aggregate Report")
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
    lines.append(f"- repeats: `{run_count}`")
    lines.append(f"- aggregation: `{aggregation_meta.get('center', 'median across runs')}`")
    lines.append(f"- build_dir: `{build_meta.get('build_dir', 'unknown')}`")
    lines.append(f"- build_type: `{build_meta.get('cmake_cache', {}).get('CMAKE_BUILD_TYPE', 'unknown')}`")
    lines.append(f"- compiler: `{build_meta.get('compiler', {}).get('version', 'unknown')}`")
    lines.append(f"- liboqs_enabled: `{build_meta.get('liboqs', {}).get('enabled', False)}`")
    lines.append(f"- liboqs_library: `{build_meta.get('liboqs', {}).get('library', 'unknown')}`")
    lines.append(f"- run_profile: `{run_meta.get('profile', 'unknown')}`")
    lines.append(f"- configure_args: `-DBUILD_BENCH={build_meta.get('configure_args', {}).get('BUILD_BENCH', 'unknown')} -DBUILD_GUI={build_meta.get('configure_args', {}).get('BUILD_GUI', 'unknown')} -DENABLE_IPC={build_meta.get('configure_args', {}).get('ENABLE_IPC', 'unknown')}`")
    if environment:
        lines.append(f"- sample_batch_size: `{environment.get('batch_size', 0)}`")
        lines.append(f"- measured_fill_target_weight_delta: `{environment.get('block_fill_target_weight_delta', 0)}`")
    lines.append("")

    lines.append("## Crypto And Validation")
    lines.append("")
    crypto_rows = []
    for row in rows:
        case_stats = stats[row["case_name"]]
        crypto_rows.append([
            row["case_name"],
            f"{row['present_in_runs']}/{row['run_count']}",
            f"{row['verify_script_median_us']:.3f}",
            f"{row['verify_script_error_pct']:.2f}",
            metric_str(row["verify_script_min_epoch_iterations"], is_int=True),
            metric_str(row["verify_script_unstable_runs"], is_int=True),
            f"{case_stats['verify_script_median_us']['iqr']:.3f}",
            f"{case_stats['verify_script_median_us']['stddev']:.3f}",
            ratio_str(row["verify_script_median_us"], segwit["verify_script_median_us"] if segwit else None),
            ratio_str(row["verify_script_median_us"], taproot["verify_script_median_us"] if taproot else None),
        ])
    lines.extend(render_markdown_table(
        ["Case", "Runs", "VerifyScript us", "VerifyScript err %", "VerifyScript min iters", "VerifyScript unstable runs", "VerifyScript IQR", "VerifyScript sd", "VerifyScript vs SegWit v0", "VerifyScript vs Taproot"],
        crypto_rows,
        ["left", "right", "right", "right", "right", "right", "right", "right", "right", "right"],
    ))
    lines.append("")

    lines.append("## Transaction Size And Wallet Flow")
    lines.append("")
    size_rows = []
    for row in rows:
        case_stats = stats[row["case_name"]]
        size_rows.append([
            row["case_name"],
            f"{row['present_in_runs']}/{row['run_count']}",
            metric_str(row["tx_weight"], is_int=True),
            metric_str(row["tx_vsize"], is_int=True),
            f"{row['construct_sign_wall_ms']:.3f}",
            f"{row['broadcast_wall_ms']:.3f}",
            f"{row['wallet_flow_wall_ms']:.3f}",
            f"{case_stats['wallet_flow_wall_ms']['iqr']:.3f}",
            f"{case_stats['wallet_flow_wall_ms']['stddev']:.3f}",
            metric_str(row["weight_delta_vs_segwitv0"], is_int=True) if row["weight_delta_vs_segwitv0"] is not None else "n/a",
            f"{row['weight_vs_segwitv0']:.2f}x" if row["weight_vs_segwitv0"] is not None else "n/a",
            metric_str(row["weight_delta_vs_taproot"], is_int=True) if row["weight_delta_vs_taproot"] is not None else "n/a",
            f"{row['weight_vs_taproot']:.2f}x" if row["weight_vs_taproot"] is not None else "n/a",
        ])
    lines.extend(render_markdown_table(
        ["Case", "Runs", "Weight", "VSize", "Construct+Sign ms", "Broadcast ms", "Wallet Flow ms", "Wallet Flow IQR", "Wallet Flow sd", "Delta Weight vs SegWit v0", "Weight vs SegWit v0", "Delta Weight vs Taproot", "Weight vs Taproot"],
        size_rows,
        ["left", "right", "right", "right", "right", "right", "right", "right", "right", "right", "right", "right", "right"],
    ))
    lines.append("")

    lines.append("## Block Impact")
    lines.append("")
    block_rows = []
    for row in rows:
        case_stats = stats[row["case_name"]]
        block_rows.append([
            row["case_name"],
            f"{row['present_in_runs']}/{row['run_count']}",
            metric_str(row["fill_block_target_weight_delta"], is_int=True),
            metric_str(row["fill_block_spend_count"], is_int=True),
            metric_str(row["fill_block_weight_delta_vs_empty"], is_int=True),
            f"{row['fill_block_target_achieved_pct']:.1f}%",
            f"{row['fill_block_wallet_flow_wall_ms_avg']:.3f}",
            f"{row['fill_block_mine_block_wall_ms']:.3f}",
            f"{case_stats['fill_block_mine_block_wall_ms']['iqr']:.3f}",
            f"{case_stats['fill_block_mine_block_wall_ms']['stddev']:.3f}",
            metric_str(row["max_estimated_spends_per_4mw_block"], is_int=True),
            percent_str(row["capacity_vs_segwitv0_pct"], 100.0),
            percent_str(row["capacity_vs_taproot_pct"], 100.0),
        ])
    lines.extend(render_markdown_table(
        ["Case", "Runs", "Fill Target Delta", "Fill Spend Count", "Filled Delta", "Target Achieved", "Fill Wallet Flow Avg ms", "Fill Mine ms", "Fill Mine IQR", "Fill Mine sd", "Estimated Max / 4MW Block", "Capacity vs SegWit v0", "Capacity vs Taproot"],
        block_rows,
        ["left", "right", "right", "right", "right", "right", "right", "right", "right", "right", "right", "right", "right"],
    ))
    lines.append("")

    output_md.write_text("\n".join(lines), encoding="utf-8")


def write_summary_csv(aggregated_rows, output_csv):
    rows = [item["row"] for item in aggregated_rows]
    stats = {item["row"]["case_name"]: item["stats"] for item in aggregated_rows}
    fieldnames = BASE_FIELDS + [
        "run_count",
        "present_in_runs",
        "keygen_unstable_runs",
        "sign_unstable_runs",
        "verify_unstable_runs",
        "verify_script_unstable_runs",
        "verify_script_median_us_stddev",
        "verify_script_median_us_iqr",
        "wallet_flow_wall_ms_stddev",
        "wallet_flow_wall_ms_iqr",
        "fill_block_mine_block_wall_ms_stddev",
        "fill_block_mine_block_wall_ms_iqr",
    ]

    with open(output_csv, "w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            case_stats = stats[row["case_name"]]
            out = dict(row)
            out["verify_script_median_us_stddev"] = f"{case_stats['verify_script_median_us']['stddev']:.6f}"
            out["verify_script_median_us_iqr"] = f"{case_stats['verify_script_median_us']['iqr']:.6f}"
            out["wallet_flow_wall_ms_stddev"] = f"{case_stats['wallet_flow_wall_ms']['stddev']:.6f}"
            out["wallet_flow_wall_ms_iqr"] = f"{case_stats['wallet_flow_wall_ms']['iqr']:.6f}"
            out["fill_block_mine_block_wall_ms_stddev"] = f"{case_stats['fill_block_mine_block_wall_ms']['stddev']:.6f}"
            out["fill_block_mine_block_wall_ms_iqr"] = f"{case_stats['fill_block_mine_block_wall_ms']['iqr']:.6f}"
            for key, value in list(out.items()):
                if isinstance(value, float):
                    out[key] = f"{value:.6f}"
            writer.writerow(out)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs-dir", required=True)
    parser.add_argument("--metadata-json")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    runs_dir = Path(args.runs_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    run_files = sorted(runs_dir.glob("run-*/summary.json"))
    if not run_files:
        raise SystemExit("no run summaries found under runs directory")

    aggregated, environment = aggregate_runs(run_files)
    metadata = load_metadata(args.metadata_json) if args.metadata_json else {}

    write_summary_csv(aggregated, output_dir / "summary.csv")
    render_markdown(aggregated, environment, metadata, output_dir / "summary.md")
    (output_dir / "summary.json").write_text(json.dumps({
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": metadata.get("git", {}).get("commit", git_commit()),
        "machine": metadata.get("platform", machine_info()),
        "metadata": metadata,
        "environment": environment,
        "run_count": len(run_files),
        "runs": [str(path) for path in run_files],
        "aggregated": aggregated,
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
