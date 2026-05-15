#!/usr/bin/env python3
# Copyright (c) 2026
# Distributed under the MIT software license.

import argparse
import csv
import math
from pathlib import Path


SVG_NS = "http://www.w3.org/2000/svg"
WIDTH = 1180
HEIGHT = 760
PLOT_LEFT = 120
PLOT_RIGHT = 40
PLOT_TOP = 90
PLOT_BOTTOM = 140
PLOT_WIDTH = WIDTH - PLOT_LEFT - PLOT_RIGHT
PLOT_HEIGHT = HEIGHT - PLOT_TOP - PLOT_BOTTOM

COLORS = {
    "Bitcoin SegWit v0": "#56606b",
    "Bitcoin Taproot": "#1d3557",
    "Dilithium2": "#e76f51",
    "Falcon-512": "#2a9d8f",
    "MAYO-1": "#4d908e",
    "SPHINCS+-SHA2-128f-simple": "#c1121f",
}

SHORT_LABELS = {
    "Bitcoin SegWit v0": "SegWit v0",
    "Bitcoin Taproot": "Taproot",
    "Dilithium2": "Dilithium2",
    "Falcon-512": "Falcon-512",
    "MAYO-1": "MAYO-1",
    "SPHINCS+-SHA2-128f-simple": "SPHINCS+",
}

EXCLUDED_CASES = {"Dummy"}

DESCRIPTIONS = {
    "verify_script_us.svg": "Median VerifyScript latency per input. Log scale keeps SPHINCS+ comparable on the same chart.",
    "tx_weight.svg": "Measured transaction weight for one spend. This is the main block-space cost metric.",
    "max_spends_per_block.svg": "Estimated maximum spends per 4 MWU block at the measured input weight.",
    "witness_bytes.svg": "Total witness size for one spend, showing direct witness overhead.",
    "sign_vs_verify_us.svg": "Signing versus verification microbenchmark medians per benchmark case.",
    "tradeoff_verify_vs_weight.svg": "Validation cost versus block-space cost trade-off. Bottom-left is best.",
}


