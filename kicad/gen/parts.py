# LCSC (JLCPCB assembly) part numbers and manufacturer part numbers.
# Looked up 2026-12-30 (jlcsearch.tscircuit.com, a JLCPCB parts index). Stock changes: check
# again before ordering. Passives: JLC "basic" parts where possible (no extra setup fee).
# annotate() puts them into hidden symbol fields LCSC and MPN; the BOM is made from those.
import re

# (kind, value, package) -> (LCSC, MPN)
PASSIVE = {
    ('R', '0', '0402'): ('C17168', '0402WGF0000TCE'),
    ('R', '10', '0402'): ('C25077', '0402WGF100JTCE'),
    ('R', '22', '0402'): ('C25092', '0402WGF220JTCE'),
    ('R', '27', '0402'): ('C2909343', 'FRC0402F27R0TS'),
    ('R', '33', '0402'): ('C25105', '0402WGF330JTCE'),
    ('R', '47', '0402'): ('C137973', 'RC0402FR-0747RL'),
    ('R', '100', '0402'): ('C25076', '0402WGF1000TCE'),
    ('R', '120', '0402'): ('C25079', '0402WGF1200TCE'),
    ('R', '200', '0402'): ('C25087', '0402WGF2000TCE'),
    ('R', '270', '0402'): ('C163474', 'RC0402FR-07270RL'),
    ('R', '330', '0402'): ('C25104', '0402WGF3300TCE'),
    ('R', '510', '0402'): ('C25123', '0402WGF5100TCE'),
    ('R', '1k', '0402'): ('C11702', '0402WGF1001TCE'),
    ('R', '1.1k', '0402'): ('C25860', '0402WGF1101TCE'),
    ('R', '4.7k', '0402'): ('C25900', '0402WGF4701TCE'),
    ('R', '5.1k', '0402'): ('C25905', '0402WGF5101TCE'),
    ('R', '10k', '0402'): ('C25744', '0402WGF1002TCE'),
    ('R', '20k', '0402'): ('C25765', '0402WGF2002TCE'),
    ('R', '100k', '0402'): ('C25741', '0402WGF1003TCE'),
    ('R', '120k', '0402'): ('C2909314', 'FRC0402F1203TS'),
    ('R', '453k', '0402'): ('C27009', '0402WGF4533TCE'),
    ('R', '102k', '0402'): ('C26991', '0402WGF1023TCE'),
    ('R', '300', '0603'): ('C23025', '0603WAF3000T5E'),
    ('C', '100n', '0402'): ('C1525', 'CL05B104KO5NNNC'),      # 16 V X7R
    ('C', '10n', '0402'): ('C15195', 'CL05B103KB5NNNC'),      # 50 V X7R
    ('C', '15p', '0402'): ('C1548', '0402CG150J500NT'),       # 50 V C0G
    ('C', '22p', '0402'): ('C1555', '0402CG220J500NT'),       # 50 V C0G
    ('C', '6.8p', '0402'): ('C189470', 'CC0402CRNPO9BN6R8'),  # 50 V NP0
    ('C', '1u', '0402'): ('C52923', 'CL05A105KA5NQNC'),       # 25 V X5R
    ('C', '10u', '0805'): ('C15850', 'CL21A106KAYNNNE'),      # 25 V X5R
    ('C', '1u', '0805'): ('C28323', 'CL21B105KBFNNNE'),       # 50 V X7R
    ('C', '2.2u', '0805'): ('C377773', 'CL21A225KBQNNNE'),    # 50 V X5R
    ('C', '22u', '0805'): ('C45783', 'CL21A226MAQNNNE'),      # 25 V X5R
    ('C', '4.7u', '0805'): ('C1779', 'CL21A475KAQNNNE'),      # 25 V X5R
}

# value -> (LCSC, MPN). '' = not stocked at LCSC (see REVIEW.md).
PART = {
    'LFE5U-25F-6TG144C': ('', 'LFE5U-25F-6TG144C'),   # not at LCSC: JLC global sourcing (Mouser)
    'TFP410PAP': ('C1543847', 'TFP410PAP'),
    'TPD12S016PW': ('C201665', 'TPD12S016PWR'),
    'SN65LVDS34D': ('C2652873', 'SN65LVDS34DR'),        # low stock: check
    'RP2040': ('C2040', 'RP2040'),
    'W25Q16JVSS': ('C131025', 'W25Q16JVSSIQ'),
    'Si5351A-B-GT': ('C504891', 'SI5351A-B-GTR'),
    'TLV62569DBV': ('C141836', 'TLV62569DBVR'),
    'TLV75518PDBV': ('C2877863', 'TLV75518PDBVR'),
    'ME6211C25M5G-N': ('C194395', 'ME6211C25M5G-N'),
    'TPS60400DBV': ('C9839', 'TPS60400DBVR'),
    'USBLC6-2SC6': ('C7519', 'USBLC6-2SC6'),
    '74LVC2G17': ('C50714', 'SN74LVC2G17DCKR'),
    'ESD9B5.0ST5G': ('C111566', 'ESD9B5.0ST5G'),
    'TPD1E01B04DPY': ('C5123461', 'TPD1E01B04DPYT'),
    'APS6404L-3SQR-SN': ('C5333729', 'APS6404L-3SQR-SN'),  # 60 Hz frame buffer
    '12MHz ABM8-272-T3': ('C20625731', 'ABM8-272-T3'),
    '25MHz 8pF': ('C1985843', 'NX3225SA-25.000MHz-STD-CRS-2'),
    '750mA': ('C7542951', '1206L075/16NR'),
    'SMF5V0A': ('C1972946', 'SMF5V0A-E3-08'),           # Vishay, KiCad symbol + D_SMF footprint
    'BAT54WS': ('C124205', 'BAT54WS-7-F'),
    '120R@100MHz': ('C14709', 'BLM18PG121SN1D'),
    'USB-C': ('C165948', 'TYPE-C-31-M-12'),
    'HDMI': ('C916313', '2086581001'),
    'TT video (DE-15 male)': ('C77842', 'DS1038-15MBNSIA74-0CC'),  # footprint checked vs drawing 2027-01-01
    'BOOTSEL': ('C2886894', 'TL3342F260QG'),
    'MODE': ('C2886894', 'TL3342F260QG'),
}
INDUCTOR_2U2 = ('C5832372', 'FTC252012S2R2MBCA')   # 2.2 uH 1008, Isat 3 A
LED = ('C2286', 'KT-0603R')                        # red 0603


def lookup(p):
    pkg = re.search(r'_(\d{4})_\d{4}Metric', p.fp)
    pkg = pkg.group(1) if pkg else ''
    if p.lib_id == 'Device:R':
        return PASSIVE.get(('R', p.value.split()[0], pkg))
    if p.lib_id == 'Device:C':
        return PASSIVE.get(('C', p.value.split()[0], pkg))
    if p.lib_id == 'Device:L' and p.value == '2.2u':
        return INDUCTOR_2U2
    if p.lib_id == 'Device:LED':
        return LED
    return PART.get(p.value)


def annotate(sheets):
    """Set fields LCSC and MPN. Parts with no entry (test pads, jumpers, DNP headers) get none."""
    missing = []
    for parts in sheets.values():
        for p in parts:
            r = lookup(p)
            if r:
                p.fields['LCSC'], p.fields['MPN'] = r
            elif not p.dnp and p.prefix not in ('TP', 'JP'):
                missing.append(f'{p.value} ({p.fp})')
    return missing
