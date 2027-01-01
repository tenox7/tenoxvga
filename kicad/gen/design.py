# TenoxVGA v2 netlist. Each part: lib_id, value, footprint, {pin_number: net}. 'NC' = no connect.
R0402 = 'Resistor_SMD:R_0402_1005Metric'
C0402 = 'Capacitor_SMD:C_0402_1005Metric'
C0805 = 'Capacitor_SMD:C_0805_2012Metric'
R0603 = 'Resistor_SMD:R_0603_1608Metric'
POWER_NETS = {'GND', '+3V3', '+5V', '+1V1', '+1V8', '+2V5', '-5V', 'VBUS'}


_BLOCK = ['']


def block(name):
    """Start a function block: the next parts are drawn together in one titled box."""
    _BLOCK[0] = name


class Part:
    def __init__(self, prefix, lib_id, value, fp, pins, unit=1, dnp=False, fields=None, group=None):
        self.block = _BLOCK[0]
        self.prefix, self.lib_id, self.value, self.fp = prefix, lib_id, value, fp
        self.pins, self.unit, self.dnp = pins, unit, dnp
        self.fields = fields or {}
        self.group = group  # parts with same group share a reference (multi-unit)
        self.ref = None


def R(v, a, b, dnp=False, fp=R0402):
    return Part('R', 'Device:R', v, fp, {'1': a, '2': b}, dnp=dnp)


def C(v, a, b='GND', dnp=False, fp=None, volt=None):
    big = v.endswith('u') and float(v[:-1]) >= 4.7
    return Part('C', 'Device:C', v, fp or (C0805 if big else C0402), {'1': a, '2': b}, dnp=dnp,
                fields={'Voltage': volt} if volt else None)


def FB(a, b, v='120R@100MHz'):
    return Part('FB', 'Device:FerriteBead_Small', v, 'Inductor_SMD:L_0603_1608Metric', {'1': a, '2': b})


def LED(a, k='GND', v='LED'):
    return Part('D', 'Device:LED', v, 'LED_SMD:LED_0603_1608Metric', {'2': a, '1': k})


def TP(net):
    return Part('TP', 'Connector:TestPoint', net, 'TestPoint:TestPoint_Pad_D1.0mm', {'1': net})


def decap(net, n, v='100n'):
    return [C(v, net) for _ in range(n)]


SHEETS = {}

# ------------------------------------------------------------------ power
P = []
block('USB-C power in: ESD, TVS, 750 mA fuse')
P.append(Part('J', 'Connector:USB_C_Receptacle_USB2.0_16P', 'USB-C', 'Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12',
              {'A1': 'GND', 'A4': 'VBUS', 'A5': 'CC1', 'B5': 'CC2', 'A6': 'USB_DP_C', 'B6': 'USB_DP_C',
               'A7': 'USB_DM_C', 'B7': 'USB_DM_C', 'A8': 'NC', 'B8': 'NC', 'SH': 'GND'}))
P += [R('5.1k', 'CC1', 'GND'), R('5.1k', 'CC2', 'GND')]
P.append(Part('U', 'Power_Protection:USBLC6-2SC6', 'USBLC6-2SC6', 'Package_TO_SOT_SMD:SOT-23-6',
              {'1': 'USB_DP_C', '6': 'USB_DP_C', '3': 'USB_DM_C', '4': 'USB_DM_C', '5': 'VBUS', '2': 'GND'}))
# VBUS TVS: hot-plug ringing vs TPD12S016 VCC5V (6 V abs max) and TPS60400 (5.5 V abs max)
P.append(Part('D', 'Diode:SMF5V0A', 'SMF5V0A', 'Diode_SMD:D_SMF', {'1': 'VBUS', '2': 'GND'}))
# fuse: 0.75 A hold (0.5 A holds only 0.39 A at 50 C; load up to 0.48 A)
P.append(Part('F', 'Device:Polyfuse', '750mA', 'Fuse:Fuse_1206_3216Metric', {'1': 'VBUS', '2': '+5V'}))
# +5V bulk: 4.7 uF per buck input (TLV62569 minimum), to keep the USB inrush low
P += [C('4.7u', '+5V'), C('100n', '+5V')]
block('3.3 V buck (TLV62569)')
# 3.3 V buck: Vout = 0.6 * (1 + 453k/102k) = 3.26 V (worst case 3.15..3.39 V, LVCMOS33 max 3.465 V)
P.append(Part('U', 'Regulator_Switching:TLV62569DBV', 'TLV62569DBV', 'Package_TO_SOT_SMD:SOT-23-5',
              {'1': '+5V', '2': 'GND', '3': 'SW_3V3', '4': '+5V', '5': 'FB_3V3'}))
