# Custom symbols: ECP5 LFE5U-25F-6TG144C (from Lattice pinout CSV), SN65LVDS34D, TPD12S016PW
import csv, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from sexp import Sym as S

LIB = 'tenoxvga2'
FONT = [S('effects'), [S('font'), [S('size'), 1.27, 1.27]]]


def _prop(name, val, x=0, y=0, hide=False):
    eff = [S('effects'), [S('font'), [S('size'), 1.27, 1.27]]]
    if hide:
        eff.append([S('hide'), S('yes')])
    return [S('property'), name, val, [S('at'), x, y, 0], eff]


def _pin(ptype, x, y, ang, name, num, length=2.54):
    return [S('pin'), S(ptype), S('line'), [S('at'), x, y, ang], [S('length'), length],
            [S('name'), name, FONT], [S('number'), num, FONT]]


def g(v):
    return round(v / 2.54) * 2.54


def box_unit(symname, unit, left, right, width=None):
    """left/right: list of (ptype, name, num). Returns sub-symbol list."""
    n = max(len(left), len(right), 1)
    maxname = max([len(p[1]) for p in left + right] + [4])
    w = width or g(max(20.32, maxname * 2 * 1.0 + 7.62))
    if (w / 2.54) % 2:
        w += 2.54
    h = (n + 1) * 2.54
    top = g(h / 2)
    items = [S('symbol'), f'{symname}_{unit}_1',
             [S('rectangle'), [S('start'), -w / 2, top], [S('end'), w / 2, top - h],
              [S('stroke'), [S('width'), 0.254], [S('type'), S('default')]],
              [S('fill'), [S('type'), S('background')]]]]
    for i, (t, nm, num) in enumerate(left):
        items.append(_pin(t, -w / 2 - 2.54, top - 2.54 * (i + 1), 0, nm, num))
    for i, (t, nm, num) in enumerate(right):
        items.append(_pin(t, w / 2 + 2.54, top - 2.54 * (i + 1), 180, nm, num))
    return items


def symbol(name, units, ref='U', value=None, fp='', ds='', desc=''):
    s = [S('symbol'), f'{LIB}:{name}', [S('pin_names'), [S('offset'), 1.016]],
         [S('exclude_from_sim'), S('no')], [S('in_bom'), S('yes')], [S('on_board'), S('yes')],
         _prop('Reference', ref, 0, 2.54), _prop('Value', value or name, 0, -2.54),
         _prop('Footprint', fp, hide=True), _prop('Datasheet', ds, hide=True),
         _prop('Description', desc, hide=True)]
    for u, (l, r) in enumerate(units, 1):
        s.append(box_unit(name, u, l, r))
    return s


# ---------------- ECP5 ----------------
def ecp5(csvpath):
    rows = [r for r in csv.reader(open(csvpath)) if r and r[0] and not r[0].startswith('#')]
    hdr = rows[0]
    ti = hdr.index('TQFP144')
    pins = {}
    for r in rows[1:]:
        if r[ti] in ('-', ''):
            continue
        pins.setdefault(int(r[ti]), r)
    assert sorted(pins) == list(range(1, 145)), 'TQFP144 pin list incomplete'
    info = {}
    for n, r in pins.items():
        f, dual = r[1], r[3]
        if n == 32:
            f = 'GND'  # rev 2.1 of the 12F pinout: pin 32 is GND (25F file says VSSIO6)
        if f.startswith('VSSIO'):
            f = 'GND'
        nm = f if dual in ('-', '') else f'{f}/{dual}'
        if f.startswith(('VCC', 'GND')):
            t = 'power_in'
        elif f == 'NC':
            t = 'no_connect'
        elif f in ('TDO',):
            t = 'output'
        elif f in ('CCLK', 'PROGRAMN', 'CFG_0', 'CFG_1', 'CFG_2', 'TDI', 'TCK', 'TMS'):
            t = 'input'
        elif f in ('INITN', 'DONE'):
            t = 'open_collector'
        else:
            t = 'bidirectional'
        info[n] = (t, nm)

    def io(rng):
        return [(info[n][0], info[n][1], str(n)) for n in rng if info[n][0] not in ('power_in', 'no_connect')]

    def split(lst):
        h = (len(lst) + 1) // 2
        return lst[:h], lst[h:]

    u1 = split(io(range(1, 38)))      # banks 7, 6
    u2 = split(io(range(39, 65)))     # bank 8, config, JTAG
    u3 = split(io(range(67, 109)))    # banks 3, 2
    u4 = split(io(range(110, 145)))   # banks 1, 0
    pw = [(info[n][0], info[n][1], str(n)) for n in range(1, 145) if info[n][0] in ('power_in', 'no_connect')]
    pos = sorted([p for p in pw if p[1].startswith('VCC')], key=lambda p: (p[1], int(p[2])))
    neg = sorted([p for p in pw if not p[1].startswith('VCC')], key=lambda p: (p[1], int(p[2])))
    s = symbol('LFE5U-25F-6TG144C', [u1, u2, u3, u4, (pos, neg)], value='LFE5U-25F-6TG144C',
               fp='Package_QFP:TQFP-144_20x20mm_P0.5mm',
               ds='https://www.latticesemi.com/ECP5',
               desc='Lattice ECP5 FPGA, 24k LUT, TQFP-144. Pinout from Lattice FPGA-SC-02033 (ECP5U-25).')
    return s, info


def lvds34():
    L = [('input', '1A', '8'), ('input', '1B', '7'), ('input', '2A', '6'), ('input', '2B', '5')]
    R = [('power_in', 'VCC', '1'), ('output', '1Y', '2'), ('output', '2Y', '3'), ('power_in', 'GND', '4')]
    return symbol('SN65LVDS34D', [(L, R)], fp='Package_SO:SOIC-8_3.9x4.9mm_P1.27mm',
                  ds='https://www.ti.com/lit/ds/symlink/sn65lvds34.pdf',
                  desc='Dual LVDS receiver, -4..5 V common mode, 3.3 V')


def tpd12s016():
    L = [('bidirectional', 'CEC_A', '1'), ('bidirectional', 'SCL_A', '2'), ('bidirectional', 'SDA_A', '3'),
         ('output', 'HPD_A', '4'), ('input', 'LS_OE', '5'), ('power_in', 'GND', '6'),
         ('bidirectional', 'CEC_B', '7'), ('bidirectional', 'SCL_B', '8'), ('bidirectional', 'SDA_B', '9'),
         ('input', 'HPD_B', '10'), ('power_in', 'VCC5V', '11'), ('input', 'CT_HPD', '12')]
    R = [('power_in', 'VCCA', '24'), ('passive', 'D2+', '23'), ('passive', 'D2-', '22'),
         ('passive', 'D1+', '21'), ('passive', 'D1-', '20'), ('power_in', 'GND', '19'),
         ('passive', 'D0+', '18'), ('passive', 'D0-', '17'), ('passive', 'CLK+', '16'),
         ('passive', 'CLK-', '15'), ('power_in', 'GND', '14'), ('power_out', '5V_OUT', '13')]
    return symbol('TPD12S016PW', [(L, R)], fp='Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm',
                  ds='https://www.ti.com/lit/ds/symlink/tpd12s016.pdf',
                  desc='HDMI companion: ESD, DDC/HPD level shift, 5 V load switch')
