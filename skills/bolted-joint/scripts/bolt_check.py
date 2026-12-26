#!/usr/bin/env python3
"""Preliminary checks for a bolted joint, after NASA RP-1228 (Fastener Design Manual, R. T. Barrett, 1990).

  joint --d 10 --pitch 1.5 --proof 580 --tensile 800  --torque 45 --mu 0.12 | --K 0.2 | --preload 20
        [--scatter 25] [--tension 5] [--shear 3] [--share 0.25] [--sf 1.5] [--slip-mu 0.2]
        [--engage 15 --hole-shear 180] [--edge 20] [--spacing 40] [--plate 6 --plate-tensile 400]
  shear-group --bolts "0,0 80,0 0,80 80,80" --load 0,-10 --at 200,40
  bracket --rows "40x2 120x2" --moment 1.2 [--tension 4]

Units: mm, N m (torque), kN, kN m (bracket moment), MPa. Loads in `joint` are for ONE bolt.
Exit codes: 0 no FAIL, 1 a FAIL, 2 usage error. Standard library only. An engineer must check anything that
carries people or can hurt someone.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path


def torque_coefficient(d: float, pitch: float, mu: float, mu_head: float) -> float:
    """K in T = K F d. The thread angle is the 30 degree half-angle of metric and unified threads."""
    dm = d - 0.6495 * pitch
    lead, sec = pitch / (math.pi * dm), 1 / math.cos(math.radians(30))
    return dm / (2 * d) * (lead + mu * sec) / (1 - mu * lead * sec) + 0.625 * mu_head


def stress_area(d: float, pitch: float) -> float:
    return math.pi / 4 * (d - 0.9382 * pitch) ** 2


def pullout(d: float, pitch: float, shear_mpa: float, length: float) -> float:
    """Load in N that strips the threads of a tapped hole: a third of the cylinder, not half, for imperfect fit."""
    return math.pi * (d - 0.6495 * pitch) * shear_mpa * length / 3


def shear_group(bolts, load, at):
    """Force on each bolt: the direct share plus the share of the moment about the centroid (equal bolts)."""
    n = len(bolts)
    cx, cy = sum(x for x, _ in bolts) / n, sum(y for _, y in bolts) / n
    m = (at[0] - cx) * load[1] - (at[1] - cy) * load[0]
    j = sum((x - cx) ** 2 + (y - cy) ** 2 for x, y in bolts)
    if j == 0 and abs(m) > 1e-9:
        raise ValueError("all bolts are at one point, so they cannot carry the moment")
    out = []
    for x, y in bolts:
        fx = load[0] / n - (m * (y - cy) / j if j else 0)
        fy = load[1] / n + (m * (x - cx) / j if j else 0)
        out.append(math.hypot(fx, fy))
    return out, m


def bracket(rows, moment_knm: float, tension: float):
    """Tension per bolt when the plate heels about the line rows are measured from (mm)."""
    s = sum(n * r * r for r, n in rows)
    if s == 0:
        raise ValueError("at least one row must be away from the heel line")
    n = sum(k for _, k in rows)
    return [tension / n + moment_knm * 1000 * r / s for r, _ in rows]


def joint(a) -> list[tuple[str, str, str]]:
    out = []

    def add(ok, name, text, bad="FAIL"):
        out.append(("PASS" if ok else bad, name, text))
    area = stress_area(a.d, a.pitch)
    proof, ult = area * a.proof / 1000, area * a.tensile / 1000
    if a.preload is not None:
        f = a.preload
        out.append(("INFO", "preload", f"{f:.1f} kN given"))
    else:
        k = a.K if a.K is not None else torque_coefficient(a.d, a.pitch, a.mu, a.mu if a.mu_head is None else a.mu_head)
        f = a.torque / (k * a.d)
        out.append(("INFO", "preload", f"{f:.1f} kN from {a.torque:g} N m with K = {k:.3f}"))
    low, high = f * (1 - a.scatter / 100), f * (1 + a.scatter / 100)
    out.append(("INFO", "scatter", f"{low:.1f} to {high:.1f} kN at +/-{a.scatter:g} %; stress area {area:.1f} mm2, proof load {proof:.1f} kN"))
    fe, fs = a.tension * a.sf, a.shear * a.sf
    # without a known stiffness share each check takes its own worst case: the bolt gets all of the load, or the clamp loses all of it
    to_bolt, off_clamp = (1.0, 1.0) if a.share is None else (a.share, 1 - a.share)
    add(high <= proof, "tightening", f"highest preload {high:.1f} of {proof:.1f} kN proof load ({high / proof:.2f})")
    if fe:
        top = max(high + to_bolt * fe, fe)            # once the joint opens the bolt carries the whole load
        add(top <= proof, "bolt-tension", f"{top:.1f} of {proof:.1f} kN proof load ({top / proof:.2f})")
        add(low > off_clamp * fe, "separation", f"lowest preload {low:.1f} kN against {off_clamp * fe:.1f} kN taken off the clamp")
    clamp = max(low - off_clamp * fe, 0)
    if fs:
        if a.slip_mu is not None:
            add(a.slip_mu * clamp >= fs, "slip", f"friction holds {a.slip_mu * clamp:.1f} of {fs:.1f} kN shear; if it slips the bolt carries the shear", "WARN")
        rs = fs / (0.6 * ult)
        rt = max(high + to_bolt * fe, fe) / ult
        add(rs ** 3 + rt ** 2 <= 1, "shear-and-tension", f"Rs^3 + Rt^2 = {rs ** 3 + rt ** 2:.2f} (Rs {rs:.2f}, Rt {rt:.2f} with the preload; Rs + Rt = {rs + rt:.2f} is the cautious form)")
        if a.plate:
            limit = 1.5 * a.plate_tensile * a.d * a.plate / 1000
            add(fs <= limit, "bearing", f"{fs:.1f} of {limit:.1f} kN on the plate")
    if a.engage:
        p = pullout(a.d, a.pitch, a.hole_shear, a.engage) / 1000
        need = a.engage * ult / p
        top = max(high + to_bolt * fe, fe)
        add(p >= top, "thread-pullout", f"threads hold {p:.1f} kN by the cautious one-third rule, the bolt pulls {top:.1f} kN")
        add(p >= ult, "thread-length", f"{a.engage:g} mm of thread; {need:.1f} mm needed for the bolt to break before the threads strip", "WARN")
    if a.edge:
        e = a.edge / a.d
        out.append(("FAIL" if e < 1.5 else "WARN" if e < 2 else "PASS", "edge", f"{e:.2f} d to the edge (2 d usual, 1.5 d least)"))
    if a.spacing:
        add(a.spacing >= 4 * a.d, "spacing", f"{a.spacing / a.d:.2f} d between bolts (4 d usual)", "WARN")
    return out


def pair(text: str) -> tuple[float, float]:
    x, y = (number(v) for v in text.split(","))
    return x, y


def number(text: str) -> float:
    v = float(text)
    if not math.isfinite(v):
        raise ValueError(f"{text!r} is not an ordinary number")
    return v


def positive(text: str) -> float:
    v = float(text)
    if not (0 < v < math.inf):
        raise argparse.ArgumentTypeError("must be above 0")
    return v


def not_negative(text: str) -> float:
    v = float(text)
    if not (0 <= v < math.inf):
        raise argparse.ArgumentTypeError("must be 0 or more")
    return v


def join_negative(argv: list[str], names: tuple[str, ...]) -> list[str]:
    """`--load -1,0,0` looks like an option to argparse; make it `--load=-1,0,0`."""
    out: list[str] = []
    for a in argv:
        if out and out[-1] in names and a.startswith("-") and "," in a:
            out[-1] += "=" + a
        else:
            out.append(a)
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--json", type=Path)
    sub = p.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("joint")
    for n in ("d", "pitch", "proof", "tensile"):
        j.add_argument(f"--{n}", type=positive, required=True)
    g = j.add_mutually_exclusive_group(required=True)
    g.add_argument("--torque", type=positive)
    g.add_argument("--preload", type=positive)
    j.add_argument("--K", type=positive)
    j.add_argument("--mu", type=positive)
    j.add_argument("--mu-head", type=positive)
    j.add_argument("--scatter", type=not_negative, default=25)
    j.add_argument("--tension", type=not_negative, default=0)
    j.add_argument("--shear", type=not_negative, default=0)
    j.add_argument("--share", type=not_negative)
    j.add_argument("--sf", type=positive, default=1.5)
    j.add_argument("--slip-mu", type=positive)
    for n in ("engage", "hole-shear", "edge", "spacing", "plate", "plate-tensile"):
        j.add_argument(f"--{n}", type=positive)
    s = sub.add_parser("shear-group")
    s.add_argument("--bolts", required=True)
    s.add_argument("--load", required=True, type=pair)
    s.add_argument("--at", required=True, type=pair)
    b = sub.add_parser("bracket")
    b.add_argument("--rows", required=True, help='distance from the heel line x number of bolts, "40x2 120x2"')
    b.add_argument("--moment", type=positive, required=True)
    b.add_argument("--tension", type=not_negative, default=0)
    a = p.parse_args(join_negative(sys.argv[1:] if argv is None else argv, ("--load", "--at")))
    try:
        if a.cmd == "joint":
            if a.torque is not None and (a.K is None) == (a.mu is None):
                raise ValueError("--torque needs either --mu or --K")
            if a.share is not None and a.share > 1:
                raise ValueError("--share is the part of the outside load that reaches the bolt, 0 to 1")
            if a.torque is None and not (a.K is None and a.mu is None):
                raise ValueError("--K and --mu belong to --torque; a given --preload does not use them")
            if a.scatter >= 100 or a.pitch >= a.d or a.proof > a.tensile:
                raise ValueError("check --scatter (below 100), --pitch (below d) and --proof (not above --tensile)")
            if (a.engage is None) != (a.hole_shear is None) or (a.plate is None) != (a.plate_tensile is None):
                raise ValueError("--engage goes with --hole-shear, --plate goes with --plate-tensile")
            rows = joint(a)
        elif a.cmd == "shear-group":
            bolts = [pair(t) for t in a.bolts.split()]
            if not bolts:
                raise ValueError("no bolts")
            f, m = shear_group(bolts, a.load, a.at)
            rows = [("INFO", f"bolt {i + 1}", f"{v:.2f} kN at {bolts[i][0]:g},{bolts[i][1]:g}") for i, v in enumerate(f)]
            rows.append(("INFO", "highest", f"{max(f):.2f} kN; moment about the centroid {m / 1000:.3f} kN m. Put it in `joint --shear`"))
        else:
            r = [(number(d), int(n)) for d, n in (t.split("x") for t in a.rows.split())]
            if any(d < 0 or n < 1 for d, n in r):
                raise ValueError("--rows needs distances of 0 or more and at least one bolt in each row")
            t = bracket(r, a.moment, a.tension)
            rows = [("INFO", f"row {d:g} mm", f"{v:.2f} kN per bolt") for (d, _), v in zip(r, t)]
            rows.append(("INFO", "highest", f"{max(t):.2f} kN. Put it in `joint --tension`"))
    except ValueError as e:
        print(f"usage error: {e}", file=sys.stderr)
        return 2
    for st, name, text in rows:
        print(f"{st:4} {name:18} {text}")
    if a.json:
        try:
            a.json.write_text(json.dumps([dict(zip(("status", "check", "detail"), r)) for r in rows], indent=1), encoding="utf-8")
        except OSError as e:
            print(f"usage error: {e}", file=sys.stderr)
            return 2
    print("Preliminary check. An engineer must verify a joint that carries people or can hurt someone.")
    return int(any(r[0] == "FAIL" for r in rows))


if __name__ == "__main__":
    sys.exit(main())