P.append(Part('L', 'Device:L', '2.2u', 'Inductor_SMD:L_1008_2520Metric', {'1': 'SW_3V3', '2': '+3V3'}))
# C_FF 6.8 pF for R2 = 100k (TLV62569 datasheet 8.2.2.3). Output: 10..47 uF in total on the rail
P += [R('453k', '+3V3', 'FB_3V3'), R('102k', 'FB_3V3', 'GND'), C('6.8p', '+3V3', 'FB_3V3'),
      C('4.7u', '+5V'), C('10u', '+3V3')]
block('1.1 V buck (ECP5 core)')
# 1.1 V buck: Vout = 0.6 * (1 + 100k/120k) = 1.10 V
# EN from +3V3: VCCIO (3.3 V) comes up before VCC (1.1 V), per Lattice FPGA-TN-02038 section 4
P.append(Part('U', 'Regulator_Switching:TLV62569DBV', 'TLV62569DBV', 'Package_TO_SOT_SMD:SOT-23-5',
              {'1': '+3V3', '2': 'GND', '3': 'SW_1V1', '4': '+5V', '5': 'FB_1V1'}))
P.append(Part('L', 'Device:L', '2.2u', 'Inductor_SMD:L_1008_2520Metric', {'1': 'SW_1V1', '2': '+1V1'}))
P += [R('100k', '+1V1', 'FB_1V1'), R('120k', 'FB_1V1', 'GND'), C('6.8p', '+1V1', 'FB_1V1'),
      C('4.7u', '+5V'), C('22u', '+1V1')]
block('2.5 V LDO (ECP5 VCCAUX)')
# 2.5 V LDO (ECP5 VCCAUX)
P.append(Part('U', 'Regulator_Linear:ME6211C25M5', 'ME6211C25M5G-N', 'Package_TO_SOT_SMD:SOT-23-5',
              {'1': '+3V3', '2': 'GND', '3': '+3V3', '5': '+2V5'}))
P += [C('1u', '+3V3'), C('1u', '+2V5')]
block('1.8 V LDO (ECP5 bank 2 = TFP410 bus)')
# 1.8 V LDO (ECP5 VCCIO2: SSTL18 bus to the TFP410, see tfp410_if.v)
P.append(Part('U', 'Regulator_Linear:TLV75518PDBV', 'TLV75518PDBV', 'Package_TO_SOT_SMD:SOT-23-5',
              {'1': '+3V3', '2': 'GND', '3': '+3V3', '5': '+1V8'}))
P += [C('1u', '+3V3'), C('1u', '+1V8')]
block('-5 V inverter (ECL termination)')
# -5 V inverter (ECL termination only, ~25 mA; TPS60400: 60 mA, Rout 15R -> about -4.6 V)
P.append(Part('U', 'Regulator_SwitchedCapacitor:TPS60400DBV', 'TPS60400DBV', 'Package_TO_SOT_SMD:SOT-23-5',
              {'2': '+5V', '4': 'GND', '5': 'CFLY_P', '3': 'CFLY_N', '1': '-5V'}))
P += [C('1u', 'CFLY_P', 'CFLY_N', fp=C0805, volt='10V'), C('2.2u', '+5V', fp=C0805, volt='10V'),
      C('4.7u', '-5V', volt='10V')]
block('Rail sense (RP2040 ADC), power LED')
# rail sense for RP2040 ADC (board measures itself)
P += [R('100k', 'VBUS', 'SENSE_VBUS'), R('100k', 'SENSE_VBUS', 'GND'), C('100n', 'SENSE_VBUS'),
      R('10k', '+3V3', 'SENSE_NEG5'), R('20k', 'SENSE_NEG5', '-5V'), C('100n', 'SENSE_NEG5'),
      # clamp: -5 V comes up before +3V3, the divider alone would give -1.67 V (RP2040 min -0.5 V)
      Part('D', 'Device:D_Schottky', 'BAT54WS', 'Diode_SMD:D_SOD-323', {'1': 'SENSE_NEG5', '2': 'GND'}),
      R('1k', '+1V1', 'SENSE_1V1'), C('100n', 'SENSE_1V1')]
