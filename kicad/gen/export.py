#!/usr/bin/env python3
# Export the review files from the schematic: tenoxvga2.pdf and bom.csv (JLCPCB format,
# fitted parts only; extra MPN and Qty columns).  usage: gen/export.py  (run in kicad/)
import os, subprocess
K = os.environ.get('KICAD_CLI', os.path.expanduser('~/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli'))
run = lambda *a: subprocess.run([K, *a], check=True, capture_output=True)
run('sch', 'export', 'pdf', '-o', 'tenoxvga2.pdf', 'tenoxvga2.kicad_sch')
run('sch', 'export', 'bom', '-o', 'bom.csv', '--exclude-dnp',
    '--fields', 'Value,Reference,Footprint,LCSC,MPN,${QUANTITY}',
    '--labels', 'Comment,Designator,Footprint,LCSC Part #,MPN,Qty',
    '--group-by', 'Value,Footprint,LCSC', '--sort-field', 'Reference', 'tenoxvga2.kicad_sch')
rows = open('bom.csv').read().strip().split('\n')
print(f'tenoxvga2.pdf, bom.csv ({len(rows) - 1} lines)')
