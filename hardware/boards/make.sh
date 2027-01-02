#!/bin/sh
# Writes the maker's files for both boards, the lists of parts and the pictures, then
# checks them. It stops at the first thing that's wrong. Draw the boards first.
set -e
export TZ=UTC  # KiCad writes the time and the timezone into what it makes
cd "$(dirname "$0")"
layers=F.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,B.SilkS,F.Paste,Edge.Cuts
for name in safety-board power-board; do
    board="$name/$name.kicad_pcb"
    mkdir -p "$name/gerbers"
    kicad-cli pcb export gerbers --no-x2 --subtract-soldermask --use-drill-file-origin \
        -l $layers -o "$name/gerbers/" "$board" >/dev/null
    kicad-cli pcb export drill --format excellon --excellon-units mm \
        --excellon-separate-th -o "$name/gerbers/" "$board" >/dev/null
    (cd "$name/gerbers" && zip -qX -FS "../$name-gerbers.zip" ./*)
done
python3 parts_list.py
python3 picture.py
python3 check_circuit.py
python3 check_guard.py
python3 check_cut_off.py
echo "All good"
