---
name: printability-check
description: Checks whether an STL mesh will print before it reaches the slicer - watertight (no open or non-manifold edges), flipped or inside-out normals, volume, fits the printer bed (with a 90 degree turn), overhang area that needs supports, walls thinner than the nozzle can print, separate floating bodies and files drawn in the wrong units. Use after exporting a part from CAD or an AI modelling tool (cad-agent, Sculta, Blender, OpenSCAD), before slicing, or when a print failed and the model is suspect.
metadata:
  short-description: STL mesh checks before 3D printing
---

# Printability check

Most failed prints start as a mesh problem the slicer hides or repairs badly. This skill reads the
STL (binary or ASCII) and measures each risk. Standard library only.

## Run

```
python scripts/printability.py part.stl [--bed 220x220x250] [--overhang 45] [--min-wall 0.8] [--units mm|cm|in|m] [--json out.json]
```

- **Exit codes:** 0 no FAIL, 1 a FAIL, 2 the file is not an STL.
- **`--min-wall`:** about two line widths (0.8 mm for a 0.4 mm nozzle). Walls are sampled with rays from up to 400 faces.
- **`--overhang`:** degrees from vertical a face may lean before it needs support (45 is the usual FDM limit).
- **`--units`:** STL has no units; a part under 1 mm across gets a `units` warning and is probably in metres or inches.

| id | Status when |
|---|---|
| watertight | FAIL: open or non-manifold edges |
| normals | FAIL: neighbouring faces point opposite ways |
| volume | FAIL: negative (inside out) or zero; WARN: estimate only on an open mesh |
| bed-fit | FAIL: larger than the bed in any orientation flat on the bed |
| overhang | WARN: more than 2 % of the surface needs support; try another orientation |
| thin-wall | WARN: a sampled wall is thinner than `--min-wall` |
| shells | WARN: more than one separate body |
| degenerate, units | WARN: zero-area triangles; suspicious scale |

## How to use the result

1. Fix FAILs in the CAD model, not in the slicer: an open mesh means the model's surfaces do not meet.
2. For an overhang warning, test the part lying on another face first; report the orientation with the least overhang.
3. Thin walls below the nozzle width vanish in the slicer; thicken them or use a smaller nozzle.
4. Pair with `gcode-sanity` after slicing.

## Measured

- **Unit tests** (`tests/`, 9): clean cube, open mesh, one flipped face, inside-out mesh, bed fit with rotation, a
  mushroom shape's overhang, a 0.4 mm plate, two bodies, metre-scale file, binary and ASCII reading, exit codes.
- **Real meshes:** four STL files shipped with gmsh: a sphere (14 % overhang, correct for its lower half), a machined part
  (thin features found), an open terrain surface (watertight FAIL, volume an estimate) and a closed tutorial part.
- **Lift** (`evals/shelf-bracket`, 2026-12-25): measured with `skill-eval` on Linux, haiku, 6 runs per arm: 6 of 6 fully right with the skill, 1 of 6 without. The misses found the open mesh and the size but not the 0.5 mm wall. The runs with the skill took longer (median 89 s against 44 s).
