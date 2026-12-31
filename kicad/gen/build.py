#!/usr/bin/env python3
# Generate the TenoxVGA v2 KiCad project from design.py.  usage: build.py OUTDIR ECP5_CSV
import os, sys, uuid, json, copy, math, collections
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from sexp import Sym as S, dump, find, find1
import libs, custom, design

OUT, CSV = sys.argv[1], sys.argv[2]
PROJ = 'tenoxvga2'
DATE = '2026-11-29'
NS = uuid.UUID('6b1f3c1e-6a43-4c55-9d0e-7e1a5e0a2a01')
def uid(*k): return str(uuid.uuid5(NS, '|'.join(map(str, k))))

ROOT_UUID = uid('root')
SHEETS = ['power', 'input', 'fpga', 'clock_mcu', 'hdmi']
SHEET_UUID = {s: uid('sheetsym', s) for s in SHEETS}
FILE_UUID = {s: uid('sheetfile', s) for s in SHEETS}
POWER_SYM = {n: f'power:{n}' for n in design.POWER_NETS}
GRID = 2.54
STUB = 2.54
WARN = []
NO_BOM = {'Connector:TestPoint'}   # copper only, plus solder jumpers

# ------------------------------------------------------------------ symbols
CUSTOM = {}
ecp_sym, ecp_info = custom.ecp5(CSV)
for s in (ecp_sym, custom.lvds34(), custom.tpd12s016()):
    CUSTOM[s[1]] = s
SYMS = {}


def get_sym(lib_id):
    if lib_id not in SYMS:
        if lib_id in CUSTOM:
            s = copy.deepcopy(CUSTOM[lib_id])
        else:
            L, N = lib_id.split(':')
            s = copy.deepcopy(libs.flat(L, N))
            s[1] = lib_id
            head = [e for e in s[2:] if not (isinstance(e, list) and e and e[0] == 'symbol')]
            subs = [e for e in s[2:] if isinstance(e, list) and e and e[0] == 'symbol']
            s = [s[0], s[1]] + head + subs
        SYMS[lib_id] = s
    return SYMS[lib_id]


def is_hidden(e):
    for z in e:
        if isinstance(z, S) and z == 'hide':
            return True
        if isinstance(z, list) and z and z[0] == 'hide' and (len(z) < 2 or z[1] == 'yes'):
            return True
    return False


def sym_pins(s, unit):
    res = []
    for sub in find(s, 'symbol'):
        _, u, st = sub[1].rsplit('_', 2)
        u, st = int(u), int(st)
        if st not in (0, 1) or u not in (0, unit):
            continue
        for e in find(sub, 'pin'):
            at = find1(e, 'at')
            res.append(dict(type=str(e[1]), name=find1(e, 'name')[1], num=find1(e, 'number')[1],
                            x=float(at[1]), y=-float(at[2]), a=int(round(float(at[3]))) % 360, hidden=is_hidden(e)))
    return res


def body_bbox(s, unit):
    xs, ys = [], []
    for sub in find(s, 'symbol'):
        _, u, st = sub[1].rsplit('_', 2)
        if int(st) not in (0, 1) or int(u) not in (0, unit):
            continue
        for g in sub[2:]:
            if not isinstance(g, list) or not g:
                continue
            if g[0] == 'rectangle':
                for k in ('start', 'end'):
                    p = find1(g, k); xs.append(float(p[1])); ys.append(-float(p[2]))
            elif g[0] in ('polyline', 'bezier'):
                for p in find(find1(g, 'pts'), 'xy'):
                    xs.append(float(p[1])); ys.append(-float(p[2]))
            elif g[0] == 'circle':
                c = find1(g, 'center'); r = float(find1(g, 'radius')[1])
                xs += [float(c[1]) - r, float(c[1]) + r]; ys += [-float(c[2]) - r, -float(c[2]) + r]
            elif g[0] == 'arc':
                for k in ('start', 'mid', 'end'):
                    p = find1(g, k); xs.append(float(p[1])); ys.append(-float(p[2]))
            elif g[0] == 'pin':
                at = find1(g, 'at'); xs.append(float(at[1])); ys.append(-float(at[2]))
    if not xs:
        return (-1, -1, 1, 1)
    return (min(xs), min(ys), max(xs), max(ys))


