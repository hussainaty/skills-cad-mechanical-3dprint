---
name: bolted-joint
description: Checks a bolted joint before it is built - the preload a tightening torque really gives (from friction, not a guessed 0.2), over-tightening with wrench scatter, whether the joint opens or slips, shear and tension together, the worst bolt of an off-centre load, thread length in soft material, edge distance and spacing - each as PASS, WARN or FAIL. Use when choosing a bolt size, torque, thread depth or bolt pattern, when a bracket is loaded off-centre, or when a bolt loosened, broke or stripped. Preliminary; not for joints that carry people without an engineer.
metadata:
  short-description: Bolt torque, strength, thread length and pattern check
---

# Bolted joint

Formulas follow NASA RP-1228, *Fastener Design Manual* (R. T. Barrett, 1990, public use permitted). Standard library only.
Say first in plain words what the part is. This skill does not serve weapons or parts of weapons.

## Run

```
python scripts/bolt_check.py shear-group --bolts "0,0 80,0 0,80 80,80" --load=0,-6 --at 240,40
python scripts/bolt_check.py bracket --rows "40x2 120x2" --moment 1.2
python scripts/bolt_check.py joint --d 8 --pitch 1.25 --proof 580 --tensile 800 --torque 18 --mu 0.12 --shear 6.45 --slip-mu 0.2 --engage 12 --hole-shear 180 --edge 16
```

1. Several bolts: find the worst bolt with `shear-group` (load in the plane of the plate) or `bracket` (load that pulls the
   plate off; rows are measured from the edge it heels about). Bolts are taken as equal and the plate as rigid.
2. Put that bolt's load, without a safety factor, into `joint`; `--sf` (1.5) is applied to it.
3. Read the FAIL lines, change one thing, run again.

**Units:** mm, N m, kN, kN m, MPa. **Exit codes:** 0 no FAIL, 1 a FAIL, 2 usage error. `--json out.json` goes before the command.

## Inputs that decide the answer

- **Strength:** take `--proof` and `--tensile` from the bolt's standard or data sheet for that class and size, or ask. Do not recall them.
- **Friction:** `--mu` gives K from the thread shape (0.10 gives about 0.13, 0.15 about 0.19, 0.20 about 0.25). An oiled bolt tightened to
  a "dry" torque is over-tightened. Use `--K` only when the maker states it.
- **Scatter:** `--scatter 25` for a torque wrench, about 35 by feel, 15 for turn of the nut. The highest preload must stay under
  the proof load and the lowest must still hold the joint closed; one nominal number proves neither.
- **`--share`:** the part of an outside pull that reaches the bolt. Left out, each check uses its own worst case. Give it only with a stiffness calculation.
- **`--slip-mu`:** the friction between the plates. A slip WARN means the bolts carry the shear, so check them for it.
- **Threads in soft material:** the pull-out load uses a third of the thread cylinder, not half, because real threads do not fit perfectly.
  This is cautious: a detailed thread-area calculation can allow more than twice as much. Treat a FAIL here as "use a longer thread
  or do that calculation", and tell the user which rule was used. The preload formula takes head friction at 0.625 d; for a hex head other accepted
  formulas give up to about 10 % less.
  `thread-length` says how deep the hole must be for the bolt to break first.

Not covered: fatigue life, temperature, gasket sealing, prying, corrosion, vibration loosening, unequal bolts.
End with the engineer sentence the script prints.

## Measured

- **Unit tests** (`tests/`, 16): NASA's table of torque coefficients, metric stress areas, pull-out by hand, bolt groups in balance, over-tightening, opening, slip,
  combined load, edge distance, awkward input.
- **Lift** (`evals/bracket`, 2026-12-26, haiku, 6 runs per arm): **no difference in the answers**: 6 of 6 right both ways, faster with the skill (median 50 s against 80 s).
  Whether the threads strip first was not scored, because accepted methods disagree on it.
