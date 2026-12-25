---
name: sheet-metal-bend
description: Works out the flat-pattern (blank) length of a sheet-metal part with straight bends from thickness, inside radius, flange lengths and bend angles, using bend allowance, bend deduction and a K-factor, and checks shop rules - minimum bend radius for the material, flanges long enough for the press-brake V-die, holes far enough from a bend line and valid angles. Use when drawing a bracket, enclosure, channel or box for laser cutting and bending, when checking a flat pattern from CAD, or when quoting a sheet-metal part.
metadata:
  short-description: Flat-pattern length and bend rules for sheet metal
---

# Sheet-metal bend

The flat blank is shorter than the sum of the flanges because metal stretches round each bend. Getting
it wrong by 1 mm per bend puts every hole in the wrong place. Standard library only.

## Run

```
python scripts/sheet_metal.py --t 2 --r 2 --flanges 30,60,30 --angles 90,90 --material mild-steel [--k 0.44] [--dims outside|inside] [--hole-dist 9] [--v-die 16]
```

- **Formulas:** BA = angle x (R + K x T); OSSB = tan(angle/2) x (R + T); BD = 2 OSSB - BA. Flat length = sum of
  outside flange lengths - sum of BD (or, with `--dims inside`, sum of inside lengths - 2 x inside setbacks + sum of BA).
- **K-factor:** default from R/T (0.33 below 1, 0.40 below 3, 0.45 to 6, 0.50 above); use the shop's measured K when known.
- **Minimum radius (x T):** mild steel 0.5, stainless 1, aluminium 5052 1, 6061-T6 2.5, 1100 0.5, copper 0.5, brass 1,
  galvanised 1. Typical values across the grain; the supplier's data wins.
- **Flange rule:** at least half the V-die opening plus T/2 (default V-die 8T, or 10T above 3 mm), and at least 3T.
- **Hole rule:** a hole edge at least 2.5T + R from a bend line.
- **Angles:** above 0 up to 170 degrees. A hem (about 180) exits 2: use the shop's own hem allowance.
- **Exit codes:** 0 no FAIL, 1 a FAIL, 2 usage error.

## How to use the result

1. Ask whether the drawing's flange dimensions are to the outside or the inside of the part, and pass `--dims`.
2. Give the flat length to 0.1 mm and the K-factor used; tell the user to confirm K with a test bend for production.
3. Report every FAIL with the rule and the minimum value.

## Measured

- **Unit tests** (`tests/`, 9): a textbook 90 degree bend (T 2, R 2, K 0.44: BA 4.524, BD 3.476), outside and inside
  dimensions giving the same blank, a flat part, the K table, a good bracket, a cracking radius on 6061-T6, a short flange
  and a hole too close to a bend, a refused hem, exit codes.
- **Lift** (`evals/bracket-blank`, 2026-12-25): measured with `skill-eval` on Linux, haiku, 6 runs per arm: 6 of 6 fully right with the skill, 2 of 6 without. The misses never mentioned the flange that is too short for the die; one also had the wrong blank length.
