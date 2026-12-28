#!/usr/bin/env python3
"""Summarize the three-way rocket bench comparison (JSONL of AUTO_PERF_RESULT)."""

import argparse
import json
import math
import statistics


BACKENDS = ("cpp", "verilator", "verilator_chisel")
CASE_ORDER = ["dhrystone", "coremark", "mm", "multiply", "qsort", "median"]


def median_or_none(values):
    return statistics.median(values) if values else None


def geomean(values):
    values = [v for v in values if v and v > 0]
    if not values:
        return None
    return math.exp(sum(math.log(v) for v in values) / len(values))


def fmt(value, digits=1):
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:,.{digits}f}"
    return str(value)


def summarize(rows):
    by_case = {}
    for row in rows:
        case = str(row.get("case") or "?")
        backend = str(row.get("backend") or "?")
        by_case.setdefault(case, {}).setdefault(backend, []).append(row)
    cases = [c for c in CASE_ORDER if c in by_case]
    cases += sorted(c for c in by_case if c not in CASE_ORDER)
    table = []
    errors = []
    for case in cases:
        agg = {}
        for backend in BACKENDS:
            runs = by_case[case].get(backend, [])
            statuses = sorted({str(r.get("status") or "?") for r in runs})
            status = "pass" if runs and statuses == ["pass"] else ("/".join(statuses) or "missing")
            completed_cycles = sorted({r.get("cycles") for r in runs
                                       if r.get("completed") and r.get("cycles") is not None})
            cycles = completed_cycles[0] if len(completed_cycles) == 1 else None
            cps_values = [r.get("cycles_per_s") for r in runs
                          if r.get("cycles_per_s") is not None]
            agg[backend] = {
                "status": status,
                "cycles": cycles,
                "cycles_values": completed_cycles,
                "cps": median_or_none(cps_values),
                "verdicts": sorted({str(r.get("verdict") or "?") for r in runs}),
            }
        cps = {b: agg[b]["cps"] for b in BACKENDS}
        ratios = {
            "vl_over_chisel": (cps["verilator"] / cps["verilator_chisel"]
                               if cps["verilator"] and cps["verilator_chisel"] else None),
            "cpp_over_vl": (cps["cpp"] / cps["verilator"]
                            if cps["cpp"] and cps["verilator"] else None),
            "cpp_over_chisel": (cps["cpp"] / cps["verilator_chisel"]
                                if cps["cpp"] and cps["verilator_chisel"] else None),
        }
        cyc = {b: agg[b]["cycles"] for b in BACKENDS}
        delta = (cyc["verilator_chisel"] - cyc["verilator"]
                 if cyc["verilator_chisel"] is not None and cyc["verilator"] is not None else None)
        for backend in BACKENDS:
            if agg[backend]["status"] != "pass":
                errors.append(f"{case}: {backend} status={agg[backend]['status']}")
            if agg[backend]["verdicts"] not in (["halt_ok"], []):
                errors.append(f"{case}: {backend} verdict={agg[backend]['verdicts']}")
        if cyc["cpp"] is not None and cyc["verilator"] is not None and cyc["cpp"] != cyc["verilator"]:
            errors.append(f"{case}: pyc cpp/verilator cycles differ ({cyc['cpp']} vs {cyc['verilator']})")
        table.append({"case": case, "agg": agg, "ratios": ratios, "cycle_delta": delta})
    return table, errors


def render(table, errors):
    lines = []
    lines.append("| case | status (cpp/vl/chisel) | cycles cpp | cycles vl | cycles chisel | cyc/s cpp | cyc/s vl | cyc/s chisel | vl/chisel | cpp/vl | cpp/chisel | Δcycles (chisel-vl) |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for row in table:
        agg = row["agg"]
        r = row["ratios"]
        lines.append(
            "| {case} | {st} | {c1} | {c2} | {c3} | {p1} | {p2} | {p3} | {r1} | {r2} | {r3} | {d} |".format(
                case=row["case"],
                st="/".join(agg[b]["status"] for b in BACKENDS),
                c1=fmt(agg["cpp"]["cycles"]), c2=fmt(agg["verilator"]["cycles"]),
                c3=fmt(agg["verilator_chisel"]["cycles"]),
                p1=fmt(agg["cpp"]["cps"]), p2=fmt(agg["verilator"]["cps"]),
                p3=fmt(agg["verilator_chisel"]["cps"]),
                r1=fmt(r["vl_over_chisel"], 3), r2=fmt(r["cpp_over_vl"], 3),
                r3=fmt(r["cpp_over_chisel"], 3),
                d=fmt(row["cycle_delta"]),
            )
        )
    lines.append("")
    gm = {key: geomean([row["ratios"][key] for row in table]) for key in
          ("vl_over_chisel", "cpp_over_vl", "cpp_over_chisel")}
    lines.append("geomean: pyc_verilator/chisel_verilator={}  pyc_cpp/pyc_verilator={}  pyc_cpp/chisel_verilator={}".format(
        fmt(gm["vl_over_chisel"], 3), fmt(gm["cpp_over_vl"], 3), fmt(gm["cpp_over_chisel"], 3)))
    lines.append("")
    if errors:
        lines.append("checks: " + "; ".join(errors))
    else:
        lines.append("checks: all backends pass with halt_ok; pyc cpp/verilator cycles match")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("jsonl")
    parser.add_argument("--markdown", default="")
    args = parser.parse_args()
    rows = []
    with open(args.jsonl, encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                rows.append(json.loads(line))
    table, errors = summarize(rows)
    text = render(table, errors)
    print(text)
    if args.markdown:
        with open(args.markdown, "w", encoding="utf-8") as stream:
            stream.write(text + "\n")


if __name__ == "__main__":
    main()
