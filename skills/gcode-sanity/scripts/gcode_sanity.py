#!/usr/bin/env python3
"""Sanity checks on FDM G-code before it is sent to a printer (Marlin / Klipper / RepRap dialect).

  gcode_sanity.py print.gcode [--bed 220x220x250] [--material PLA] [--nozzle 0.4] [--max-hotend 280]
                  [--travel XMIN,YMIN,XMAX,YMAX] [--json out.json]

Exit codes: 0 no FAIL, 1 a FAIL, 2 unreadable file. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

MATERIALS = {   # hotend min, max; bed min, max (deg C)
    "PLA": (185, 235, 0, 70), "PETG": (215, 260, 60, 90), "ABS": (225, 265, 90, 115), "ASA": (230, 270, 90, 115),
    "TPU": (200, 245, 0, 60), "NYLON": (240, 290, 60, 100), "PC": (260, 300, 100, 120),
}
MACRO = re.compile(r"([A-Za-z_]{2,}\w*)(.*)")                       # Klipper: START_PRINT BED_TEMP=60
START_MACRO = re.compile(r"_*(START_?PRINT\w*|PRINT_?START\w*|START|START_GCODE|MACHINE_START)", re.I)
END_MACRO = re.compile(r"_*(END_?PRINT\w*|PRINT_?END\w*|END|END_GCODE|MACHINE_END|TURN_OFF_HEATERS)", re.I)
PURGE_REACH = 10.0       # mm past the bed edge that start code may use for a purge line
WORD = re.compile(r"([A-Za-z])\s*([-+]?(?:\d+\.?\d*|\.\d+))")


def parse(text: str):
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        m = MACRO.fullmatch(line)
        if m:
            yield no, "MACRO " + m.group(1), {k.upper(): float(v) for k, v in re.findall(r"(\w+)\s*=\s*(-?\d+(?:\.\d+)?)(?![\w.])", m.group(2))}
            continue
        words = WORD.findall(line)
        if not words:
            continue
        code = words[0][0].upper() + str(int(float(words[0][1]))) if words[0][0].upper() in "GMT" else ""
        args = {k.upper(): float(v) for k, v in words[1:]}
        yield no, code, args


def macro_temps(a: dict):
    """(hotend, bed) temperatures given to a start macro, None when not given. INITIAL_EXTRUDER=0 and NOZZLE_DIAMETER=0.4 are not temperatures."""
    names = [k for k in a if not re.search(r"BED|CHAMBER|PREHEAT|SOAK|STANDBY|IDLE", k)]
    hot = next((a[k] for rx, low in ((r"(EXTRUDER|HOTEND|NOZZLE|TOOL).*TEMP|TEMP.*(EXTRUDER|HOTEND|NOZZLE|TOOL)", 0), (r"^(EXTRUDER|HOTEND|NOZZLE)\d*$", 50),
                                     (r"TEMP", 50)) for k in names if re.search(rx, k) and a[k] >= low), None)
    bed = next((a[k] for rx in (r"BED.*TEMP|TEMP.*BED", r"^BED$") for k in a if re.search(rx, k)), None)
    return hot, bed


def check(text: str, bed=(220.0, 220.0, 250.0), material="PLA", nozzle=0.4, max_hotend=280.0, travel=None):
    out = []

    def add(status, cid, msg, line=None):
        out.append({"status": status, "id": cid, "message": msg, "line": line})

    tmin, tmax, bmin, bmax = MATERIALS.get(material.upper(), (170, max_hotend, 0, 120))
    pos = {"X": 0.0, "Y": 0.0, "Z": 0.0, "E": 0.0}
    absolute, e_absolute = True, True
    homed = False
    xmin, ymin, xmax, ymax = travel or (-1, -1, bed[0] + 1, bed[1] + 1)
    commands = list(parse(text))
    # one target per tool only when the file heats two or more; else (filament changers) all tools share one nozzle
    heated, active = set(), 0
    if any(code in {"M104", "M109"} and "T" in a for _, code, a in commands):
        for _, code, a in commands:
            if re.fullmatch(r"T\d+", code):
                active = int(code[1:])
            elif code in {"M104", "M109"}:
                heated.add(int(a.get("T", active)))        # without a T word the command is for the active tool
    per_tool = len(heated) > 1
    extruding: dict = {}                   # tool -> first line where it extrudes
    tool = 0
    targets: dict = {}                     # tool -> (line, target); target None = set by a macro, unknown
    start_macro = None
    macro_hot = None
    purge = 0
    purge_edges, purge_heights = set(), set()
    first_purge = None
    printing = False                       # True once something was extruded over the bed
    hotend_targets, bed_targets = [], []
    feed = 1500.0
    first_extrude_z = None
    out_of_bed = cold = 0
    first_cold = first_oob = first_unhomed = None
    filament = time_s = 0.0
    max_retract = 0.0
    max_print_feed = 0.0
    layers = set()
    unhomed_moves = 0
    last_bed_cmd = None
    for no, code, a in commands:
        if code.startswith("MACRO "):
            name = code[6:]
            if START_MACRO.fullmatch(name) and first_extrude_z is None:
                first_macro, start_macro, homed = not start_macro, start_macro or (no, name), True
                hot, bed_arg = macro_temps(a)
                if hot is not None or first_macro and not any(t for _, t in targets.values()):
                    targets, macro_hot = {None: (no, hot)}, hot             # it replaces an earlier M104 S0
                if hot is not None:
                    hotend_targets.append((no, hot))
                if bed_arg is not None:
                    bed_targets.append((no, bed_arg)); last_bed_cmd = (no, bed_arg)
            elif END_MACRO.fullmatch(name):
                targets = {k: (no, 0.0) for k in targets}
                last_bed_cmd = (no, 0.0)
            continue
        if re.fullmatch(r"T\d+", code):
            tool = int(code[1:]); continue
        if code == "G28":
            homed = True
            for ax in "XYZ":
                if not a or ax in a:
                    pos[ax] = 0.0
            continue
        if code == "G90":
            absolute = True; e_absolute = True; continue
        if code == "G91":
            absolute = False; e_absolute = False; continue
        if code == "M82":
            e_absolute = True; continue
        if code == "M83":
            e_absolute = False; continue
        if code == "G92":
            for ax in a:
                if ax in pos:
                    pos[ax] = a[ax]
            continue
        if code in {"M104", "M109"} and ("S" in a or "R" in a):
            t = a.get("S", a.get("R"))
            targets[int(a.get("T", tool)) if per_tool else 0] = (no, t); hotend_targets.append((no, t)); continue
        if code in {"M140", "M190"} and ("S" in a or "R" in a):
            bed_t = a.get("S", a.get("R")); bed_targets.append((no, bed_t)); last_bed_cmd = (no, bed_t); continue
        if code not in {"G0", "G1", "G2", "G3"}:
            continue
        if "F" in a:
            feed = a["F"]
        new = dict(pos)
        for ax in "XYZ":
            if ax in a:
                new[ax] = a[ax] if absolute else pos[ax] + a[ax]
        de = 0.0
        if "E" in a:
            de = a["E"] - pos["E"] if e_absolute else a["E"]
            new["E"] = a["E"] if e_absolute else pos["E"] + a["E"]
        moved = any(ax in a for ax in "XYZ")
        if moved and not homed:
            unhomed_moves += 1
            first_unhomed = first_unhomed or no
        dist = math.dist((pos["X"], pos["Y"], pos["Z"]), (new["X"], new["Y"], new["Z"]))
        if feed > 0:
            time_s += (dist if dist else abs(de)) / (feed / 60)
        filament += de                     # net: a retraction and its un-retract cancel
        if de > 0:
            extruding.setdefault(tool, no)
            _, hotend = targets.get(tool if per_tool else 0, targets.get(None, (0, 0.0)))
            if hotend is not None and hotend < tmin - 15:
                cold += 1
                first_cold = first_cold or no
            if dist > 0:
                max_print_feed = max(max_print_feed, feed)
                layers.add(round(new["Z"], 3))
                if first_extrude_z is None:
                    first_extrude_z = new["Z"]
        elif de < 0 and not moved:
            max_retract = max(max_retract, -de)
        over = max(xmin - new["X"], ymin - new["Y"], new["X"] - xmax, new["Y"] - ymax)      # mm past the X/Y limits
        if moved and (over > 0 or new["Z"] > bed[2] or new["Z"] < -0.05):
            if not travel and not printing and over <= PURGE_REACH - 1 and -0.05 <= new["Z"] <= bed[2]:
                purge += 1
                first_purge = first_purge or no
                if de > 0 and dist > 0:
                    purge_heights.add(round(new["Z"], 3))
                    purge_edges |= {e for e, past in (("x-", xmin - new["X"]), ("x+", new["X"] - xmax), ("y-", ymin - new["Y"]), ("y+", new["Y"] - ymax)) if past > 0}
            else:
                out_of_bed += 1
                first_oob = first_oob or no
        elif de > 0 and dist > 0 and all(0 <= p[ax] <= size for p in (pos, new) for ax, size in (("X", bed[0]), ("Y", bed[1]))):
            printing = True
        pos = new

    # a purge stays past one side and near one height; past opposite sides or over several layers it is a model that does not fit
    if {"x-", "x+"} <= purge_edges or {"y-", "y+"} <= purge_edges or len(purge_heights) > 2:
        out_of_bed, first_oob, purge = out_of_bed + purge, first_purge, 0
    if start_macro:
        known = macro_hot is not None or any(t for _, t in hotend_targets)
        add("WARN", "start-macro", f"{start_macro[1]} homes the printer{'' if known else ' and heats it'}: that is in the printer's own "
            "config and was not checked here", start_macro[0])
    if purge:
        add("WARN", "purge-off-bed", f"{purge} move(s) up to {PURGE_REACH:g} mm past the bed edge before printing starts: normal for a purge "
            "line if the printer can reach there; give --travel to check against its real limits", first_purge)
    if unhomed_moves:
        add("FAIL", "homing", f"{unhomed_moves} move(s) before any G28 home", first_unhomed)
    if len(heated) == 1:
        for t, no in extruding.items():
            if t not in heated:
                add("WARN", "tool-not-heated", f"T{t} extrudes but only T{min(heated)} is heated: fine if they share one nozzle, "
                    "cold if this printer has separate hotends", no)
    if cold:
        add("FAIL", "cold-extrusion", f"{cold} extruding move(s) while the hotend target is below {tmin - 15:g} C", first_cold)
    for no, t in hotend_targets:
        if t > max_hotend:
            add("FAIL", "hotend-temp", f"hotend {t:g} C exceeds the printer limit {max_hotend:g} C", no)
        elif t and not tmin <= t <= tmax:
            add("WARN", "hotend-temp", f"hotend {t:g} C is outside {tmin}-{tmax} C for {material.upper()}", no)
    for no, t in bed_targets:
        if t > 130:
            add("FAIL", "bed-temp", f"bed {t:g} C is above 130 C", no)
        elif t and not bmin <= t <= bmax:
            add("WARN", "bed-temp", f"bed {t:g} C is outside {bmin}-{bmax} C for {material.upper()}", no)
    if out_of_bed:
        add("FAIL", "bounds", f"{out_of_bed} move(s) outside the {bed[0]:g} x {bed[1]:g} x {bed[2]:g} mm volume", first_oob)
    if first_extrude_z is None:
        add("FAIL", "no-extrusion", "the file never extrudes while moving")
    else:
        if not 0.05 <= first_extrude_z <= nozzle * 0.8:
            add("WARN", "first-layer", f"first layer at Z {first_extrude_z:g} mm; expected 0.05-{nozzle * 0.8:g} mm for a {nozzle:g} mm nozzle")
        else:
            add("PASS", "first-layer", f"first layer Z {first_extrude_z:g} mm")
    if max_retract > 8:
        add("WARN", "retraction", f"retraction up to {max_retract:g} mm (over 8 mm risks jams)")
    if max_print_feed > 30000:
        add("WARN", "speed", f"printing moves up to F{max_print_feed:g} ({max_print_feed / 60:.0f} mm/s)")
    if any(k is not None for k in targets):          # later commands replace what the start macro set
        targets.pop(None, None)
    for t, (no, value) in targets.items():
        if value != 0:
            which = f"hotend T{t}" if per_tool else "hotend"
            add("WARN", "heaters-off", f"the {which} is not turned off at the end (M104 S0)", no)
    if last_bed_cmd and last_bed_cmd[1] != 0:
        add("WARN", "heaters-off", "the bed is not turned off at the end (M140 S0)", last_bed_cmd[0])
    stats = {"filament_mm": round(filament, 1), "filament_g_pla_1.75": round(filament * math.pi * 0.875 ** 2 * 1.24e-3, 1),
             "estimated_minutes": round(time_s / 60, 1), "layers": len(layers)}
    add("INFO", "summary", f"{stats['layers']} layers, {stats['filament_mm'] / 1000:.2f} m filament "
                           f"(~{stats['filament_g_pla_1.75']} g PLA), about {stats['estimated_minutes']:.0f} min at commanded speeds")
    if not any(r["status"] in {"FAIL", "WARN"} for r in out):
        add("PASS", "all", "no problems found")
    return out, stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gcode", type=Path)
    ap.add_argument("--bed", default="220x220x250")
    ap.add_argument("--material", default="PLA")
    ap.add_argument("--nozzle", type=float, default=0.4)
    ap.add_argument("--max-hotend", type=float, default=280.0)
    ap.add_argument("--travel", help="real X/Y limits, e.g. --travel=-4,-4,250,214 (default: the bed)")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    try:
        text = a.gcode.read_text(encoding="utf-8", errors="replace")
        bed = tuple(float(x) for x in a.bed.lower().split("x"))
        if len(bed) != 3:
            raise ValueError("--bed is WxDxH in mm")
        travel = tuple(float(x) for x in a.travel.split(",")) if a.travel else None
        if travel and len(travel) != 4:
            raise ValueError("--travel is XMIN,YMIN,XMAX,YMAX in mm")
    except (OSError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    res, stats = check(text, bed, a.material, a.nozzle, a.max_hotend, travel)
    order = {"FAIL": 0, "WARN": 1, "PASS": 2, "INFO": 3}
    for r in sorted(res, key=lambda r: order[r["status"]]):
        where = f" (line {r['line']})" if r.get("line") else ""
        print(f"{r['status']:<5} {r['id']:<15} {r['message']}{where}")
    if a.json:
        a.json.write_text(json.dumps({"results": res, "stats": stats}, indent=2), encoding="utf-8")
    return 1 if any(r["status"] == "FAIL" for r in res) else 0


if __name__ == "__main__":
    sys.exit(main())