OUTDIR = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}   # lib pin angle -> outward (screen)
BODYDIR = {0: (1, 0), 90: (0, -1), 180: (-1, 0), 270: (0, 1)}  # lib pin angle -> body direction (screen)


def rot(v, r):
    c, s_ = round(math.cos(math.radians(r))), round(math.sin(math.radians(r)))
    return (v[0] * c + v[1] * s_, -v[0] * s_ + v[1] * c)


def snap(v, g=GRID):
    return round(v / g) * g


def fmtc(v):
    return round(v, 4)


# ------------------------------------------------------------------ netlist prep
sheet_parts = {k: list(v) for k, v in design.SHEETS.items()}
net_sheets = collections.defaultdict(set)
net_types = collections.defaultdict(set)


def unit_map(p):
    """Return list of pin groups: (endpoint xy, outward dir, net, pins) for the part unit."""
    s = get_sym(p.lib_id)
    P = sym_pins(s, p.unit)
    groups = collections.OrderedDict()
    for pin in P:
        groups.setdefault((round(pin['x'], 3), round(pin['y'], 3)), []).append(pin)
    out = []
    for (x, y), pins in groups.items():
        if p.pins.get('@power'):
            nm = pins[0]['name']
            over = p.pins['@power'] if isinstance(p.pins['@power'], dict) else {}
            net = (over[nm] if nm in over else
                   'VCCAUX' if nm.startswith('VCCAUX') else '+3V3' if nm.startswith('VCCIO')
                   else '+1V1' if nm.startswith('VCC') else 'GND' if nm.startswith('GND') else None)
        else:
            nets = {p.pins[q['num']] for q in pins if q['num'] in p.pins}
            if len(nets) > 1:
                raise SystemExit(f'{p.lib_id} unit {p.unit}: stacked pins {[q["num"] for q in pins]} map to {nets}')
            net = nets.pop() if nets else None
        vis = [q for q in pins if not q['hidden']]
        if net is None:
            if not vis or all(q['type'] == 'no_connect' for q in pins):
                continue
            net = 'NC'
        if net != 'NC' and any(q['type'] == 'no_connect' for q in pins):
            WARN.append(f'{p.lib_id}: no_connect pin {[q["num"] for q in pins]} used as {net}')
        a = (vis or pins)[0]['a']
        out.append(((x, y), OUTDIR[a], net, pins))
    used = {q['num'] for g in out for q in g[3]} | {q['num'] for q in P}
    for k in p.pins:
        if k != '@power' and k not in used:
            raise SystemExit(f'{p.lib_id} unit {p.unit}: pin {k} not in symbol')
    return out


for sh, parts in sheet_parts.items():
    for p in parts:
        p.groups = unit_map(p)
        for _, _, net, pins in p.groups:
            if net == 'NC':
                continue
            net_sheets[net].add(sh)
            for q in pins:
                net_types[net].add(q['type'])

# PWR_FLAG on every net that has power inputs but no power output
for net in sorted(net_sheets):
    needs = 'power_in' in net_types[net] or net in design.POWER_NETS
    if needs and 'power_out' not in net_types[net]:
        sh = 'power' if net in design.POWER_NETS else sorted(net_sheets[net], key=SHEETS.index)[0]
        f = design.Part('#FLG', 'power:PWR_FLAG', 'PWR_FLAG', '', {'1': net})
        f.block = 'Power flags (for ERC only, not parts)'
        f.groups = unit_map(f)
        sheet_parts[sh].append(f)
        net_types[net].add('power_out')