P += [R('1k', '+3V3', 'LED_PWR_A'), LED('LED_PWR_A', v='PWR')]
SHEETS['power'] = P

# ------------------------------------------------------------------ input (TT side)
I = []
block('TT video in (DE-15, TT side)')
dsub = {str(n): 'NC' for n in (1, 2, 3, 11, 12)}
# 6, 7, 8 = TT red/green/blue return = GND on the TT: more ground contacts for the ECL return current
dsub.update({'4': 'ECL_P_J', '15': 'ECL_N_J', '5': 'GND', '10': 'GND', '6': 'GND', '7': 'GND', '8': 'GND',
              '9': 'MONO_DET',
             '13': 'HSYNC_TT', '14': 'VSYNC_TT', 'SH': 'SHIELD'})
I.append(Part('J', 'Connector:DE15_Pins_HighDensity_MountingHoles', 'TT video (DE-15 male)',
              # Connfly DS1038 (C77842) drawing: rows 2.54 mm apart, holes 25.0 mm on the middle row
              'Connector_Dsub:DSUB-15-HD_Pins_Horizontal_P2.29x2.54mm_EdgePinOffset8.35mm_Housed_MountingHolesOffset10.89mm',
              dsub))
I += [R('0', 'SHIELD', 'GND'), R('100', 'MONO_DET', 'GND')]
block('ESD protection')
# ESD: bidirectional (ECL is negative). Video: low capacitance (TPD1E01B04 < 0.2 pF, +-3.6 V)
for n in ('ECL_P_J', 'ECL_N_J'):
    I.append(Part('D', 'Device:D_TVS', 'TPD1E01B04DPY', 'Package_SON:Texas_DPY0002A_0.6x1mm_P0.65mm',
                  {'1': n, '2': 'GND'}))
for n in ('HSYNC_TT', 'VSYNC_TT'):
    I.append(Part('D', 'Diode:ESD9B5.0ST5G', 'ESD9B5.0ST5G', 'Diode_SMD:D_SOD-923', {'1': n, '2': 'GND'}))
block('ECL termination: 200R + 300R to -5 V = 120R to -2 V, both lines')
# series links (rework point for a common-mode choke)
I += [R('0', 'ECL_P_J', 'ECL_P'), R('0', 'ECL_N_J', 'ECL_N')]
# termination: TTM195 copy on BOTH lines: 200R to GND + 300R to -5V = 120R to -2V
for s in ('P', 'N'):
    I += [R('200 1%', f'ECL_{s}', 'GND'), R('300 1%', f'ECL_{s}', f'TERM_{s}', fp=R0603)]  # 300R: ~60 mW
    I.append(Part('JP', 'Jumper:SolderJumper_2_Bridged', f'TERM_{s}',
                  'Jumper:SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm', {'1': f'TERM_{s}', '2': '-5V'}))
I.append(R('120', 'ECL_P', 'ECL_N', dnp=True))  # optional differential termination
block('Differential ECL receiver (ECL+ and ECL-)')
I.append(Part('U', f'tenoxvga2:SN65LVDS34D', 'SN65LVDS34D', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm',
              {'8': 'ECL_P', '7': 'ECL_N', '2': 'VID_RX', '6': 'GND', '5': 'GND', '3': 'NC',
               '1': '+3V3', '4': 'GND'}))  # channel 2 unused: 2A, 2B to GND
I += [C('100n', '+3V3'), C('1u', '+3V3'), R('33', 'VID_RX', 'VID')]
block('HSYNC / VSYNC: pull-up, RC, Schmitt buffer')
# sync: pull-up, series R, Schmitt buffer, series R
I += [R('10k', '+3V3', 'HSYNC_TT'), R('10k', '+3V3', 'VSYNC_TT'),
      R('100', 'HSYNC_TT', 'HS_SCH'), R('100', 'VSYNC_TT', 'VS_SCH'),
      C('22p', 'HS_SCH', dnp=True), C('22p', 'VS_SCH', dnp=True)]
