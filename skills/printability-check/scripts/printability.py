#!/usr/bin/env python3
"""Printability checks for an STL mesh (FDM by default).

  printability.py part.stl [--bed 220x220x250] [--overhang 45] [--min-wall 0.8] [--units mm|in|m] [--json out.json]
                       [--orient [--load 0,0,1]]    compare ways to lay the part down

Checks: watertight (every edge shared by exactly two faces), consistent normals, positive volume,
fits the bed, overhang area that needs support, thin walls (ray test along face normals),
very small triangles, and floating parts (several disconnected shells).
Exit codes: 0 no FAIL, 1 a FAIL, 2 unreadable file. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

Vec = tuple[float, float, float]


def read_stl(path: Path) -> list[tuple[Vec, Vec, Vec]]:
    data = path.read_bytes()
    if len(data) < 84:
        raise ValueError("file too small for STL")
    count = struct.unpack_from("<I", data, 80)[0]
    if 84 + count * 50 == len(data):                       # binary
        tris = []
        for i in range(count):
            off = 84 + i * 50 + 12
            v = struct.unpack_from("<9f", data, off)
            tris.append(((v[0], v[1], v[2]), (v[3], v[4], v[5]), (v[6], v[7], v[8])))
        return tris
    text = data.decode("utf-8", errors="replace")
    if "facet" not in text:
        raise ValueError("not an STL file (no binary size match, no ASCII facets)")
    verts = []
    for line in text.splitlines():
        parts = line.split()
        if parts[:1] == ["vertex"] and len(parts) >= 4:
            verts.append((float(parts[1]), float(parts[2]), float(parts[3])))
    if len(verts) % 3:
        raise ValueError("ASCII STL vertex count is not a multiple of 3")
    return [tuple(verts[i:i + 3]) for i in range(0, len(verts), 3)]


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def norm(a): return math.sqrt(dot(a, a))


def key(v: Vec, q: float) -> tuple[int, int, int]:
    return (round(v[0] / q), round(v[1] / q), round(v[2] / q))


def ray_triangle(orig, d, tri, eps=1e-9):
    """Moller-Trumbore: distance along d to the triangle, or None."""
    v0, v1, v2 = tri
    e1, e2 = sub(v1, v0), sub(v2, v0)
    p = cross(d, e2)
    det = dot(e1, p)
    if abs(det) < eps:
        return None
    inv = 1 / det
    s = sub(orig, v0)
    u = dot(s, p) * inv
    if u < 0 or u > 1:
        return None
    q = cross(s, e1)
    v = dot(d, q) * inv
    if v < 0 or u + v > 1:
        return None
    t = dot(e2, q) * inv
    return t if t > eps else None


def analyse(tris, bed=(220.0, 220.0, 250.0), overhang_deg=45.0, min_wall=0.8, scale=1.0, wall_samples=400):
    tris = [tuple(tuple(c * scale for c in v) for v in t) for t in tris]
    out = []

    def add(status, cid, msg):
        out.append({"status": status, "id": cid, "message": msg})

    if not tris:
        add("FAIL", "empty", "no triangles")
        return out, {}
    xs = [v[0] for t in tris for v in t]; ys = [v[1] for t in tris for v in t]; zs = [v[2] for t in tris for v in t]
    size = (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))
    diag = norm(size) or 1.0
    q = diag * 1e-7
    # --- topology
    vid: dict = {}
    faces = []
    degenerate = 0
    for t in tris:
        ids = tuple(vid.setdefault(key(v, q), len(vid)) for v in t)
        if len(set(ids)) < 3 or norm(cross(sub(t[1], t[0]), sub(t[2], t[0]))) < (diag * 1e-9) ** 2:
            degenerate += 1
            continue
        faces.append((ids, t))
    edges = Counter()
    directed = Counter()
    for ids, _ in faces:
        for a, b in ((ids[0], ids[1]), (ids[1], ids[2]), (ids[2], ids[0])):
            edges[frozenset((a, b))] += 1
            directed[(a, b)] += 1
    open_e = sum(1 for c in edges.values() if c == 1)
    nonman = sum(1 for c in edges.values() if c > 2)
    flipped = sum(1 for c in directed.values() if c > 1)     # two faces walk one edge the same way
    if open_e or nonman:
        add("FAIL", "watertight", f"{open_e} open edge(s), {nonman} non-manifold edge(s): the slicer may fill or skip regions")
    else:
        add("PASS", "watertight", f"closed mesh, {len(faces)} faces")
    if flipped:
        add("FAIL", "normals", f"{flipped} edge(s) where neighbouring faces point opposite ways (flipped normals)")
    if degenerate:
        add("WARN", "degenerate", f"{degenerate} zero-area triangle(s)")
    # --- shells
    parent = list(range(len(vid)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for ids, _ in faces:
        for j in (1, 2):
            ra, rb = find(ids[0]), find(ids[j])
            if ra != rb:
                parent[ra] = rb
    shells = len({find(ids[0]) for ids, _ in faces})
    # --- volume (signed, divergence theorem)
    vol = sum(dot(t[0], cross(t[1], t[2])) for _, t in faces) / 6.0
    if open_e or nonman:
        add("WARN", "volume", f"{abs(vol):.1f} mm3 is only an estimate: the mesh is not closed")
    elif vol < 0:
        add("FAIL", "volume", f"volume {vol:.1f} mm3 is negative: all normals point inwards")
    elif vol == 0:
        add("FAIL", "volume", "zero volume")
    else:
        add("PASS", "volume", f"{vol:.1f} mm3 ({vol / 1000:.2f} cm3)")
    # --- bed fit (any of the two flat rotations about Z)
    fits = (size[0] <= bed[0] and size[1] <= bed[1]) or (size[1] <= bed[0] and size[0] <= bed[1])
    add("PASS" if fits and size[2] <= bed[2] else "FAIL", "bed-fit",
        f"part {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm, bed {bed[0]:g} x {bed[1]:g} x {bed[2]:g} mm")
    if max(size) < 1.0:
        add("WARN", "units", f"largest size {max(size):.3f} mm: the file is probably in metres or inches (use --units)")
    # --- overhangs (faces pointing down steeper than the limit, not on the bed)
    zmin = min(zs)
    lim = math.cos(math.radians(90 - overhang_deg))       # normal.z below -lim needs support
    total = over = 0.0
    sign = 1 if vol >= 0 else -1
    for _, t in faces:
        n = cross(sub(t[1], t[0]), sub(t[2], t[0]))
        area = norm(n) / 2
        total += area
        nz = sign * n[2] / (2 * area) if area else 0
        on_bed = all(abs(v[2] - zmin) < 1e-6 * diag + 1e-9 for v in t)
        if nz < -lim and not on_bed:
            over += area
    frac = over / total if total else 0
    add("WARN" if frac > 0.02 else "PASS", "overhang",
        f"{over:.0f} mm2 ({frac:.1%} of the surface) faces down more than {overhang_deg:g} deg from vertical"
        + (": needs supports or a new orientation" if frac > 0.02 else ""))
    # --- thin walls: cast inward from sampled face centres
    thin = []
    step = max(1, len(faces) // wall_samples)
    tri_list = [t for _, t in faces]
    for _, t in faces[::step]:
        n = cross(sub(t[1], t[0]), sub(t[2], t[0]))
        ln = norm(n)
        if not ln:
            continue
        d = tuple(-sign * c / ln for c in n)
        c = tuple(sum(v[i] for v in t) / 3 for i in range(3))
        orig = tuple(c[i] + d[i] * 1e-6 * diag for i in range(3))
        hits = [h for tt in tri_list if tt is not t and (h := ray_triangle(orig, d, tt)) is not None]
        if hits:
            th = min(hits)
            if th < min_wall:
                thin.append(th)
    if thin:
        add("WARN", "thin-wall", f"{len(thin)} sampled spot(s) thinner than {min_wall:g} mm (thinnest {min(thin):.2f} mm)")
    else:
        add("PASS", "thin-wall", f"no sampled wall thinner than {min_wall:g} mm")
    if shells > 1:
        add("WARN", "shells", f"{shells} separate bodies: check none is floating or meant to be joined")
    stats = {"faces": len(faces), "volume_mm3": vol, "size_mm": size, "shells": shells, "overhang_fraction": frac}
    return out, stats


def orientations(tris, bed=(220.0, 220.0, 250.0), overhang_deg=45.0, load=None, scale=1.0):
    """The part resting on each of its 6 box sides and tilted 45 degrees onto each of the 12 box edges.

    `across` is how much of the pull goes straight across the layers: 0 along them (strong), 1 fully across (weak).
    """
    tris = [tuple(tuple(c * scale for c in v) for v in t) for t in tris]
    vol = sum(dot(t[0], cross(t[1], t[2])) for t in tris)
    faces = []
    for t in tris:
        n = cross(sub(t[1], t[0]), sub(t[2], t[0]))
        ln = norm(n)
        if ln:
            s = (1 if vol >= 0 else -1) / ln
            faces.append((t, (n[0] * s, n[1] * s, n[2] * s), ln / 2))
    if not faces:
        raise ValueError("no usable triangles")
    pts = {v for t, _, _ in faces for v in t}
    limit = math.cos(math.radians(90 - overhang_deg)) + 1e-4
    out = []
    for down in ((x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)):
        parts = [f"{'+' if c > 0 else '-'}{a}" for a, c in zip("XYZ", down) if c]
        if len(parts) not in (1, 2):
            continue
        ln = norm(down)
        d = tuple(c / ln for c in down)
        side = next(a for a in ((1, 0, 0), (0, 1, 0), (0, 0, 1)) if abs(dot(a, d)) < 1e-9)      # stays level
        other = cross(d, side)
        span = lambda a: max(dot(p, a) for p in pts) - min(dot(p, a) for p in pts)
        low, height, w, h = max(dot(p, d) for p in pts), span(d), span(side), span(other)
        flat = 1e-5 * max(height, 1e-9)
        over = foot = 0.0
        for t, n, area in faces:
            if all(low - dot(v, d) < flat for v in t):
                foot += area
            elif dot(n, d) > limit:
                over += area
        fits = height <= bed[2] and ((w <= bed[0] and h <= bed[1]) or (h <= bed[0] and w <= bed[1]))
        out.append({"down": " and ".join(parts), "tilted": len(parts) == 2, "overhang_mm2": over, "foot_mm2": foot, "height_mm": height, "fits": fits,
                    "across": None if load is None else abs(dot(load, d)) / norm(load)})
    return sorted(out, key=lambda r: (not r["fits"], round(r["across"] or 0, 2), round(r["overhang_mm2"]), -round(r["foot_mm2"]), r["height_mm"]))


def show_orientations(rows) -> None:
    print("side on the bed    needs support   on the bed   height   pull across layers")
    for r in rows:
        a = "" if r["across"] is None else f"{r['across']:.0%}" + (" weak" if r["across"] > 0.75 else "")
        print(f"{r['down']:<11}{'tilted' if r['tilted'] else 'flat':<7} {r['overhang_mm2']:>9.0f} mm2 {r['foot_mm2']:>8.0f} mm2 {r['height_mm']:>6.0f} mm   {a}" + ("" if r["fits"] else "  DOES NOT FIT"))
    if rows[0]["across"] is not None:
        print("The percentage is for stretching in the direction given. An arm that is bent stretches along its length: give that, not the direction of the push.")
    else:
        print("Give --load x,y,z (the direction in which the material is stretched; for a bent arm that is ALONG the arm, not the push) to compare strength too.")
    print("Tilted parts stand on an edge: they need support fins or supports, and a wide pad on the bed.")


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
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stl", type=Path)
    ap.add_argument("--bed", default="220x220x250")
    ap.add_argument("--overhang", type=float, default=45.0)
    ap.add_argument("--min-wall", type=float, default=0.8, help="mm; about two nozzle widths")
    ap.add_argument("--units", choices=["mm", "in", "m", "cm"], default="mm")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--orient", action="store_true", help="compare 18 ways to lay the part on the bed")
    ap.add_argument("--load", help="x,y,z direction in which the material is stretched (bent arm: along the arm); with --orient")
    a = ap.parse_args(join_negative(sys.argv[1:] if argv is None else argv, ("--load",)))
    try:
        tris = read_stl(a.stl)
        bed = tuple(float(x) for x in a.bed.lower().split("x"))
        if len(bed) != 3:
            raise ValueError("--bed is WxDxH in mm")
        load = None
        if a.load:
            load = tuple(float(x) for x in a.load.split(","))
            if len(load) != 3 or not all(map(math.isfinite, load)) or not any(load) or not a.orient:
                raise ValueError("--load is x,y,z, not all zero, and goes with --orient")
        rows = orientations(tris, bed, a.overhang, load, {"mm": 1.0, "cm": 10.0, "in": 25.4, "m": 1000.0}[a.units]) if a.orient else []
    except (OSError, ValueError, struct.error) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    scale = {"mm": 1.0, "cm": 10.0, "in": 25.4, "m": 1000.0}[a.units]
    res, stats = analyse(tris, bed, a.overhang, a.min_wall, scale)
    order = {"FAIL": 0, "WARN": 1, "PASS": 2}
    for r in sorted(res, key=lambda r: order[r["status"]]):
        print(f"{r['status']:<5} {r['id']:<11} {r['message']}")
    if rows:
        print()
        show_orientations(rows)
    if a.json:
        a.json.write_text(json.dumps({"results": res, "stats": stats, "orientations": rows}, indent=2), encoding="utf-8")
    return 1 if any(r["status"] == "FAIL" for r in res) else 0


if __name__ == "__main__":
    sys.exit(main())