# net pin count check
net_pins = collections.Counter()
for sh, parts in sheet_parts.items():
    for p in parts:
        for _, _, net, _ in p.groups:
            net_pins[net] += 1
for net, n in net_pins.items():
    if n < 2 and net != 'NC' and net not in design.POWER_NETS:
        WARN.append(f'net {net} has only {n} pin')
GLOBAL = {n for n, s in net_sheets.items() if len(s) > 1 and n not in design.POWER_NETS}

# references
refs = {}
for k, sh in enumerate(SHEETS, 1):
    cnt = collections.Counter()
    for p in sheet_parts[sh]:
        if p.prefix.startswith('#'):
            continue
        key = (sh, p.group) if p.group else id(p)
        if key not in refs:
            cnt[p.prefix] += 1
            refs[key] = f'{p.prefix}{k * 100 + cnt[p.prefix]}'
        p.ref = refs[key]
pwr_n = collections.Counter()


def pref(prefix):
    pwr_n[prefix] += 1
    return f'{prefix}0{pwr_n[prefix]:03d}'


for sh in SHEETS:
    for p in sheet_parts[sh]:
        if p.prefix == '#FLG':
            p.ref = pref('#FLG')


# ------------------------------------------------------------------ emit helpers
def font(size=1.27):
    return [S('font'), [S('size'), size, size]]


def effects(just=None, hide=False, size=1.27):
    e = [S('effects'), font(size)]
    if just:
        e.append([S('justify')] + [S(j) for j in just.split()])
    if hide:
        e.append([S('hide'), S('yes')])
    return e


def text_w(t, size=1.27):
    return len(t) * size * 0.9


