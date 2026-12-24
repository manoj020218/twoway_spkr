#!/bin/sh
# place + courtyard / silk check + top render (placement iterations)
K="/c/Program Files/KiCad/10.0/bin"
"$K/python.exe" make_pcb.py 2>&1 | grep -v "leak\|image handler"
cd node_rev1 && "$K/kicad-cli.exe" pcb drc -o place.rpt node_rev1.kicad_pcb >/dev/null
python -I ../drc_summary.py place.rpt
"$K/kicad-cli.exe" pcb render --side top --width 1600 --height 1200 --quality basic -o "${1:-place_top.png}" node_rev1.kicad_pcb >/dev/null 2>&1
