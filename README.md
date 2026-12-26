# CAD and Inventor for mechanical parts and 3D printing

Area 5 of 10 under [ai-agent-skills](https://github.com/hussainaty/ai-agent-skills), which installs every area together.

## Skills

- [`cad-agent`](skills/cad-agent): spec-first CAD for AutoCAD, Inventor, Blender and 3D printing, with checked math
- [`printability-check`](skills/printability-check): STL checks before printing: watertight, bed fit, overhangs, thin walls, loose shells
- [`gcode-sanity`](skills/gcode-sanity): pre-flight check of printer G-code: homing, temperatures, bounds, first layer, filament and time
- [`sheet-metal-bend`](skills/sheet-metal-bend): flat-pattern length, bend deduction, minimum radius, flange and hole distances
- [`bolted-joint`](skills/bolted-joint): bolt torque and preload, slip and opening, combined loads, worst bolt of a pattern, thread length, edge distance

Every script is read-only and tested; `SKILL.md` says what was measured and what was not.

## Check

```
python tools/validate_skills.py skills
python tools/skill_pack.py verify
```