class Sheet:
    def __init__(self, name):
        self.name = name
        self.items = []
        self.n = 0

    def u(self, *k):
        self.n += 1
        return uid(self.name, self.n, *k)

    def wire(self, a, b):
        self.items.append([S('wire'), [S('pts'), [S('xy'), fmtc(a[0]), fmtc(a[1])], [S('xy'), fmtc(b[0]), fmtc(b[1])]],
                           [S('stroke'), [S('width'), 0], [S('type'), S('default')]], [S('uuid'), self.u('w')]])

    def noconn(self, a):
        self.items.append([S('no_connect'), [S('at'), fmtc(a[0]), fmtc(a[1])], [S('uuid'), self.u('nc')]])

    def label(self, net, a, d, glob):
        ang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[d]
        if glob:
            just = 'left' if ang in (0, 90) else 'right'
            self.items.append([S('global_label'), net, [S('shape'), S('passive')], [S('at'), fmtc(a[0]), fmtc(a[1]), ang],
                               [S('fields_autoplaced'), S('yes')], effects(just), [S('uuid'), self.u('gl')],
                               [S('property'), 'Intersheetrefs', '${INTERSHEET_REFS}', [S('at'), fmtc(a[0]), fmtc(a[1]), 0],
                                effects(just, hide=True)]])
        else:
            just = 'left bottom' if ang in (0, 90) else 'right bottom'
            self.items.append([S('label'), net, [S('at'), fmtc(a[0]), fmtc(a[1]), ang], [S('fields_autoplaced'), S('yes')],
                               effects(just), [S('uuid'), self.u('l')]])

    def box(self, title, a, b):
        self.items.append([S('rectangle'), [S('start'), fmtc(a[0]), fmtc(a[1])], [S('end'), fmtc(b[0]), fmtc(b[1])],
                           [S('stroke'), [S('width'), 0], [S('type'), S('dash')]], [S('fill'), [S('type'), S('none')]],
                           [S('uuid'), self.u('box')]])
        self.items.append([S('text'), title, [S('exclude_from_sim'), S('no')],
                           [S('at'), fmtc(a[0] + 1.27), fmtc(a[1] + 1.27), 0],
                           [S('effects'), [S('font'), [S('size'), 1.8, 1.8], [S('bold'), S('yes')]],
                            [S('justify'), S('left'), S('top')]], [S('uuid'), self.u('bt')]])

    def text(self, t, a, size=1.27):
        self.items.append([S('text'), t, [S('exclude_from_sim'), S('no')], [S('at'), a[0], a[1], 0],
                           effects('left top', size=size), [S('uuid'), self.u('t')]])

    def symbol(self, lib_id, ref, value, fp, at, unit=1, r=0, dnp=False, path=None, prop_pos=None, fields=None):
        s = get_sym(lib_id)
        su = self.u('s', ref, unit)
        o = [S('symbol'), [S('lib_id'), lib_id], [S('at'), fmtc(at[0]), fmtc(at[1]), r], [S('unit'), unit],
             [S('exclude_from_sim'), S('no')], [S('in_bom'), S('no' if ref.startswith('#') or lib_id in NO_BOM or lib_id.startswith('Jumper:SolderJumper') else 'yes')],
             [S('on_board'), S('no' if ref.startswith('#') else 'yes')], [S('dnp'), S('yes' if dnp else 'no')],
             [S('uuid'), su]]
        vals = {'Reference': ref, 'Value': value, 'Footprint': fp}
        for pr in find(s, 'property'):
            name = pr[1]
            if isinstance(name, S) or name.startswith('ki_'):
                continue
            pat = find1(pr, 'at')
            off = rot((float(pat[1]), -float(pat[2])), r)
            pos = (at[0] + off[0], at[1] + off[1])
            ang = (int(float(pat[3])) + r) % 180
            eff = copy.deepcopy(find1(pr, 'effects')) or effects()
            hid = is_hidden(pr) or is_hidden(eff) or name not in ('Reference', 'Value')
            eff = [e for e in eff if not (isinstance(e, list) and e and e[0] == 'hide')]
            if hid:
                eff.append([S('hide'), S('yes')])
            if prop_pos and name in prop_pos:
                pos, ang = prop_pos[name], 0
                eff = [e for e in eff if not (isinstance(e, list) and e[0] == 'justify')]
                eff.append([S('justify'), S('left')])
            val = vals.get(name, pr[2])
            if name == 'Footprint' and not val:
                val = pr[2]
            o.append([S('property'), name, val, [S('at'), fmtc(pos[0]), fmtc(pos[1]), ang], eff])
        for name, val in (fields or {}).items():  # extra fields (MPN, LCSC, Voltage): hidden, for the BOM
            o.append([S('property'), name, val, [S('at'), fmtc(at[0]), fmtc(at[1]), 0], effects(hide=True)])
        seen = set()
        for q in sym_pins(s, unit):
            if q['num'] not in seen:
                seen.add(q['num'])
                o.append([S('pin'), q['num'], [S('uuid'), self.u('p', ref, q['num'])]])
        o.append([S('instances'), [S('project'), PROJ, [S('path'), path or f'/{ROOT_UUID}/{SHEET_UUID[self.name]}',
                                                        [S('reference'), ref], [S('unit'), unit]]]])
        self.items.append(o)

    def power(self, net, a, d, path=None, lib_id=None):
        lib_id = lib_id or POWER_SYM[net]
        s = get_sym(lib_id)
        pa = sym_pins(s, 1)[0]['a']
        r = next(r for r in (0, 90, 180, 270) if rot(BODYDIR[pa], r) == d)
        ref = pref('#PWR') if lib_id != 'power:PWR_FLAG' else pref('#FLG')
        self.symbol(lib_id, ref, net if lib_id != 'power:PWR_FLAG' else 'PWR_FLAG', '', a, r=r, path=path)


# ------------------------------------------------------------------ layout
def footprint_of(p):
    return p.fp


