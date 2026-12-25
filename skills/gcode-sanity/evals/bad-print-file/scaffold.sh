#!/usr/bin/env bash
set -e
python3 - <<'P'
o = ["; sliced", "M140 S60", "M104 T0 S210", "M104 T1 S210", "G28", "M109 T0 S210", "G92 E0", "T0", "G1 Z0.2 F3000"]
e = 0
for z in range(60):
    o.append(f"G1 Z{0.2 + z * 0.2:.1f} F3000")
    if z == 41: o.append("M104 T0 S0")
    if z == 45: o.append("M104 T0 S210")
    for x, y in ((40, 40), (180, 40), (180, 180), (40, 180), (40, 40)):
        e += 4
        o.append(f"G1 X{x} Y{231.5 if (z == 23 and x == 180 and y == 180) else y} E{e:.1f} F1800")
o += ["M104 T0 S0", "M104 T1 S0", "M140 S0", "M84"]
open("part.gcode", "w").write("\n".join(o) + "\n")
P
