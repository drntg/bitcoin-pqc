#!/usr/bin/env python3
# Copyright (c) 2026
# Distributed under the MIT software license.

import argparse
import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path


BOOL_TRUE = {"1", "on", "true", "yes"}


def run_text(args):
    try:
        return subprocess.check_output(args, text=True).strip()
    except Exception:
        return ""


def git_commit():
    return run_text(["git", "rev-parse", "HEAD"]) or "unknown"


def git_branch():
    return run_text(["git", "rev-parse", "--abbrev-ref", "HEAD"]) or "unknown"


def parse_cmake_cache(cache_path):
    values = {}
    if not cache_path.exists():
        return values

    for line in cache_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line or line.startswith("//") or line.startswith("#") or "=" not in line or ":" not in line:
            continue
        key_type, value = line.split("=", 1)
        key, _type = key_type.split(":", 1)
        values[key] = value
    return values


def as_bool(value):
    return str(value).strip().lower() in BOOL_TRUE


def compiler_info(path):
    if not path:
        return {"path": "", "version": "unknown"}
    first_line = run_text([path, "--version"]).splitlines()
    return {
        "path": path,
        "version": first_line[0] if first_line else "unknown",
    }


def lscpu_info():
    text = run_text(["lscpu"])
    info = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        info[key.strip()] = value.strip()
    return {
        "architecture": info.get("Architecture", platform.machine() or "unknown"),
        "cpu_model": info.get("Model name", "unknown"),
        "cpu_vendor": info.get("Vendor ID", "unknown"),
        "logical_cpus": int(info["CPU(s)"]) if info.get("CPU(s)", "").isdigit() else None,
        "cores_per_socket": int(info["Core(s) per socket"]) if info.get("Core(s) per socket", "").isdigit() else None,
        "threads_per_core": int(info["Thread(s) per core"]) if info.get("Thread(s) per core", "").isdigit() else None,
        "sockets": int(info["Socket(s)"]) if info.get("Socket(s)", "").isdigit() else None,
    }


def collect_metadata(args):
    cache = parse_cmake_cache(Path(args.build_dir) / "CMakeCache.txt")
    oqs_library = cache.get("OQS_LIBRARY", "")
    oqs_include_dir = cache.get("OQS_INCLUDE_DIR", "")
    has_oqs = bool(oqs_library and oqs_include_dir)
    compiler_path = cache.get("CMAKE_CXX_COMPILER", "")

    return {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "git": {
            "commit": git_commit(),
            "branch": git_branch(),
        },
        "platform": {
            "platform": platform.platform(),
            "system": platform.system(),
            "release": platform.release(),
            "machine": platform.machine() or "unknown",
            "processor": platform.processor() or platform.machine() or "unknown",
            "python": platform.python_version(),
            "hostname": platform.node() or "unknown",
        },
        "cpu": lscpu_info(),
        "build": {
            "build_dir": str(Path(args.build_dir).resolve()),
            "cmake_cache": {
                "CMAKE_BUILD_TYPE": cache.get("CMAKE_BUILD_TYPE", "unknown"),
                "BUILD_BENCH": cache.get("BUILD_BENCH", "unknown"),
                "BUILD_GUI": cache.get("BUILD_GUI", "unknown"),
                "ENABLE_IPC": cache.get("ENABLE_IPC", "unknown"),
                "ENABLE_WALLET": cache.get("ENABLE_WALLET", "unknown"),
                "ENABLE_EXTERNAL_SIGNER": cache.get("ENABLE_EXTERNAL_SIGNER", "unknown"),
            },
            "compiler": compiler_info(compiler_path),
            "configure_args": {
                "BUILD_BENCH": "ON",
                "BUILD_GUI": "OFF",
                "ENABLE_IPC": "OFF",
            },
            "liboqs": {
                "enabled": has_oqs,
                "library": oqs_library or "not-found",
                "include_dir": oqs_include_dir or "not-found",
            },
        },
        "run": {
            "profile": args.run_profile,
            "repeats": args.repeats,
            "min_time_ms": args.min_time_ms,
            "batch_size": args.batch_size,
            "block_fill_target_weight_delta": args.block_fill_target_weight_delta,
            "build_jobs": args.build_jobs,
            "clean_first": bool(args.clean_first),
            "retry_clean_build": bool(args.retry_clean_build),
            "heartbeat_seconds": args.heartbeat_seconds,
        },
        "aggregation": {
            "per_run_report_source": "bench.json + regtest.json",
            "aggregate_input": "runs/run-*/summary.json",
            "center": "median across runs",
            "dispersion": ["stddev", "iqr", "ci95"],
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--build-dir", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--run-profile", required=True)
    parser.add_argument("--repeats", type=int, required=True)
    parser.add_argument("--min-time-ms", type=int, required=True)
    parser.add_argument("--batch-size", type=int, required=True)
    parser.add_argument("--block-fill-target-weight-delta", type=int, required=True)
    parser.add_argument("--build-jobs", type=int, required=True)
    parser.add_argument("--clean-first", type=int, required=True)
    parser.add_argument("--retry-clean-build", type=int, required=True)
    parser.add_argument("--heartbeat-seconds", type=int, required=True)
    args = parser.parse_args()

    metadata = collect_metadata(args)
    Path(args.output).write_text(json.dumps(metadata, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
