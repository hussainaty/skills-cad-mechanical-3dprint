#!/usr/bin/env bash
set -e
mkdir -p "$(dirname 'bracket.md')"
cat > 'bracket.md' <<'EOF_X'
# Pump bracket

- 4 bolts M8 x 1.25, class 8.8 (proof stress 580 MPa, tensile strength 800 MPa), square pattern, 80 mm between bolts
- Load on the bracket: 6 kN straight down, in the plane of the plate, 200 mm to the right of the centre of the pattern
- Tightened with a torque wrench to 25 N m. Oiled: friction 0.12 in the threads and 0.12 under the head. Wrench and friction scatter: preload +/- 25 %
- Bracket: 6 mm steel plate, friction between plate and base 0.2, bolt centres 14 mm from the plate edge
- The bolts screw into threaded holes in an aluminium base, 12 mm of thread, shear strength of the aluminium 180 MPa
- Safety factor 1.5 on the outside load
EOF_X
