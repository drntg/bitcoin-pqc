#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BUILD_DIR="${BUILD_DIR:-$ROOT_DIR/build-pqc-bench}"
TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
OUTPUT_DIR="${OUTPUT_DIR:-$ROOT_DIR/bench-results/$TIMESTAMP}"
RUN_PROFILE="${RUN_PROFILE:-full}"
BUILD_JOBS="${BUILD_JOBS:-}"
CLEAN_FIRST="${CLEAN_FIRST:-0}"
RETRY_CLEAN_BUILD="${RETRY_CLEAN_BUILD:-1}"
RUNS_DIR="$OUTPUT_DIR/runs"
BUILD_LOG="$OUTPUT_DIR/build.log"
AGGREGATE_LOG="$OUTPUT_DIR/aggregate.log"
PLOT_LOG="$OUTPUT_DIR/plot.log"
METADATA_JSON="$OUTPUT_DIR/metadata.json"
RUN_BENCH_LOG=""
RUN_REGTEST_LOG=""
RUN_REPORT_LOG=""
CURRENT_RUN=""
HEARTBEAT_SECONDS="${HEARTBEAT_SECONDS:-15}"

case "$RUN_PROFILE" in
  smoke)
    DEFAULT_MIN_TIME_MS=50
    DEFAULT_BATCH_SIZE=10
    DEFAULT_REPEATS=1
    DEFAULT_BLOCK_FILL_TARGET_WEIGHT_DELTA=250000
    ;;
  full)
    DEFAULT_MIN_TIME_MS=150
    DEFAULT_BATCH_SIZE=20
    DEFAULT_REPEATS=10
    DEFAULT_BLOCK_FILL_TARGET_WEIGHT_DELTA=500000
    ;;
  *)
    echo "Unknown RUN_PROFILE: $RUN_PROFILE"
    echo "Expected one of: smoke, full"
    exit 1
    ;;
esac

MIN_TIME_MS="${MIN_TIME_MS:-$DEFAULT_MIN_TIME_MS}"
BATCH_SIZE="${BATCH_SIZE:-$DEFAULT_BATCH_SIZE}"
REPEATS="${REPEATS:-$DEFAULT_REPEATS}"
BLOCK_FILL_TARGET_WEIGHT_DELTA="${BLOCK_FILL_TARGET_WEIGHT_DELTA:-$DEFAULT_BLOCK_FILL_TARGET_WEIGHT_DELTA}"

mkdir -p "$OUTPUT_DIR" "$RUNS_DIR"

default_build_jobs() {
  if [[ -n "$BUILD_JOBS" ]]; then
    echo "$BUILD_JOBS"
    return
  fi

  if command -v nproc >/dev/null 2>&1; then
    nproc
    return
  fi

  if command -v getconf >/dev/null 2>&1; then
    getconf _NPROCESSORS_ONLN
    return
  fi

  echo 1
}

BUILD_JOBS="$(default_build_jobs)"

timestamp() {
  date -u +"%Y-%m-%dT%H:%M:%SZ"
}

announce() {
  echo "[$(timestamp)] $*"
}

run_logged() {
  local label="$1"
  local logfile="$2"
  shift 2

  announce "Starting $label"
  {
    printf '[%s] START %s\n' "$(timestamp)" "$label"
    "$@"
    local status=$?
    printf '[%s] END %s status=%s\n' "$(timestamp)" "$label" "$status"
    exit "$status"
  } >>"$logfile" 2>&1 &

  local pid=$!
  local started_at
  started_at="$(date +%s)"

  while kill -0 "$pid" 2>/dev/null; do
    sleep "$HEARTBEAT_SECONDS"
    if kill -0 "$pid" 2>/dev/null; then
      local now elapsed
      now="$(date +%s)"
      elapsed="$((now - started_at))"
      announce "$label still running (${elapsed}s elapsed, log: $logfile)"
    fi
  done

  wait "$pid"
  local status=$?
  if [[ "$status" -eq 0 ]]; then
    local finished_at elapsed
    finished_at="$(date +%s)"
    elapsed="$((finished_at - started_at))"
    announce "Finished $label (${elapsed}s)"
  fi
  return "$status"
}

on_error() {
  echo "PQC benchmark pipeline failed."
  echo "Logs:"
  echo "  build:   $BUILD_LOG"
  if [[ -n "$CURRENT_RUN" ]]; then
    echo "  run:     $CURRENT_RUN"
    echo "  bench:   $RUN_BENCH_LOG"
    echo "  regtest: $RUN_REGTEST_LOG"
    echo "  report:  $RUN_REPORT_LOG"
  fi
  echo "  aggregate: $AGGREGATE_LOG"
  echo "  plots:   $PLOT_LOG"
}

trap on_error ERR

