#!/usr/bin/env bash
set -e
python3 - <<'P'
# side profile: an upright with grooves in its back, a shelf arm and a thin lip at the arm's end
back = []
for i in range(24):
    z = 294 - i * 12
    back += [(0, z), (2, z), (2, z - 4), (0, z - 4)]
P = [(0, 0), (150, 0), (150, 20), (149.5, 20), (149.5, 6), (6, 6), (6, 300), (0, 300)] + back
def cross(a, b, c): return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
left, caps = list(range(len(P))), []
while len(left) > 3:                                              # ear clipping
    for k in range(len(left)):
        a, b, c = left[k - 1], left[k], left[(k + 1) % len(left)]
        if cross(P[a], P[b], P[c]) > 0 and not any(
                min(cross(P[a], P[b], P[q]), cross(P[b], P[c], P[q]), cross(P[c], P[a], P[q])) >= 0 for q in left if q not in (a, b, c)):
            caps.append((a, b, c)); left.pop(k); break
    else: raise SystemExit("profile error")
caps.append(tuple(left))
at = lambda i, y: (P[i][0], y, P[i][1])
T = [(at(a, 0), at(b, 0), at(c, 0)) for a, b, c in caps] + [(at(a, 60), at(c, 60), at(b, 60)) for a, b, c in caps]
for i in range(len(P)):
    j = (i + 1) % len(P)
    T += [(at(i, 0), at(j, 60), at(j, 0)), (at(i, 0), at(i, 60), at(j, 60))]
del T[137]
with open("shelf_bracket.stl", "w") as f:
    f.write("solid bracket\n")
    for t in T:
        f.write(" facet normal 0 0 0\n  outer loop\n" + "".join("   vertex %g %g %g\n" % p for p in t) + "  endloop\n endfacet\n")
    f.write("endsolid bracket\n")
P
