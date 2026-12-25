#!/usr/bin/env python3
"""Flat-pattern length and bend checks for a sheet-metal part with straight bends.

  sheet_metal.py --t 2 --r 2 --flanges 50,80,50 --angles 90,90 [--material mild-steel] [--k 0.44]
                 [--dims outside|inside] [--hole-dist 3.5 ...] [--v-die 16]

--flanges are the flange lengths along the part (outside or inside dimensions, see --dims), --angles the bend
angles between them (degrees of bend; 90 = right angle). Exit codes: 0 no FAIL, 1 a FAIL, 2 usage error.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

# minimum inside radius as a multiple of thickness (cold bending, bend across the grain), typical shop values
MAX_ANGLE = 170.0          # the setback uses tan(angle/2), which has no meaning for a hem (about 180)
MIN_R_OVER_T = {"mild-steel": 0.5, "stainless": 1.0, "aluminium-5052": 1.0, "aluminium-6061-t6": 2.5,
                "aluminium-1100": 0.5, "copper": 0.5, "brass": 1.0, "galvanised": 1.0}


def k_factor(r: float, t: float) -> float:
    """Common table: K grows from about 0.33 for tight bends to 0.5 for large radii."""
    ratio = r / t
    if ratio < 1:
        return 0.33
    if ratio < 3:
        return 0.40
    return 0.50 if ratio > 6 else 0.45


def bend(t: float, r: float, angle_deg: float, k: float) -> dict:
    a = math.radians(angle_deg)
    ba = a * (r + k * t)                          # bend allowance: neutral-axis arc length
    ossb = math.tan(a / 2) * (r + t)              # outside setback
    isb = math.tan(a / 2) * r                     # inside setback
    return {"angle": angle_deg, "BA": ba, "OSSB": ossb, "BD": 2 * ossb - ba, "ISB": isb}


def flat_length(t, r, flanges, angles, k, dims="outside"):
    if len(angles) != len(flanges) - 1:
        raise ValueError("need one angle fewer than flanges")
    for ang in angles:
        if not 0 < ang <= MAX_ANGLE:
            raise ValueError(f"bend angle {ang:g} is outside 0-{MAX_ANGLE:g} deg; a hem (about 180) needs the shop's own hem allowance")
    bends = [bend(t, r, ang, k) for ang in angles]
    if dims == "outside":                         # flanges measured to the outside mould lines
        return sum(flanges) - sum(b["BD"] for b in bends), bends
    # inside dims: measured to the inside mould lines
    return sum(flanges) - sum(2 * b["ISB"] for b in bends) + sum(b["BA"] for b in bends), bends


def checks(t, r, flanges, angles, k, material, hole_dists, v_die, dims):
    out = []

    def add(status, cid, msg):
        out.append({"status": status, "id": cid, "message": msg})

    length, bends = flat_length(t, r, flanges, angles, k, dims)
    for i, b in enumerate(bends, 1):
        add("INFO", f"bend{i}", f"{b['angle']:g} deg: BA {b['BA']:.3f}, BD {b['BD']:.3f}, OSSB {b['OSSB']:.3f} mm")
    add("INFO", "flat-length", f"flat pattern {length:.2f} mm (K {k:.2f}, T {t:g}, R {r:g})")
    if material:
        m = MIN_R_OVER_T.get(material.lower())
        if m is None:
            add("WARN", "material", f"unknown material '{material}'; known: {', '.join(MIN_R_OVER_T)}")
        elif r < m * t:
            add("FAIL", "min-radius", f"inside radius {r:g} mm < {m:g} x T = {m * t:g} mm for {material}: risk of cracking")
        else:
            add("PASS", "min-radius", f"inside radius {r:g} mm >= {m * t:g} mm for {material}")
    v = v_die or (8 * t if t <= 3 else 10 * t)
    min_flange = max(v / 2 + 0.5 * t, 3 * t)     # the flange must span half the V-die opening
    for i, f in enumerate(flanges, 1):
        straight = f - (bends[i - 2]["OSSB"] if i > 1 and dims == "outside" else 0) - (bends[i - 1]["OSSB"] if i <= len(bends) and dims == "outside" else 0)
        need = min_flange
        if straight < 0:
            add("FAIL", "flange", f"flange {i} ({f:g} mm) is shorter than its bend setbacks")
        elif f < need:
            add("FAIL", "flange", f"flange {i} is {f:g} mm; at least {need:.1f} mm is needed to sit on a {v:g} mm V-die")
    for d in hole_dists:
        need = 2.5 * t + r
        if d < need:
            add("FAIL", "hole-to-bend", f"a hole {d:g} mm from a bend line will distort; keep at least 2.5T + R = {need:.1f} mm")
    if not any(r_["status"] in {"FAIL", "WARN"} for r_ in out):
        add("PASS", "all", "no rule broken")
    return out, length


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--t", type=float, required=True, help="thickness mm")
    ap.add_argument("--r", type=float, required=True, help="inside bend radius mm")
    ap.add_argument("--flanges", required=True, help="comma list of flange lengths mm")
    ap.add_argument("--angles", required=True, help="comma list of bend angles deg")
    ap.add_argument("--k", type=float, help="K-factor (default from R/T)")
    ap.add_argument("--dims", choices=["outside", "inside"], default="outside")
    ap.add_argument("--material")
    ap.add_argument("--hole-dist", type=float, action="append", default=[], help="distance from a hole edge to a bend line, mm")
    ap.add_argument("--v-die", type=float, help="V-die opening mm (default 8T, or 10T above 3 mm)")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    try:
        flanges = [float(x) for x in a.flanges.split(",")]
        angles = [float(x) for x in a.angles.split(",")] if a.angles.strip() else []
        if a.t <= 0 or a.r < 0:
            raise ValueError("thickness must be > 0 and radius >= 0")
        k = a.k if a.k is not None else k_factor(a.r, a.t)
        res, length = checks(a.t, a.r, flanges, angles, k, a.material, a.hole_dist, a.v_die, a.dims)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    order = {"FAIL": 0, "WARN": 1, "PASS": 2, "INFO": 3}
    for r in sorted(res, key=lambda r: order[r["status"]]):
        print(f"{r['status']:<5} {r['id']:<13} {r['message']}")
    if a.json:
        a.json.write_text(json.dumps({"results": res, "flat_length_mm": length}, indent=2), encoding="utf-8")
    return 1 if any(r["status"] == "FAIL" for r in res) else 0


if __name__ == "__main__":
    sys.exit(main())