def plan(p):
    """Relative extents of a part with its stubs, labels and power symbols."""
    s = get_sym(p.lib_id)
    bx0, by0, bx1, by1 = body_bbox(s, p.unit)
    xs, ys = [bx0, bx1], [by0, by1]
    for (x, y), d, net, _ in p.groups:
        if net == 'NC':
            continue
        ex = (x + d[0] * STUB, y + d[1] * STUB)
        if net in design.POWER_NETS:
            ln, wd = 6.5, max(3, text_w(net) / 2 + 1)
        else:
            ln, wd = text_w(net) + (4.5 if net in GLOBAL else 1.5), 1.6
        far = (ex[0] + d[0] * ln, ex[1] + d[1] * ln)
        xs += [ex[0], far[0]]; ys += [ex[1], far[1]]
        if d[0] == 0:
            xs += [ex[0] - wd, ex[0] + wd]
        else:
            ys += [ex[1] - wd, ex[1] + wd]
    custom_sym = p.lib_id.startswith('tenoxvga2:')
    if custom_sym:
        ys += [by0 - 5.5, by1 + 3]
    else:
        for pr in find(s, 'property'):
            if pr[1] in ('Reference', 'Value') and not is_hidden(pr) and not is_hidden(find1(pr, 'effects') or []):
                at = find1(pr, 'at'); t = p.ref if pr[1] == 'Reference' else p.value
                px, py = float(at[1]), -float(at[2])
                if int(float(at[3])) % 180 == 90:
                    xs += [px - 1, px + 1]; ys += [py - text_w(t) / 2, py + text_w(t) / 2]
                else:
                    xs += [px, px + text_w(t), px - text_w(t)]; ys += [py - 1, py + 1]
    return (min(xs), min(ys), max(xs), max(ys)), (bx0, by0, bx1, by1)


PAPERS = [('A4', 297, 210), ('A3', 420, 297), ('A2', 594, 420), ('A1', 841, 594), ('A0', 1189, 841)]


BLOCK_W = 110      # mm: small blocks wrap their parts at this width
BLOCK_PAD = 3.81   # mm: space inside the block box
BLOCK_HEAD = 6.35  # mm: block title height


def pack_block(parts, maxw):
    """Place a block's parts in rows. Positions relative to the block origin.
    A tall first part (a big IC) goes on the left, the other parts in rows to its right."""
    gap, x, y, rowh, wmax, placed = 3.81, 0.0, 0.0, 0.0, 0.0, []
    (x0, y0, x1, y1), body = plan(parts[0])
    if y1 - y0 > 60 and len(parts) > 1:
        X, Y = snap(-x0), snap(-y0)
        sub, sw, shh = pack_block(parts[1:], BLOCK_W)
        dx = snap(X + x1 + 2 * gap)
        return ([(parts[0], (X, Y), body)] + [(p, (dx + px, py), bd) for p, (px, py), bd in sub],
                dx + sw, max(y1 - y0, shh))
    for p in parts:
        (x0, y0, x1, y1), body = plan(p)
        w = x1 - x0
        if x + w > maxw and x > 0:
            x, y, rowh = 0.0, y + rowh + gap, 0.0
        X, Y = snap(x - x0), snap(y - y0)
        placed.append((p, (X, Y), body))
        x = X + x1 + gap
        wmax = max(wmax, X + x1)
        rowh = max(rowh, Y + y1 - y)
    return placed, wmax, y + rowh


def pack(parts, width):
    """Group parts by function block (design.block), pack each block, then pack the blocks."""
    blocks = collections.OrderedDict()
    for p in parts:
        blocks.setdefault(p.block, []).append(p)
    gap, x, y, rowh, placed, boxes = 5.08, 12.7, 12.7, 0, [], []
    for name, bparts in blocks.items():
        maxw = max([BLOCK_W] + [plan(p)[0][2] - plan(p)[0][0] for p in bparts[1:] or bparts])
        bp, w, h = pack_block(bparts, maxw)
        w = max(w, text_w(name, 1.8) + 2)
        bw, bh = w + 2 * BLOCK_PAD, h + 2 * BLOCK_PAD + BLOCK_HEAD
        if x + bw > width - 12.7 and x > 12.7:
            x, y, rowh = 12.7, y + rowh + gap, 0
        ox, oy = snap(x + BLOCK_PAD), snap(y + BLOCK_PAD + BLOCK_HEAD)
        for p, (X, Y), body in bp:
            placed.append((p, (ox + X, oy + Y), body))
        boxes.append((name, x, y, x + bw, y + bh))
        x += bw + gap
        rowh = max(rowh, bh)
    return placed, y + rowh, boxes