def escape_xml(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def load_rows(summary_csv):
    rows = []
    with open(summary_csv, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            if row["case_name"] in EXCLUDED_CASES:
                continue
            rows.append({
                "case_name": row["case_name"],
                "keygen_median_us": float(row["keygen_median_us"]),
                "sign_median_us": float(row["sign_median_us"]),
                "verify_median_us": float(row["verify_median_us"]),
                "verify_script_median_us": float(row["verify_script_median_us"]),
                "pubkey_bytes": int(row["pubkey_bytes"]),
                "signature_bytes": int(row["signature_bytes"]),
                "witness_bytes": int(row["witness_bytes"]),
                "tx_weight": int(row["tx_weight"]),
                "max_estimated_spends_per_4mw_block": int(row["max_estimated_spends_per_4mw_block"]),
            })
    return rows


def color_for(name):
    return COLORS.get(name, "#777777")


def label_for(name):
    return SHORT_LABELS.get(name, name)


def svg_header():
    return [
        f'<svg xmlns="{SVG_NS}" width="{WIDTH}" height="{HEIGHT}" viewBox="0 0 {WIDTH} {HEIGHT}">',
        '<rect width="100%" height="100%" fill="#fcfbf7" />',
        f'<rect x="{PLOT_LEFT}" y="{PLOT_TOP}" width="{PLOT_WIDTH}" height="{PLOT_HEIGHT}" fill="#fffdf8" stroke="#d8d2c7" stroke-width="1" />',
    ]


def svg_footer():
    return ["</svg>"]


def add_title(lines, title, subtitle):
    lines.append(f'<text x="{PLOT_LEFT}" y="42" font-size="30" font-family="Georgia, serif" font-weight="700" fill="#1f2933">{escape_xml(title)}</text>')
    lines.append(f'<text x="{PLOT_LEFT}" y="68" font-size="15" font-family="Verdana, sans-serif" fill="#52606d">{escape_xml(subtitle)}</text>')


def format_tick(value):
    if value >= 1000:
        return f"{value:,.0f}"
    if value >= 100:
        return f"{value:.0f}"
    if value >= 10:
        return f"{value:.1f}"
    return f"{value:.2f}"


def draw_y_axis(lines, tick_values, y_fn, label):
    for tick in tick_values:
        y = y_fn(tick)
        lines.append(f'<line x1="{PLOT_LEFT}" y1="{y:.2f}" x2="{PLOT_LEFT + PLOT_WIDTH}" y2="{y:.2f}" stroke="#ebe7df" stroke-width="1" />')
        lines.append(f'<text x="{PLOT_LEFT - 12}" y="{y + 5:.2f}" text-anchor="end" font-size="13" font-family="Verdana, sans-serif" fill="#52606d">{escape_xml(format_tick(tick))}</text>')
    lines.append(f'<line x1="{PLOT_LEFT}" y1="{PLOT_TOP}" x2="{PLOT_LEFT}" y2="{PLOT_TOP + PLOT_HEIGHT}" stroke="#7b8794" stroke-width="1.4" />')
    lines.append(f'<text x="28" y="{PLOT_TOP + PLOT_HEIGHT / 2:.2f}" transform="rotate(-90 28 {PLOT_TOP + PLOT_HEIGHT / 2:.2f})" text-anchor="middle" font-size="14" font-family="Verdana, sans-serif" fill="#334e68">{escape_xml(label)}</text>')


def draw_x_baseline(lines):
    y = PLOT_TOP + PLOT_HEIGHT
    lines.append(f'<line x1="{PLOT_LEFT}" y1="{y}" x2="{PLOT_LEFT + PLOT_WIDTH}" y2="{y}" stroke="#7b8794" stroke-width="1.4" />')


def nice_linear_ticks(max_value, count=6):
    if max_value <= 0:
        return [0, 1]
    rough = max_value / max(count - 1, 1)
    magnitude = 10 ** math.floor(math.log10(rough))
    for step in (1, 2, 5, 10):
        candidate = step * magnitude
        if rough <= candidate:
            tick_step = candidate
            break
    top = math.ceil(max_value / tick_step) * tick_step
    return [i * tick_step for i in range(0, int(top / tick_step) + 1)]


def linear_y_fn(max_value):
    max_value = max(max_value, 1.0)
    def fn(value):
        return PLOT_TOP + PLOT_HEIGHT - (value / max_value) * PLOT_HEIGHT
    return fn


def log_ticks(values):
    min_exp = math.floor(math.log10(min(values)))
    max_exp = math.ceil(math.log10(max(values)))
    ticks = []
    for exp in range(min_exp, max_exp + 1):
        ticks.append(10 ** exp)
    return ticks


def log_domain(values):
    min_exp = math.floor(math.log10(min(values)))
    max_exp = math.ceil(math.log10(max(values)))
    if min_exp == max_exp:
        max_exp += 1
    return 10 ** min_exp, 10 ** max_exp


def log_y_fn(values):
    min_v, max_v = log_domain(values)
    min_log = math.log10(min_v)
    max_log = math.log10(max_v)
    span = max(max_log - min_log, 1e-9)

    def fn(value):
        return PLOT_TOP + PLOT_HEIGHT - ((math.log10(value) - min_log) / span) * PLOT_HEIGHT

    return fn


def draw_bar_chart(rows, metric, title, subtitle, y_label, output_path, log_scale=False):
    values = [max(float(row[metric]), 1e-9) for row in rows]
    lines = svg_header()
    add_title(lines, title, subtitle)
    if log_scale:
        ticks = log_ticks(values)
        y_fn = log_y_fn(values)
    else:
        ticks = nice_linear_ticks(max(values))
        y_fn = linear_y_fn(max(ticks))
    draw_y_axis(lines, ticks, y_fn, y_label)
    draw_x_baseline(lines)

    bar_count = len(rows)
    slot_width = PLOT_WIDTH / bar_count
    bar_width = min(86, slot_width * 0.62)

    for idx, row in enumerate(rows):
        x = PLOT_LEFT + slot_width * idx + (slot_width - bar_width) / 2
        value = float(row[metric])
        y = y_fn(max(value, 1e-9 if log_scale else 0.0))
        height = PLOT_TOP + PLOT_HEIGHT - y
        color = color_for(row["case_name"])
        lines.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{bar_width:.2f}" height="{height:.2f}" rx="6" fill="{color}" />')
        lines.append(f'<text x="{x + bar_width / 2:.2f}" y="{y - 10:.2f}" text-anchor="middle" font-size="13" font-family="Verdana, sans-serif" fill="#1f2933">{escape_xml(format_tick(value))}</text>')
        lx = x + bar_width / 2
        ly = PLOT_TOP + PLOT_HEIGHT + 26
        lines.append(f'<text x="{lx:.2f}" y="{ly:.2f}" text-anchor="end" transform="rotate(-35 {lx:.2f} {ly:.2f})" font-size="13" font-family="Verdana, sans-serif" fill="#334e68">{escape_xml(label_for(row["case_name"]))}</text>')

    lines.extend(svg_footer())
    output_path.write_text("\n".join(lines), encoding="utf-8")


def draw_grouped_bar_chart(rows, left_metric, right_metric, title, subtitle, y_label, output_path, log_scale=False):
    values = [max(float(row[left_metric]), 1e-9) for row in rows] + [max(float(row[right_metric]), 1e-9) for row in rows]
    lines = svg_header()
    add_title(lines, title, subtitle)
    if log_scale:
        ticks = log_ticks(values)
        y_fn = log_y_fn(values)
    else:
        ticks = nice_linear_ticks(max(values))
        y_fn = linear_y_fn(max(ticks))
    draw_y_axis(lines, ticks, y_fn, y_label)
    draw_x_baseline(lines)

    slot_width = PLOT_WIDTH / len(rows)
    bar_width = min(34, slot_width * 0.28)
    gap = min(12, slot_width * 0.08)

    legend_x = WIDTH - 250
    legend_y = 40
    lines.append(f'<rect x="{legend_x}" y="{legend_y}" width="18" height="18" fill="#d97706" rx="3" />')
    lines.append(f'<text x="{legend_x + 26}" y="{legend_y + 14}" font-size="13" font-family="Verdana, sans-serif" fill="#334e68">Sign</text>')
    lines.append(f'<rect x="{legend_x + 92}" y="{legend_y}" width="18" height="18" fill="#2563eb" rx="3" />')
    lines.append(f'<text x="{legend_x + 118}" y="{legend_y + 14}" font-size="13" font-family="Verdana, sans-serif" fill="#334e68">Verify</text>')

    for idx, row in enumerate(rows):
        center = PLOT_LEFT + slot_width * idx + slot_width / 2
        for offset, metric, fill in (
            (-bar_width - gap / 2, left_metric, "#d97706"),
            (gap / 2, right_metric, "#2563eb"),
        ):
            value = float(row[metric])
            x = center + offset
            y = y_fn(max(value, 1e-9 if log_scale else 0.0))
            height = PLOT_TOP + PLOT_HEIGHT - y
            lines.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{bar_width:.2f}" height="{height:.2f}" rx="5" fill="{fill}" />')
        lx = center
        ly = PLOT_TOP + PLOT_HEIGHT + 26
        lines.append(f'<text x="{lx:.2f}" y="{ly:.2f}" text-anchor="end" transform="rotate(-35 {lx:.2f} {ly:.2f})" font-size="13" font-family="Verdana, sans-serif" fill="#334e68">{escape_xml(label_for(row["case_name"]))}</text>')

    lines.extend(svg_footer())
    output_path.write_text("\n".join(lines), encoding="utf-8")


def draw_scatter(rows, x_metric, y_metric, title, subtitle, x_label, y_label, output_path):
    x_values = [max(float(row[x_metric]), 1e-9) for row in rows]
    y_values = [max(float(row[y_metric]), 1e-9) for row in rows]
    x_min, x_max = log_domain(x_values)
    y_min, y_max = log_domain(y_values)
    x_min_log = math.log10(x_min)
    x_max_log = math.log10(x_max)
    y_min_log = math.log10(y_min)
    y_max_log = math.log10(y_max)
    x_span = max(x_max_log - x_min_log, 1e-9)
    y_span = max(y_max_log - y_min_log, 1e-9)

    def x_fn(value):
        return PLOT_LEFT + ((math.log10(value) - x_min_log) / x_span) * PLOT_WIDTH

    def y_fn(value):
        return PLOT_TOP + PLOT_HEIGHT - ((math.log10(value) - y_min_log) / y_span) * PLOT_HEIGHT

    lines = svg_header()
    add_title(lines, title, subtitle)

    for tick in log_ticks(x_values):
        x = x_fn(tick)
        lines.append(f'<line x1="{x:.2f}" y1="{PLOT_TOP}" x2="{x:.2f}" y2="{PLOT_TOP + PLOT_HEIGHT}" stroke="#ebe7df" stroke-width="1" />')
        lines.append(f'<text x="{x:.2f}" y="{PLOT_TOP + PLOT_HEIGHT + 26}" text-anchor="middle" font-size="13" font-family="Verdana, sans-serif" fill="#52606d">{escape_xml(format_tick(tick))}</text>')

    for tick in log_ticks(y_values):
        y = y_fn(tick)
        lines.append(f'<line x1="{PLOT_LEFT}" y1="{y:.2f}" x2="{PLOT_LEFT + PLOT_WIDTH}" y2="{y:.2f}" stroke="#ebe7df" stroke-width="1" />')
        lines.append(f'<text x="{PLOT_LEFT - 12}" y="{y + 5:.2f}" text-anchor="end" font-size="13" font-family="Verdana, sans-serif" fill="#52606d">{escape_xml(format_tick(tick))}</text>')

    lines.append(f'<line x1="{PLOT_LEFT}" y1="{PLOT_TOP + PLOT_HEIGHT}" x2="{PLOT_LEFT + PLOT_WIDTH}" y2="{PLOT_TOP + PLOT_HEIGHT}" stroke="#7b8794" stroke-width="1.4" />')
    lines.append(f'<line x1="{PLOT_LEFT}" y1="{PLOT_TOP}" x2="{PLOT_LEFT}" y2="{PLOT_TOP + PLOT_HEIGHT}" stroke="#7b8794" stroke-width="1.4" />')
    lines.append(f'<text x="{PLOT_LEFT + PLOT_WIDTH / 2:.2f}" y="{HEIGHT - 38}" text-anchor="middle" font-size="14" font-family="Verdana, sans-serif" fill="#334e68">{escape_xml(x_label)}</text>')
    lines.append(f'<text x="28" y="{PLOT_TOP + PLOT_HEIGHT / 2:.2f}" transform="rotate(-90 28 {PLOT_TOP + PLOT_HEIGHT / 2:.2f})" text-anchor="middle" font-size="14" font-family="Verdana, sans-serif" fill="#334e68">{escape_xml(y_label)}</text>')

    for row in rows:
        x = x_fn(float(row[x_metric]))
        y = y_fn(float(row[y_metric]))
        color = color_for(row["case_name"])
        lines.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="8" fill="{color}" stroke="#ffffff" stroke-width="2" />')
        lines.append(f'<text x="{x + 10:.2f}" y="{y - 10:.2f}" font-size="13" font-family="Verdana, sans-serif" fill="#1f2933">{escape_xml(label_for(row["case_name"]))}</text>')

    lines.extend(svg_footer())
    output_path.write_text("\n".join(lines), encoding="utf-8")


def write_gallery(plot_dir, generated_files):
    lines = ["# PQC Benchmark Plots", ""]
    lines.append("Generated from `summary.csv`. These plots are intended for thesis figures and quick visual comparison.")
    lines.append("")
    for file_name in generated_files:
        lines.append(f"## `{file_name}`")
        lines.append("")
        lines.append(DESCRIPTIONS[file_name])
        lines.append("")
        lines.append(f"![{file_name}]({file_name})")
        lines.append("")
    (plot_dir / "plots.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary-csv", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()

    rows = load_rows(args.summary_csv)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    generated = []

    charts = [
        ("verify_script_us.svg", lambda p: draw_bar_chart(
            rows,
            "verify_script_median_us",
            "Validation Cost Per Input",
            "Median VerifyScript latency, log scale",
            "VerifyScript time (us, log scale)",
            p,
            log_scale=True,
        )),
        ("tx_weight.svg", lambda p: draw_bar_chart(
            rows,
            "tx_weight",
            "Transaction Weight Per Spend",
            "Measured weight of a single confirmed spend, log scale",
            "Transaction weight (WU, log scale)",
            p,
            log_scale=True,
        )),
        ("max_spends_per_block.svg", lambda p: draw_bar_chart(
            rows,
            "max_estimated_spends_per_4mw_block",
            "Estimated Capacity Per 4 MWU Block",
            "Higher is better",
            "Estimated spends per block",
            p,
            log_scale=False,
        )),
        ("witness_bytes.svg", lambda p: draw_bar_chart(
            rows,
            "witness_bytes",
            "Witness Size Per Spend",
            "Total witness payload, log scale",
            "Witness bytes (log scale)",
            p,
            log_scale=True,
        )),
        ("sign_vs_verify_us.svg", lambda p: draw_grouped_bar_chart(
            rows,
            "sign_median_us",
            "verify_median_us",
            "Signing Versus Verification",
            "Microbenchmark medians, log scale",
            "Time (us, log scale)",
            p,
            log_scale=True,
        )),
        ("tradeoff_verify_vs_weight.svg", lambda p: draw_scatter(
            rows,
            "verify_script_median_us",
            "tx_weight",
            "Validation Cost Versus Block Cost",
            "Log-log scatter. Bottom-left is best.",
            "VerifyScript time (us, log scale)",
            "Transaction weight (WU, log scale)",
            p,
        )),
    ]

    for file_name, draw in charts:
        path = output_dir / file_name
        draw(path)
        generated.append(file_name)

    write_gallery(output_dir, generated)


if __name__ == "__main__":
    main()