build_targets() {
  local args=(
    cmake --build "$BUILD_DIR" --target bench_bitcoin bitcoind bitcoin-cli
    "-j$BUILD_JOBS"
  )

  if [[ "$CLEAN_FIRST" == "1" ]]; then
    args+=(--clean-first)
  fi

  if run_logged "build bench_bitcoin/bitcoind/bitcoin-cli" "$BUILD_LOG" "${args[@]}"; then
    return 0
  fi

  if [[ "$RETRY_CLEAN_BUILD" != "1" || "$CLEAN_FIRST" == "1" ]]; then
    return 1
  fi

  announce "Build failed; retrying once with --clean-first to recover from stale incremental artifacts"
  run_logged "build bench_bitcoin/bitcoind/bitcoin-cli (clean retry)" "$BUILD_LOG" \
    cmake --build "$BUILD_DIR" --target bench_bitcoin bitcoind bitcoin-cli --clean-first "-j$BUILD_JOBS"
}

announce "PQC benchmark pipeline started"
announce "Output dir: $OUTPUT_DIR"
announce "Profile: $RUN_PROFILE"
announce "Parameters: REPEATS=$REPEATS MIN_TIME_MS=$MIN_TIME_MS BATCH_SIZE=$BATCH_SIZE BLOCK_FILL_TARGET_WEIGHT_DELTA=$BLOCK_FILL_TARGET_WEIGHT_DELTA BUILD_JOBS=$BUILD_JOBS CLEAN_FIRST=$CLEAN_FIRST RETRY_CLEAN_BUILD=$RETRY_CLEAN_BUILD HEARTBEAT_SECONDS=$HEARTBEAT_SECONDS"

run_logged "configure" "$BUILD_LOG" \
  cmake -S "$ROOT_DIR" -B "$BUILD_DIR" \
    -DBUILD_BENCH=ON \
    -DBUILD_GUI=OFF \
    -DENABLE_IPC=OFF

build_targets

run_logged "collect reproducibility metadata" "$BUILD_LOG" \
  python3 "$ROOT_DIR/contrib/pqc-bench/collect_metadata.py" \
    --build-dir "$BUILD_DIR" \
    --output "$METADATA_JSON" \
    --run-profile "$RUN_PROFILE" \
    --repeats "$REPEATS" \
    --min-time-ms "$MIN_TIME_MS" \
    --batch-size "$BATCH_SIZE" \
    --block-fill-target-weight-delta "$BLOCK_FILL_TARGET_WEIGHT_DELTA" \
    --build-jobs "$BUILD_JOBS" \
    --clean-first "$CLEAN_FIRST" \
    --retry-clean-build "$RETRY_CLEAN_BUILD" \
    --heartbeat-seconds "$HEARTBEAT_SECONDS"

for ((i=1; i<=REPEATS; i++)); do
  CURRENT_RUN="$(printf 'run-%02d' "$i")"
  RUN_DIR="$RUNS_DIR/$CURRENT_RUN"
  mkdir -p "$RUN_DIR"
  RUN_BENCH_LOG="$RUN_DIR/bench.log"
  RUN_REGTEST_LOG="$RUN_DIR/regtest.log"
  RUN_REPORT_LOG="$RUN_DIR/report.log"

  announce "Run $i/$REPEATS -> $RUN_DIR"

  run_logged "$CURRENT_RUN bench_bitcoin" "$RUN_BENCH_LOG" \
    "$BUILD_DIR/bin/bench_bitcoin" \
      -filter='^(PQC|BTC).*$' \
      -min-time="$MIN_TIME_MS" \
      -output-csv="$RUN_DIR/bench.csv" \
      -output-json="$RUN_DIR/bench.json"

  run_logged "$CURRENT_RUN regtest measurement" "$RUN_REGTEST_LOG" \
    python3 "$ROOT_DIR/contrib/pqc-bench/measure_regtest.py" \
      --bitcoind "$BUILD_DIR/bin/bitcoind" \
      --bitcoin-cli "$BUILD_DIR/bin/bitcoin-cli" \
      --batch-size "$BATCH_SIZE" \
      --block-fill-target-weight-delta "$BLOCK_FILL_TARGET_WEIGHT_DELTA" \
      --output "$RUN_DIR/regtest.json"

  run_logged "$CURRENT_RUN report render" "$RUN_REPORT_LOG" \
    python3 "$ROOT_DIR/contrib/pqc-bench/render_report.py" \
      --bench-json "$RUN_DIR/bench.json" \
      --regtest-json "$RUN_DIR/regtest.json" \
      --metadata-json "$METADATA_JSON" \
      --output-dir "$RUN_DIR"
done

run_logged "aggregate runs" "$AGGREGATE_LOG" \
  python3 "$ROOT_DIR/contrib/pqc-bench/aggregate_runs.py" \
    --runs-dir "$RUNS_DIR" \
    --metadata-json "$METADATA_JSON" \
    --output-dir "$OUTPUT_DIR"

run_logged "generate plots" "$PLOT_LOG" \
  python3 "$ROOT_DIR/contrib/pqc-bench/plot_report.py" \
    --summary-csv "$OUTPUT_DIR/summary.csv" \
    --output-dir "$OUTPUT_DIR/plots"

echo "PQC benchmark report: $OUTPUT_DIR/summary.md"
echo "PQC benchmark plots:  $OUTPUT_DIR/plots/plots.md"
echo
cat "$OUTPUT_DIR/summary.md"