I.append(Part('U', '74xGxx:74LVC2G17', '74LVC2G17', 'Package_TO_SOT_SMD:SOT-363_SC-70-6',
              {'1': 'HS_SCH', '6': 'HS_BUF'}, unit=1, group='sync'))
I.append(Part('U', '74xGxx:74LVC2G17', '74LVC2G17', 'Package_TO_SOT_SMD:SOT-363_SC-70-6',
              {'3': 'VS_SCH', '4': 'VS_BUF'}, unit=2, group='sync'))
I.append(Part('U', '74xGxx:74LVC2G17', '74LVC2G17', 'Package_TO_SOT_SMD:SOT-363_SC-70-6',
              {'2': 'GND', '5': '+3V3'}, unit=3, group='sync'))
I += [C('100n', '+3V3'), R('33', 'HS_BUF', 'HS_IN'), R('33', 'VS_BUF', 'VS_IN')]
block('Test points')
I += [TP('VID'), TP('HS_IN'), TP('VS_IN'), TP('-5V')]
SHEETS['input'] = I

# ------------------------------------------------------------------ FPGA
F = []
block('ECP5 FPGA: I/O banks')
FP = 'Package_QFP:TQFP-144_20x20mm_P0.5mm'
ECP = 'tenoxvga2:LFE5U-25F-6TG144C'
# unit 1: banks 7/6 (TT side)
F.append(Part('U', ECP, 'LFE5U-25F-6TG144C', FP,
              {'24': 'VID', '26': 'HS_IN', '28': 'VS_IN', '37': 'PIXCLK_A'}, unit=1, group='fpga'))
# unit 2: bank 8 config + JTAG + register SPI
F.append(Part('U', ECP, 'LFE5U-25F-6TG144C', FP,
              {'54': 'CFG_SCK', '47': 'CFG_MOSI', '46': 'CFG_MISO', '48': 'CFG_CSN', '49': 'FPGA_HOLDN',
               '57': 'FPGA_PROGRAMN', '55': 'FPGA_INITN', '56': 'FPGA_DONE',
               '62': 'CFG0', '59': 'CFG1', '58': 'CFG2',
               '60': 'JTAG_TDO', '61': 'JTAG_TDI', '63': 'JTAG_TCK', '64': 'JTAG_TMS',
               '39': 'REG_SCK', '41': 'REG_MOSI', '40': 'REG_MISO', '44': 'REG_CSN', '45': 'FPGA_IRQ'},
              unit=2, group='fpga'))
# unit 3: bank 3 (3.3 V: PLL clock B, LED), bank 2 (1.8 V SSTL18: TFP410 bus only).
# Bank 2 order follows the TFP410 pins (VS HS DE D0..D5 IDCK D6..D11) for short, straight traces.
# IDCK is a true/complement pair (99 = PR14A true, 97 = PR14B comp); 98 stays unused.
# Data bit to pin order is free: the bits are all the same for a 1-bit picture.
tfp_pins = {'88': 'TFP_VS', '89': 'TFP_HS', '90': 'TFP_DE', '91': 'TFP_D0', '92': 'TFP_D1', '93': 'TFP_D2',
            '94': 'TFP_D3', '95': 'TFP_D4', '97': 'TFP_IDCK_N', '99': 'TFP_IDCK_P',
            '102': 'TFP_D5', '103': 'TFP_D6', '104': 'TFP_D7', '105': 'TFP_D8', '106': 'TFP_D9',
            '107': 'TFP_D10', '108': 'TFP_D11', '72': 'FPGA_LED', '69': 'PIXCLK_B'}
F.append(Part('U', ECP, 'LFE5U-25F-6TG144C', FP, tfp_pins, unit=3, group='fpga'))
# unit 4: banks 1/0 (VGA option, PSRAM option, REFCLK)
F.append(Part('U', ECP, 'LFE5U-25F-6TG144C', FP,
              {'110': 'VGA_R', '111': 'VGA_G', '112': 'VGA_B', '113': 'VGA_HS', '114': 'VGA_VS',
               '115': 'PS_CLK', '116': 'PS_CS', '117': 'PS_D0', '118': 'PS_D1', '119': 'PS_D2', '120': 'PS_D3',
               '128': 'REFCLK'}, unit=4, group='fpga'))