def build_sheet(name):
    sh = Sheet(name)
    parts = sheet_parts[name]
    # keep multi-unit groups and the largest ICs first in their own row order (as listed in design.py)
    for paper, W, H in PAPERS:
        placed, bottom, boxes = pack(parts, W)
        if bottom < H - 40:
            break
    for name, x0, y0, x1, y1 in boxes:
        sh.box(name, (x0, y0), (x1, y1))
    for p, (X, Y), (bx0, by0, bx1, by1) in placed:
        pp = None
        if p.lib_id.startswith('tenoxvga2:'):
            pp = {'Reference': (X + bx0, Y + by0 - 3.2), 'Value': (X + bx0, Y + by1 + 2.6)}
        sh.symbol(p.lib_id, p.ref, p.value, footprint_of(p), (X, Y), unit=p.unit, dnp=p.dnp, prop_pos=pp,
                  fields=p.fields)
        for (x, y), d, net, _ in p.groups:
            a = (X + x, Y + y)
            if net == 'NC':
                sh.noconn(a)
                continue
            b = (a[0] + d[0] * STUB, a[1] + d[1] * STUB)
            sh.wire(a, b)
            if net in design.POWER_NETS:
                sh.power(net, b, d)
            else:
                sh.label(net, b, d, net in GLOBAL)
    return sh, paper


def title_block(title, page):
    return [S('title_block'), [S('title'), title], [S('date'), DATE], [S('rev'), '2.0-draft'],
            [S('comment'), 1, 'Auto-generated by gen/build.py from gen/design.py. Parts are auto-placed in function blocks.'],
            [S('comment'), 2, 'Nets connect by label name. Global labels go across sheets.']]


def sch_file(uuid_, paper, title, page, items, lib_ids, extra=()):
    used = sorted(set(lib_ids))
    return [S('kicad_sch'), [S('version'), 20250114], [S('generator'), 'eeschema'], [S('generator_version'), '9.0'],
            [S('uuid'), uuid_], [S('paper'), paper], title_block(title, page),
            [S('lib_symbols')] + [get_sym(l) for l in used]] + items + list(extra) + [[S('embedded_fonts'), S('no')]]


def lib_ids_of(items):
    return [find1(i, 'lib_id')[1] for i in items if i[0] == 'symbol']


os.makedirs(OUT, exist_ok=True)
pages = {}
for i, name in enumerate(SHEETS, 2):
    sh, paper = build_sheet(name)
    pages[name] = (i, paper)
    f = sch_file(FILE_UUID[name], paper, f'TenoxVGA v2 - {design.SHEET_TITLES[name]}', i, sh.items, lib_ids_of(sh.items))
    open(f'{OUT}/{name}.kicad_sch', 'w').write(dump(f) + '\n')

# root sheet
root = Sheet('root')
x = 25.4
for name in SHEETS:
    page = pages[name][0]
    root.items.append([S('sheet'), [S('at'), x, 50.8], [S('size'), 50.8, 25.4], [S('exclude_from_sim'), S('no')],
                       [S('in_bom'), S('yes')], [S('on_board'), S('yes')], [S('dnp'), S('no')],
                       [S('fields_autoplaced'), S('yes')], [S('stroke'), [S('width'), 0.1524], [S('type'), S('solid')]],
                       [S('fill'), [S('color'), 0, 0, 0, 0.0]], [S('uuid'), SHEET_UUID[name]],
                       [S('property'), 'Sheetname', design.SHEET_TITLES[name], [S('at'), x, 50.0884, 0], effects('left bottom')],
                       [S('property'), 'Sheetfile', f'{name}.kicad_sch', [S('at'), x, 76.7846, 0], effects('left top')],
                       [S('instances'), [S('project'), PROJ, [S('path'), f'/{ROOT_UUID}', [S('page'), str(page)]]]]])
    x += 76.2
