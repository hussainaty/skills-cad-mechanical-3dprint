---
name: gcode-sanity
description: Reads FDM G-code before it is sent to a 3D printer and flags what can damage the printer or waste the print - moves before homing, extrusion before the hotend is hot, hotend or bed temperatures outside the printer limit or the material's range, moves outside the build volume, a first layer too high or too low, long retractions, impossible speeds and heaters left on at the end - and reports layers, filament length and weight, and a rough print time. Use after slicing, after editing G-code by hand or with an AI, or when sending a file from someone else.
metadata:
  short-description: Pre-flight checks for 3D printer G-code
---

# G-code sanity

A G-code file is a list of commands the printer obeys without question. This skill simulates the
positions, modes (absolute/relative, M82/M83, G92) and heater targets and checks each command. Standard
library only. Marlin, Klipper and RepRap style files.

## Run

```
python scripts/gcode_sanity.py print.gcode [--bed 220x220x250] [--material PLA|PETG|ABS|ASA|TPU|NYLON|PC] [--nozzle 0.4] [--max-hotend 280] [--travel=XMIN,YMIN,XMAX,YMAX] [--json out.json]
```

Exit codes: 0 no FAIL, 1 a FAIL, 2 the file cannot be read.

| id | Status when |
|---|---|
| homing | FAIL: an X/Y/Z move before `G28` |
| cold-extrusion | FAIL: extruding while the active tool's target is 15 C below the material minimum |
| hotend-temp, bed-temp | FAIL above the printer limit (`--max-hotend`, bed 130 C); WARN outside the material range |
| bounds | FAIL: a move outside the build volume (1 mm tolerance on X/Y), or outside `--travel` when given |
| purge-off-bed | WARN: up to 10 mm past the bed edge before printing starts, as some start codes do for a purge line (past one side only; opposite sides or several layers is `bounds`) |
| tool-not-heated | WARN: a tool extrudes that is never heated: fine with a shared nozzle, cold with separate hotends |
| start-macro | WARN: a Klipper `START_PRINT` style macro homes and heats; what it does is not visible in the file |
| no-extrusion | FAIL: nothing is ever extruded while moving |
| first-layer | WARN: first extruding layer outside 0.05 mm to 80 % of the nozzle |
| retraction, speed | WARN: retraction over 8 mm; print moves faster than F30000 |
| heaters-off | WARN: a hotend or the bed is not turned off at the end |

The summary line gives layers, net filament (m and grams of 1.75 mm PLA) and a time estimate from the commanded speeds,
without acceleration, so the slicer's own estimate is usually longer.

## How to use the result

1. Run with the real printer's bed size and hotend limit; the defaults are a common 220 x 220 mm printer.
2. Any FAIL: do not print. Re-slice or fix the start G-code; quote the line number given.
3. Material ranges are typical values; the filament maker's range wins.

## Measured

- **Unit tests** (`tests/`, 11): a clean slicer-style file, a file with seven planted faults, cold extrusion, relative
  positioning and extrusion modes, material ranges, two hotends, Klipper macros, purge lines, exit codes.
- **Not yet run on a real sliced file:** none was found on this machine.
- **Lift** (`evals/bad-print-file`, 2026-12-25): measured with `skill-eval` on Linux, haiku, 6 runs per arm: no difference (6 of 6 both ways) on a 370-line file.
