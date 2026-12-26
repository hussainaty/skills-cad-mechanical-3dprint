---
name: printability-check
description: Checks whether an STL mesh will print before it reaches the slicer - watertight (no open or non-manifold edges), flipped or inside-out normals, volume, fits the printer bed (with a 90 degree turn), overhang area that needs supports, walls thinner than the nozzle can print, separate floating bodies and files drawn in the wrong units. Also compares 18 ways to lay the part on the bed by support needed and by how the pull runs across the layers, and explains snap-off support fins. Use after exporting a part from CAD or an AI modelling tool (cad-agent, Sculta, Blender, OpenSCAD), before slicing, or when a print failed and the model is suspect.
metadata:
  short-description: STL mesh checks before 3D printing
---

# Printability check

Most failed prints start as a mesh problem the slicer hides or repairs badly. This skill reads the
STL (binary or ASCII) and measures each risk. Standard library only.

## Run

```
python scripts/printability.py part.stl [--bed 220x220x250] [--overhang 45] [--min-wall 0.8] [--units mm|cm|in|m] [--json out.json]
python scripts/printability.py part.stl --orient [--load x,y,z]
```

- **Exit codes:** 0 no FAIL, 1 a FAIL, 2 the file is not an STL or an option is wrong.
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

## Which way up, and supports

A print is weakest where a pull separates its layers. Ask how the part is loaded in use, then compare:

```
python scripts/printability.py part.stl --orient --load 0,0,1
```

`--load` is the direction in which the material is **stretched**, in the axes of the file. A part that is bent stretches along its length, so for a
shelf arm pushed down give the direction **along the arm**, not down: standing that arm on its end is the weakest way to print it. "Pull across layers"
near 0 % is strong, near 100 % weak. The table compares geometry, not strength in newtons.

1. **A flat position with a low percentage wins**: strong and no supports. Do not tilt it for its own sake.
2. **Tilt 45 degrees** when the part is loaded in more than one direction, so that every flat position is weak for one of them.
   A 45 degree tilt still has about 70 % of the pull across the layers in the worst direction, so it is a compromise, not a cure.
3. A tilted part stands on an edge. Hold it with **support fins** drawn into the model, or with the slicer's supports:
   - a thin upright wall beside the part, near an edge or corner, 0.2 mm away from it (0.4 mm for PETG), with a rounded top;
   - **tines**: small level bridges from the wall into the part, one layer high and 0.4 to 0.8 mm wide, 7 or 8 near the bottom and fewer higher up.
     Without them the wall props the part but does not hold it, and the nozzle can knock it over;
   - a wide foot about 1 mm thick on the bed; two fins on opposite sides for a long part.
4. With fins in the model, turn automatic supports **off** in the slicer, or it adds its own on top. Look at the preview: every tine must appear, each as one layer.
   Set the tine height to the slicer's layer height.
5. Print a small test piece first. Savings in time and plastic depend on the part; compare the slicer's own estimates of both versions.

Ready-made: [Support Fins](https://github.com/gittrahan/support-fins) (MIT, [printfins.com](https://printfins.com)) adds fins to an STL or 3MF in the browser without uploading it.
The technique is Slant3D's; the sizes above are from that project's specification.

## Measured

- **Unit tests** (`tests/`, 15): clean cube, open mesh, one flipped face, inside-out mesh, bed fit with rotation, a
  mushroom shape's overhang, a 0.4 mm plate, two bodies, metre-scale file, binary and ASCII reading, exit codes, and 18 orientations against hand-worked values for a plate and a table.
- **Real meshes:** four STL files shipped with gmsh: a sphere (14 % overhang, correct for its lower half), a machined part
  (thin features found), an open terrain surface (watertight FAIL, volume an estimate) and a closed tutorial part.
- **Lift** (`evals/shelf-bracket`, 2026-12-25): measured with `skill-eval` on Linux, haiku, 6 runs per arm: 6 of 6 fully right with the skill, 1 of 6 without. The misses found the open mesh and the size but not the 0.5 mm wall. The runs with the skill took longer (median 89 s against 44 s).