root.text('TenoxVGA v2: Atari TT TT-HIGH (1280x960, 128.86 MHz ECL) to HDMI, frame-locked, about 0 lag.\n'
          'See ../DESIGN.md. ECL+ and ECL- both used (differential receiver SN65LVDS34).\n'
          'Signal path: DE-15 -> termination -> SN65LVDS34 -> ECP5 (genlock with Si5351) -> TFP410 -> HDMI.\n'
          'RP2040: USB, FPGA config (slave SPI), Si5351 control loop, EDID, diagnostics.', (25.4, 101.6), 2)
rootf = [S('kicad_sch'), [S('version'), 20250114], [S('generator'), 'eeschema'], [S('generator_version'), '9.0'],
         [S('uuid'), ROOT_UUID], [S('paper'), 'A3'], title_block('TenoxVGA v2 - TT ECL to HDMI', 1), [S('lib_symbols')]] \
    + root.items + [[S('sheet_instances'), [S('path'), '/', [S('page'), '1']]], [S('embedded_fonts'), S('no')]]
open(f'{OUT}/{PROJ}.kicad_sch', 'w').write(dump(rootf) + '\n')

# custom symbol library
libf = [S('kicad_symbol_lib'), [S('version'), 20241209], [S('generator'), 'tenoxvga2_gen'], [S('generator_version'), '1.0']]
for s in CUSTOM.values():
    s2 = copy.deepcopy(s); s2[1] = s2[1].split(':', 1)[1]
    libf.append(s2)
open(f'{OUT}/{PROJ}.kicad_sym', 'w').write(dump(libf) + '\n')
open(f'{OUT}/sym-lib-table', 'w').write(
    '(sym_lib_table\n\t(version 7)\n\t(lib (name "tenoxvga2")(type "KiCad")(uri "${KIPRJMOD}/tenoxvga2.kicad_sym")'
    '(options "")(descr "TenoxVGA v2 custom symbols"))\n)\n')
tpl = os.path.expanduser('~/Applications/KiCad/KiCad.app/Contents/SharedSupport/template/RaspberryPi-HAT/RaspberryPi-HAT.kicad_pro')
pro = json.load(open(tpl))
pro['meta']['filename'] = f'{PROJ}.kicad_pro'
pro['sheets'] = [[ROOT_UUID, 'Root']] + [[SHEET_UUID[n], design.SHEET_TITLES[n]] for n in SHEETS]
pro.get('text_variables', {}).clear()
json.dump(pro, open(f'{OUT}/{PROJ}.kicad_pro', 'w'), indent=2)

# intended netlist for verification
want = {}
for sh in SHEETS:
    for p in sheet_parts[sh]:
        if p.prefix.startswith('#'):
            continue
        for _, _, net, pins in p.groups:
            for q in pins:
                want[(p.ref, q['num'])] = net
json.dump({f'{k[0]}.{k[1]}': v for k, v in want.items()}, open(f'{HERE}/want.json', 'w'), indent=0)
for name in SHEETS:
    print(f'{name:10s} page {pages[name][0]} {pages[name][1]:3s} parts={len([p for p in sheet_parts[name] if not p.prefix.startswith("#")])}')
print('global nets:', len(GLOBAL), 'nets:', len(net_pins))
for w in WARN:
    print('WARN', w)
for m in design.NO_LCSC:
    print('NO LCSC part number:', m)