block('ECP5 FPGA: power and decoupling')
# unit 5: power (filled by build from pin names)
F.append(Part('U', ECP, 'LFE5U-25F-6TG144C', FP, {'@power': {'VCCIO2': '+1V8'}}, unit=5, group='fpga'))
F.append(FB('+2V5', 'VCCAUX'))
F += [C('10u', 'VCCAUX')] + decap('VCCAUX', 4)
F += [C('10u', '+1V1') for _ in range(2)] + decap('+1V1', 6)
F += [C('10u', '+3V3')] + decap('+3V3', 9)
F += [C('10u', '+1V8'), C('1u', '+1V8'), C('100n', '+1V8')]  # VCCIO2 (pin 100): 17 fast outputs, 1 VCCIO pin
block('ECP5 config straps (slave SPI from the RP2040)')
# config straps: SSPI = CFG[2:0] = 001 (Lattice FPGA-TN-02039 Table 4.6)
F += [R('4.7k', '+3V3', 'CFG0'), R('330', 'CFG1', 'GND'), R('330', 'CFG2', 'GND'),
      R('4.7k', '+3V3', 'CFG_CSN'), R('4.7k', '+3V3', 'FPGA_HOLDN'), R('1k', '+3V3', 'CFG_SCK'),
      R('4.7k', '+3V3', 'FPGA_PROGRAMN'), R('4.7k', '+3V3', 'FPGA_INITN'), R('4.7k', '+3V3', 'FPGA_DONE')]
block('JTAG (not fitted)')
# JTAG (Lattice FPGA-TN-02038 Table 6.1)
F += [R('4.7k', '+3V3', 'JTAG_TDI'), R('4.7k', '+3V3', 'JTAG_TMS'), R('4.7k', '+3V3', 'JTAG_TDO'),
      R('4.7k', 'JTAG_TCK', 'GND')]
F.append(Part('J', 'Connector_Generic:Conn_01x06', 'JTAG', 'Connector_PinHeader_1.27mm:PinHeader_1x06_P1.27mm_Vertical',
              {'1': '+3V3', '2': 'JTAG_TCK', '3': 'JTAG_TDI', '4': 'JTAG_TDO', '5': 'JTAG_TMS', '6': 'GND'}, dnp=True))
block('FPGA LED')
F += [R('1k', 'FPGA_LED', 'LED_F_A'), LED('LED_F_A', v='FPGA')]
block('PSRAM: 60 Hz fallback frame buffer')
# PSRAM: frame buffer for the 60 Hz modes (monitors that reject 71.6 Hz). CS pull-up: CE# must
# stay high while the FPGA is not configured (APS6404L power-up: 150 us, CE# within 0.2 V of VDD).
# 1k: the ECP5 pulls its I/O down with up to 150 uA during configuration (1k x 150 uA = 0.15 V)
F.append(Part('U', 'Memory_RAM:APS6404L-3SQRx-SN', 'APS6404L-3SQR-SN', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm',
              {'1': 'PS_CS', '6': 'PS_CLK_R', '5': 'PS_D0', '2': 'PS_D1', '3': 'PS_D2', '7': 'PS_D3',
               '8': '+3V3', '4': 'GND'}))
F += [C('1u', '+3V3'), C('100n', '+3V3'), R('1k', '+3V3', 'PS_CS'),
      R('22', 'PS_CLK', 'PS_CLK_R')]  # at the FPGA pin: damps ringing on SCK (0R if not needed)
SHEETS['fpga'] = F

# ------------------------------------------------------------------ clock + MCU
M = []
block('Genlock clock synthesizer (Si5351, 25 MHz crystal)')
M.append(Part('U', 'Oscillator:Si5351A-B-GT', 'Si5351A-B-GT', 'Package_SO:MSOP-10_3x3mm_P0.5mm',
              {'1': 'VDD_CLK', '7': 'VDD_CLK', '8': 'GND', '2': 'XT25_A', '3': 'XT25_B',
               '4': 'CLK_SCL', '5': 'CLK_SDA', '10': 'CLK0', '6': 'CLK2', '9': 'CLK1'}))
