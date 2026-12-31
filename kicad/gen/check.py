#!/usr/bin/env python3
# Check the generated schematic: KiCad ERC (0 errors) and KiCad's own netlist == the netlist
# in design.py (gen/want.json, written by build.py), and every pin has a footprint pad.
# usage: gen/check.py  (run in kicad/)
import json, os, re, subprocess, sys, tempfile
K = os.environ.get('KICAD_CLI', os.path.expanduser('~/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli'))
HERE = os.path.dirname(os.path.abspath(__file__))
tmp = tempfile.mkdtemp()
rc = 0

subprocess.run([K, 'sch', 'erc', '--severity-all', '-o', f'{tmp}/erc.rpt', 'tenoxvga2.kicad_sch'],
               check=True, capture_output=True)
rpt = open(f'{tmp}/erc.rpt').read().split('\n[')
# library-table messages only mean this KiCad install has no global library table
real = [v for v in rpt[1:] if not v.startswith(('lib_symbol_issues', 'footprint_link_issues'))]
errs = [v for v in real if '; error' in v]
print(f'ERC: {len(errs)} errors, {len(real) - len(errs)} warnings (library-table messages ignored)')
for v in real:
    print('  [' + v.strip().replace('\n', '\n  '))
rc |= bool(errs)

subprocess.run([K, 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', f'{tmp}/net.net',
                'tenoxvga2.kicad_sch'], check=True, capture_output=True)
net = open(f'{tmp}/net.net').read()
got = {}
body = net[net.index('(nets'):]
for chunk in re.split(r'\(net\s*\(code', body)[1:]:
    name = re.search(r'\(name "([^"]*)"', chunk).group(1).lstrip('/')
    for r, p in re.findall(r'\(node\s*\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', chunk):
        got[f'{r}.{p}'] = name
want = json.load(open(f'{HERE}/want.json'))
# KiCad names unconnected-pin nets 'unconnected-(...)'; a single-pin net is 'NC' in design.py
bad = []
groups = {}
for k, w in want.items():
    g = got.get(k)
    if w == 'NC':
        if g is not None and not g.startswith('unconnected-'):
            bad.append(f'{k}: want NC, got {g}')
        continue
    if g is None:
        bad.append(f'{k}: want {w}, missing in KiCad netlist')
    else:
        groups.setdefault(w, set()).add(g)
for w, gs in groups.items():
    if len(gs) != 1:
        bad.append(f'net {w} split in KiCad: {sorted(gs)}')
seen = {}
for w, gs in groups.items():
    for g in gs:
        if g in seen and seen[g] != w:
            bad.append(f'KiCad net {g} joins {seen[g]} and {w}')
        seen[g] = w
print(f'netlist: {len(want)} pins checked, {len(bad)} differences')
for b in bad[:50]:
    print('  ' + b)
rc |= bool(bad)

# every symbol pin must be a pad of its footprint (KiCad library footprints)
FP = os.environ.get('KICAD_FOOTPRINT_DIR', os.path.join(os.path.dirname(os.path.dirname(K)),
                    'SharedSupport', 'footprints'))
fps, pads, bad = {}, {}, []
for blk in re.split(r'\n\s*\(comp\s*\n', net[:net.index('(nets')])[1:]:
    ref = re.search(r'\(ref "([^"]+)"\)', blk).group(1)
    m = re.search(r'\(footprint "([^"]*)"\)', blk[:600])
    fps[ref] = m.group(1) if m else ''
for k in got:
    ref, pin = k.rsplit('.', 1)
    fp = fps.get(ref, '')
    if not fp:
        bad.append(f'{ref}: no footprint')
        continue
    if fp not in pads:
        lib, name = fp.split(':')
        f = f'{FP}/{lib}.pretty/{name}.kicad_mod'
        pads[fp] = set(re.findall(r'\(pad "([^"]*)"', open(f).read())) if os.path.exists(f) else None
    if pads[fp] is None:
        bad.append(f'{ref}: footprint {fp} not found')
    elif pin not in pads[fp]:
        bad.append(f'{ref} pin {pin}: no pad on {fp}')
bad = sorted(set(bad))
print(f'footprints: {len(fps)} parts, {len(pads)} footprints, {len(bad)} problems')
for b in bad[:50]:
    print('  ' + b)
rc |= bool(bad)
sys.exit(rc)
