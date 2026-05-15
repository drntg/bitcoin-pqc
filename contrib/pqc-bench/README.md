# PQC Benchmark Pipeline

This directory contains a one-command benchmark pipeline for the experimental PQC fork.

## Entry Point

Run the full pipeline with:

```bash
./contrib/pqc-bench/run_all.sh
```

The script will:

1. configure and build a PQC-enabled benchmark tree
2. run `bench_bitcoin` crypto and `VerifyScript` microbenchmarks
3. start a `regtest` node and measure transaction size and block impact
4. render a final report from `bench.json` plus regtest measurements
5. generate SVG plots from the flattened summary

At the end it prints only the final report path and the Markdown report body.
Detailed logs are written alongside the outputs.
During long steps it also prints periodic timestamped progress updates so the run does not look frozen.

## Output

By default the script writes results to:

```text
bench-results/<UTC timestamp>/
```

Artifacts:

- `summary.md`: human-readable report
- `summary.csv`: flattened numeric summary
- `summary.json`: combined raw results
- `plots/`: SVG figures plus `plots.md` gallery
- `bench.csv`, `bench.json`: `bench_bitcoin` outputs, with `bench.json` as the primary report source
- `regtest.json`: regtest measurement results
- `build.log`, `bench.log`, `regtest.log`, `report.log`, `plot.log`: pipeline logs

## Tunables

Environment variables:

- `BUILD_DIR`: build directory, default `build-pqc-bench`
- `OUTPUT_DIR`: output directory for one run
- `RUN_PROFILE`: benchmark preset, `smoke` or `full`, default `full`
- `MIN_TIME_MS`: minimum time per microbenchmark, default depends on `RUN_PROFILE`
- `BATCH_SIZE`: number of spends in the sampled block-space batch workload, default depends on `RUN_PROFILE`
- `REPEATS`: number of repeated benchmark runs to aggregate, default depends on `RUN_PROFILE`
- `BLOCK_FILL_TARGET_WEIGHT_DELTA`: target weight delta for the measured partial fill-block workload, default depends on `RUN_PROFILE`
- `BUILD_JOBS`: parallelism for the build step, default auto-detected CPU count
- `CLEAN_FIRST`: set to `1` to force a clean rebuild of benchmark targets before running
- `RETRY_CLEAN_BUILD`: set to `0` to disable the automatic clean rebuild retry after a failed incremental build
- `HEARTBEAT_SECONDS`: progress heartbeat interval during long-running steps, default `15`

Example:

```bash
RUN_PROFILE=full REPEATS=5 BLOCK_FILL_TARGET_WEIGHT_DELTA=750000 BUILD_JOBS=6 OUTPUT_DIR=/tmp/pqc-results ./contrib/pqc-bench/run_all.sh
```

Profiles:

- `smoke`: quick sanity check with single-run aggregation
- `full`: repeated measurements with slower defaults intended for report-grade runs

When `REPEATS > 1`, the pipeline stores individual run artifacts under:

```text
bench-results/<UTC timestamp>/runs/run-01/
bench-results/<UTC timestamp>/runs/run-02/
...
```

The top-level `summary.*` files are then aggregated across all runs.

## Troubleshooting

- If the build fails during the final link with archive corruption or stale-object errors, rerun with `CLEAN_FIRST=1` or leave `RETRY_CLEAN_BUILD=1` enabled so the script retries once with `--clean-first`.
- The regtest phase starts `bitcoind` and needs to bind a localhost RPC socket. In restricted sandboxes, run the script outside the sandbox or separately allow the regtest step to open local sockets.

## What Gets Measured

Microbenchmarks:

- Bitcoin SegWit v0 baseline key generation
- Bitcoin SegWit v0 baseline signing
- Bitcoin SegWit v0 baseline verification
- Bitcoin SegWit v0 baseline `VerifyScript`
- Bitcoin Taproot baseline key generation
- Bitcoin Taproot baseline signing
- Bitcoin Taproot baseline verification
- Bitcoin Taproot baseline `VerifyScript`
- PQC key generation
- PQC signing
- PQC verification
- `VerifyScript` validation for a full hybrid PQC witness v2 spend

Regtest measurements:

- Bitcoin SegWit v0 baseline spend size and block impact
- Bitcoin Taproot baseline spend size and block impact
- PQC pubkey size
- PQC signature size
- witness size
- raw transaction size
- transaction weight and vsize
- wallet construction/signing wall-clock time
- wallet broadcast wall-clock time
- end-to-end wallet flow wall-clock time
- block weight impact for a sampled spend batch
- measured partial fill-block workload against a target weight delta
- estimated maximum spends per 4 MWU block

The final report also includes relative comparisons against the Bitcoin SegWit v0 and Taproot baselines.

## Plot Outputs

The plot generator currently creates:

- `verify_script_us.svg`: median `VerifyScript` latency
- `tx_weight.svg`: transaction weight per spend
- `max_spends_per_block.svg`: estimated spends per 4 MWU block
- `witness_bytes.svg`: witness payload size
- `sign_vs_verify_us.svg`: signing versus verification microbenchmarks
- `tradeoff_verify_vs_weight.svg`: validation-cost versus block-cost scatter plot

All plots are generated as pure SVG with no extra Python dependencies.

## Aggregation

Repeated runs are aggregated by `contrib/pqc-bench/aggregate_runs.py`:

- per-run `summary.json` files are read from `runs/run-*/`
- top-level numeric metrics are aggregated using the median across runs
- timing metrics also include sample standard deviation and IQR in the aggregate outputs
- the aggregate `summary.csv` keeps the same core columns so the plot generator can run unchanged