M.append(Part('Y', 'Device:Crystal_GND24', '25MHz 8pF', 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm',
              {'1': 'XT25_A', '3': 'XT25_B', '2': 'GND', '4': 'GND'}))
M += [FB('+3V3', 'VDD_CLK'), C('4.7u', 'VDD_CLK'), C('100n', 'VDD_CLK'), C('100n', 'VDD_CLK'),
      R('4.7k', '+3V3', 'CLK_SCL'), R('4.7k', '+3V3', 'CLK_SDA'),
      R('10', 'CLK0', 'PIXCLK_A'), R('10', 'CLK2', 'PIXCLK_B'), R('10', 'CLK1', 'REFCLK')]  # Si5351 Rout ~ 40R
block('RP2040 MCU')
gp = {0: 'UART_TX', 1: 'UART_RX', 2: 'CFG_SCK_R', 3: 'CFG_MOSI', 4: 'CFG_MISO', 5: 'CFG_CSN',
      6: 'FPGA_PROGRAMN', 7: 'FPGA_INITN', 8: 'FPGA_DONE', 9: 'TFP_PDN',
      10: 'REG_SCK', 11: 'REG_MOSI', 12: 'REG_MISO', 13: 'REG_CSN', 14: 'FPGA_IRQ', 15: 'TFP_MSEN',
      16: 'CLK_SDA', 17: 'CLK_SCL', 18: 'DDC_SDA', 19: 'DDC_SCL',
      20: 'HDMI_HPD', 21: 'HDMI_CT_HPD', 22: 'HDMI_LS_OE', 23: 'BTN', 24: 'LED_LOCK', 25: 'LED_STAT',
      26: 'SENSE_1V1', 27: 'NC', 28: 'SENSE_NEG5', 29: 'SENSE_VBUS'}
GPIO_PIN = {0: '2', 1: '3', 2: '4', 3: '5', 4: '6', 5: '7', 6: '8', 7: '9', 8: '11', 9: '12', 10: '13',
            11: '14', 12: '15', 13: '16', 14: '17', 15: '18', 16: '27', 17: '28', 18: '29', 19: '30',
            20: '31', 21: '32', 22: '34', 23: '35', 24: '36', 25: '37', 26: '38', 27: '39', 28: '40', 29: '41'}
rp = {GPIO_PIN[k]: v for k, v in gp.items()}
rp.update({'1': '+3V3', '23': '+1V1_MCU', '45': '+1V1_MCU', '44': '+3V3', '48': '+3V3', '43': '+3V3',
           '19': 'GND', '57': 'GND', '20': 'XT12_IN', '21': 'XT12_OUT', '24': 'SWCLK', '25': 'SWDIO',
           '26': 'RUN', '46': 'USB_DM_R', '47': 'USB_DP_R', '56': 'QSPI_SS', '52': 'QSPI_SCLK',
           '53': 'QSPI_SD0', '55': 'QSPI_SD1', '54': 'QSPI_SD2', '51': 'QSPI_SD3'})
M.append(Part('U', 'MCU_RaspberryPi:RP2040', 'RP2040', 'Package_DFN_QFN:QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm', rp))
M += decap('+3V3', 8) + [C('10u', '+3V3'), C('1u', '+3V3'), C('1u', '+1V1_MCU')] + decap('+1V1_MCU', 2)
M.append(Part('Y', 'Device:Crystal_GND24', '12MHz ABM8-272-T3', 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm',
              {'1': 'XT12_IN', '3': 'XT12_X', '2': 'GND', '4': 'GND'}))
M += [R('1k', 'XT12_OUT', 'XT12_X'), C('15p', 'XT12_IN'), C('15p', 'XT12_X')]
M += [R('27', 'USB_DP_R', 'USB_DP_C'), R('27', 'USB_DM_R', 'USB_DM_C'), R('33', 'CFG_SCK_R', 'CFG_SCK')]
M += [R('10k', '+3V3', 'RUN'), TP('RUN')]
block('RP2040 boot flash')
M.append(Part('U', 'Memory_Flash:W25Q16JVSS', 'W25Q16JVSS', 'Package_SO:SOIC-8_5.3x5.3mm_P1.27mm',
              {'1': 'QSPI_SS', '6': 'QSPI_SCLK', '5': 'QSPI_SD0', '2': 'QSPI_SD1', '3': 'QSPI_SD2',
               '7': 'QSPI_SD3', '8': '+3V3', '4': 'GND'}))
M += [C('100n', '+3V3'), R('1k', 'QSPI_SS', 'BOOT_SW')]
block('Buttons, LEDs, debug header')
M.append(Part('SW', 'Switch:SW_Push', 'BOOTSEL', 'Button_Switch_SMD:SW_SPST_TL3342', {'1': 'BOOT_SW', '2': 'GND'}))
M.append(Part('SW', 'Switch:SW_Push', 'MODE', 'Button_Switch_SMD:SW_SPST_TL3342', {'1': 'BTN', '2': 'GND'}))
M += [R('10k', '+3V3', 'BTN'), C('100n', 'BTN')]
M += [R('1k', 'LED_LOCK', 'LED_LOCK_A'), LED('LED_LOCK_A', v='LOCK'),
      R('1k', 'LED_STAT', 'LED_STAT_A'), LED('LED_STAT_A', v='STAT')]
M.append(Part('J', 'Connector_Generic:Conn_01x06', 'DEBUG', 'Connector_PinHeader_1.27mm:PinHeader_1x06_P1.27mm_Vertical',
              {'1': '+3V3', '2': 'SWCLK', '3': 'SWDIO', '4': 'UART_TX', '5': 'UART_RX', '6': 'GND'}, dnp=True))
SHEETS['clock_mcu'] = M

# ------------------------------------------------------------------ HDMI out
H = []
block('HDMI transmitter (TFP410: 24-bit, low-swing 1.8 V, differential IDCK)')
tfp = {'1': '+3V3', '18': 'PVDD_TFP', '23': 'TVDD_TFP', '16': 'GND', '17': 'GND', '20': 'GND', '65': 'GND',
       '2': 'TFP_DE', '4': 'TFP_HS', '5': 'TFP_VS', '57': 'IDCKP_T', '56': 'IDCKN_T',
       '3': 'TFP_VREF', '6': 'GND', '7': 'GND', '8': 'GND', '9': '+3V3', '10': 'TFP_PDN', '11': 'TFP_MSEN',
       '13': 'GND', '14': 'TFP_DSEL', '15': '+3V3', '19': 'TFADJ', '34': 'GND', '35': 'GND',
       '25': 'TMDS_D0_P', '24': 'TMDS_D0_N', '28': 'TMDS_D1_P', '27': 'TMDS_D1_N',
       '31': 'TMDS_D2_P', '30': 'TMDS_D2_N', '22': 'TMDS_CK_P', '21': 'TMDS_CK_N'}
for i, p in enumerate([63, 62, 61, 60, 59, 58, 55, 54, 53, 52, 51, 50]):
    tfp[str(p)] = f'TFP_D{i}'
# 24-bit single-edge mode (BSEL=1, EDGE=1, DSEL=1 = differential IDCK, low swing VREF 0.86 V).
# DATA[n+12] (pin 47-n) tied to DATA[n]: one FPGA pin drives 2 inputs (1-bit picture).
for n in range(12):
    tfp[str(47 - n)] = f'TFP_D{n}'
H.append(Part('U', 'Video:TFP410PAP', 'TFP410PAP',
              'Package_QFP:Texas_TQFP-64-1EP_10x10mm_P0.5mm_EP8x8mm_Mask5x5mm_ThermalVias', tfp))
H += [FB('+3V3', 'PVDD_TFP'), C('4.7u', 'PVDD_TFP'), C('100n', 'PVDD_TFP'), C('10n', 'PVDD_TFP'),
      C('10n', 'PVDD_TFP'),
      FB('+3V3', 'TVDD_TFP'), C('4.7u', 'TVDD_TFP'), C('100n', 'TVDD_TFP'), C('100n', 'TVDD_TFP')] + decap('+3V3', 3)
H += [C('10u', '+3V3')]  # TFP410 DVDD bulk (TI 7.3.1), next to pins 1, 12, 33
# TFP410 VREF: low-swing mode, 1.8 V * 1k / 2.1k = 0.86 V (allowed 0.55..0.9 V)
H += [R('1.1k 1%', '+1V8', 'TFP_VREF'), R('1k 1%', 'TFP_VREF', 'GND'), C('100n', 'TFP_VREF')]
# IDCK pair series resistors (tune ringing at layout bring-up; 0R if not needed)
H += [R('22', 'TFP_IDCK_P', 'IDCKP_T'), R('22', 'TFP_IDCK_N', 'IDCKN_T')]
H += [R('10k', '+3V3', 'TFP_DSEL')]  # DSEL = 1: differential IDCK in 24-bit low-swing mode
H += [R('510 1%', 'TFADJ', 'TVDD_TFP'), R('10k', 'TFP_PDN', 'GND'), R('5.1k', '+3V3', 'TFP_MSEN')]  # PD low until FW
block('HDMI ESD, 5 V, HPD, DDC level shift (TPD12S016)')
H.append(Part('U', 'tenoxvga2:TPD12S016PW', 'TPD12S016PW', 'Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm',
              {'24': '+3V3', '11': 'VBUS', '6': 'GND', '14': 'GND', '19': 'GND', '13': 'HDMI_5V',
               '12': 'HDMI_CT_HPD', '5': 'HDMI_LS_OE', '4': 'HDMI_HPD', '10': 'HDMI_HPD_B',
               '2': 'DDC_SCL', '3': 'DDC_SDA', '8': 'HDMI_SCL', '9': 'HDMI_SDA', '1': 'NC', '7': 'HDMI_CEC',
               '23': 'TMDS_D2_P', '22': 'TMDS_D2_N', '21': 'TMDS_D1_P', '20': 'TMDS_D1_N',
               '18': 'TMDS_D0_P', '17': 'TMDS_D0_N', '16': 'TMDS_CK_P', '15': 'TMDS_CK_N'}))
H += [C('100n', '+3V3'), C('100n', 'VBUS'), C('100n', 'HDMI_5V'),  # VCC5V before the polyfuse: HDMI 5V >= 4.8 V
      R('10k', '+3V3', 'HDMI_CT_HPD'), R('10k', '+3V3', 'HDMI_LS_OE')]
block('HDMI connector')
H.append(Part('J', 'Connector:HDMI_A', 'HDMI', 'Connector_Video:HDMI_A_Molex_208658-1001_Horizontal',
              {'1': 'TMDS_D2_P', '3': 'TMDS_D2_N', '4': 'TMDS_D1_P', '6': 'TMDS_D1_N', '7': 'TMDS_D0_P',
               '9': 'TMDS_D0_N', '10': 'TMDS_CK_P', '12': 'TMDS_CK_N', '2': 'GND', '5': 'GND', '8': 'GND',
               '11': 'GND', '17': 'GND', '13': 'HDMI_CEC', '14': 'NC', '15': 'HDMI_SCL', '16': 'HDMI_SDA',
               '18': 'HDMI_5V', '19': 'HDMI_HPD_B', 'SH': 'GND'}))
block('VGA option (not fitted)')
# VGA option (not fitted): 270R into 75R = 0.7 V from 3.3 V
H += [R('270', 'VGA_R', 'VGA_R_O', dnp=True), R('270', 'VGA_G', 'VGA_G_O', dnp=True),
      R('270', 'VGA_B', 'VGA_B_O', dnp=True), R('47', 'VGA_HS', 'VGA_HS_O', dnp=True),
      R('47', 'VGA_VS', 'VGA_VS_O', dnp=True)]
H.append(Part('J', 'Connector_Generic:Conn_01x06', 'VGA option', 'Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical',
              {'1': 'VGA_R_O', '2': 'VGA_G_O', '3': 'VGA_B_O', '4': 'VGA_HS_O', '5': 'VGA_VS_O', '6': 'GND'}, dnp=True))
SHEETS['hdmi'] = H

SHEET_TITLES = {'power': 'Power (USB-C, 3.3/1.1/1.8/2.5 V, -5 V)', 'input': 'TT input (ECL receiver, sync)',
                'fpga': 'FPGA ECP5', 'clock_mcu': 'Clock (Si5351) and MCU (RP2040)', 'hdmi': 'HDMI out (TFP410)'}

# LCSC part numbers and MPNs (gen/parts.py) -> hidden fields LCSC, MPN in the schematic
import parts  # noqa: E402
NO_LCSC = parts.annotate(SHEETS)
