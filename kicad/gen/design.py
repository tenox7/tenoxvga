# TenoxVGA v2 netlist. Each part: lib_id, value, footprint, {pin_number: net}. 'NC' = no connect.
R0402 = 'Resistor_SMD:R_0402_1005Metric'
C0402 = 'Capacitor_SMD:C_0402_1005Metric'
C0805 = 'Capacitor_SMD:C_0805_2012Metric'
POWER_NETS = {'GND', '+3V3', '+5V', '+1V1', '+2V5', '-5V', 'VBUS'}


class Part:
    def __init__(self, prefix, lib_id, value, fp, pins, unit=1, dnp=False, fields=None, group=None):
        self.prefix, self.lib_id, self.value, self.fp = prefix, lib_id, value, fp
        self.pins, self.unit, self.dnp = pins, unit, dnp
        self.fields = fields or {}
        self.group = group  # parts with same group share a reference (multi-unit)
        self.ref = None


def R(v, a, b, dnp=False, fp=R0402):
    return Part('R', 'Device:R', v, fp, {'1': a, '2': b}, dnp=dnp)


def C(v, a, b='GND', dnp=False):
    big = v.endswith('u') and float(v[:-1]) >= 4.7
    return Part('C', 'Device:C', v, C0805 if big else C0402, {'1': a, '2': b}, dnp=dnp)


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
P.append(Part('J', 'Connector:USB_C_Receptacle_USB2.0_16P', 'USB-C', 'Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12',
              {'A1': 'GND', 'A4': 'VBUS', 'A5': 'CC1', 'B5': 'CC2', 'A6': 'USB_DP_C', 'B6': 'USB_DP_C',
               'A7': 'USB_DM_C', 'B7': 'USB_DM_C', 'A8': 'NC', 'B8': 'NC', 'SH': 'GND'}))
P += [R('5.1k', 'CC1', 'GND'), R('5.1k', 'CC2', 'GND')]
P.append(Part('U', 'Power_Protection:USBLC6-2SC6', 'USBLC6-2SC6', 'Package_TO_SOT_SMD:SOT-23-6',
              {'1': 'USB_DP_C', '6': 'USB_DP_C', '3': 'USB_DM_C', '4': 'USB_DM_C', '5': 'VBUS', '2': 'GND'}))
P.append(Part('F', 'Device:Polyfuse', '500mA', 'Fuse:Fuse_1206_3216Metric', {'1': 'VBUS', '2': '+5V'}))
P += [C('10u', '+5V'), C('100n', '+5V')]
# 3.3 V buck: Vout = 0.6 * (1 + 453k/100k) = 3.32 V
P.append(Part('U', 'Regulator_Switching:TLV62569DBV', 'TLV62569DBV', 'Package_TO_SOT_SMD:SOT-23-5',
              {'1': '+5V', '2': 'GND', '3': 'SW_3V3', '4': '+5V', '5': 'FB_3V3'}))
P.append(Part('L', 'Device:L', '2.2u', 'Inductor_SMD:L_1008_2520Metric', {'1': 'SW_3V3', '2': '+3V3'}))
P += [R('453k', '+3V3', 'FB_3V3'), R('100k', 'FB_3V3', 'GND'), C('22p', '+3V3', 'FB_3V3'),
      C('10u', '+5V'), C('22u', '+3V3')]
# 1.1 V buck: Vout = 0.6 * (1 + 100k/120k) = 1.10 V
# EN from +3V3: VCCIO (3.3 V) comes up before VCC (1.1 V), per Lattice FPGA-TN-02038 section 4
P.append(Part('U', 'Regulator_Switching:TLV62569DBV', 'TLV62569DBV', 'Package_TO_SOT_SMD:SOT-23-5',
              {'1': '+3V3', '2': 'GND', '3': 'SW_1V1', '4': '+5V', '5': 'FB_1V1'}))
P.append(Part('L', 'Device:L', '2.2u', 'Inductor_SMD:L_1008_2520Metric', {'1': 'SW_1V1', '2': '+1V1'}))
P += [R('100k', '+1V1', 'FB_1V1'), R('120k', 'FB_1V1', 'GND'), C('22p', '+1V1', 'FB_1V1'),
      C('10u', '+5V'), C('22u', '+1V1')]
# 2.5 V LDO (ECP5 VCCAUX)
P.append(Part('U', 'Regulator_Linear:TLV75525PDBV', 'TLV75525PDBV', 'Package_TO_SOT_SMD:SOT-23-5',
              {'1': '+3V3', '2': 'GND', '3': '+3V3', '5': '+2V5'}))
P += [C('1u', '+3V3'), C('1u', '+2V5')]
# -5 V inverter (ECL termination only, ~25 mA)
P.append(Part('U', 'Regulator_SwitchedCapacitor:LM2776', 'LM2776', 'Package_TO_SOT_SMD:SOT-23-6',
              {'3': '+5V', '2': 'GND', '4': 'NEG5_EN', '5': 'CFLY_P', '6': 'CFLY_N', '1': '-5V'}))
P += [C('1u', 'CFLY_P', 'CFLY_N'), C('2.2u', '+5V'), C('4.7u', '-5V'), R('100k', '+3V3', 'NEG5_EN')]
# rail sense for RP2040 ADC (board measures itself)
P += [R('10k', 'VBUS', 'SENSE_VBUS'), R('10k', 'SENSE_VBUS', 'GND'), C('100n', 'SENSE_VBUS'),
      R('10k', '+3V3', 'SENSE_NEG5'), R('20k', 'SENSE_NEG5', '-5V'), C('100n', 'SENSE_NEG5'),
      R('1k', '+1V1', 'SENSE_1V1'), C('100n', 'SENSE_1V1')]
P += [R('1k', '+3V3', 'LED_PWR_A'), LED('LED_PWR_A', v='PWR')]
SHEETS['power'] = P

# ------------------------------------------------------------------ input (TT side)
I = []
dsub = {str(n): 'NC' for n in (1, 2, 3, 6, 7, 8, 11, 12)}
dsub.update({'4': 'ECL_P_J', '15': 'ECL_N_J', '5': 'GND', '10': 'GND', '9': 'MONO_DET',
             '13': 'HSYNC_TT', '14': 'VSYNC_TT', 'SH': 'SHIELD'})
I.append(Part('J', 'Connector:DE15_Pins_HighDensity_MountingHoles', 'TT video (DE-15 male)',
              'Connector_Dsub:DSUB-15-HD_Pins_Horizontal_P2.29x1.90mm_EdgePinOffset3.03mm_Housed_MountingHolesOffset4.94mm',
              dsub))
I += [R('0', 'SHIELD', 'GND'), R('100', 'MONO_DET', 'GND')]
# ESD: bidirectional (ECL is negative)
for n in ('ECL_P_J', 'ECL_N_J', 'HSYNC_TT', 'VSYNC_TT'):
    I.append(Part('D', 'Diode:ESD9B5.0ST5G', 'ESD9B5.0ST5G', 'Diode_SMD:D_SOD-923', {'1': n, '2': 'GND'}))
# series links (rework point for a common-mode choke)
I += [R('0', 'ECL_P_J', 'ECL_P'), R('0', 'ECL_N_J', 'ECL_N')]
# termination: TTM195 copy on BOTH lines: 200R to GND + 300R to -5V = 120R to -2V
for s in ('P', 'N'):
    I += [R('200 1%', f'ECL_{s}', 'GND'), R('300 1%', f'ECL_{s}', f'TERM_{s}')]
    I.append(Part('JP', 'Jumper:SolderJumper_2_Bridged', f'TERM_{s}',
                  'Jumper:SolderJumper-2_P1.3mm_Bridged_RoundedPad1.0x1.5mm', {'1': f'TERM_{s}', '2': '-5V'}))
I.append(R('120', 'ECL_P', 'ECL_N', dnp=True))  # optional differential termination
I.append(Part('U', f'tenoxvga2:SN65LVDS34D', 'SN65LVDS34D', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm',
              {'8': 'ECL_P', '7': 'ECL_N', '2': 'VID_RX', '6': '+3V3', '5': 'GND', '3': 'NC',
               '1': '+3V3', '4': 'GND'}))
I += [C('100n', '+3V3'), C('1u', '+3V3'), R('33', 'VID_RX', 'VID')]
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
I += [TP('VID'), TP('HS_IN'), TP('VS_IN'), TP('-5V')]
SHEETS['input'] = I

# ------------------------------------------------------------------ FPGA
F = []
FP = 'Package_QFP:TQFP-144_20x20mm_P0.5mm'
ECP = 'tenoxvga2:LFE5U-25F-6TG144C'
# unit 1: banks 7/6 (TT side)
F.append(Part('U', ECP, 'LFE5U-25F-6TG144C', FP,
              {'24': 'VID', '26': 'HS_IN', '27': 'VS_IN', '37': 'PIXCLK_A'}, unit=1, group='fpga'))
# unit 2: bank 8 config + JTAG + register SPI
F.append(Part('U', ECP, 'LFE5U-25F-6TG144C', FP,
              {'54': 'CFG_SCK', '47': 'CFG_MOSI', '46': 'CFG_MISO', '48': 'CFG_CSN', '49': 'FPGA_HOLDN',
               '57': 'FPGA_PROGRAMN', '55': 'FPGA_INITN', '56': 'FPGA_DONE',
               '62': 'CFG0', '59': 'CFG1', '58': 'CFG2',
               '60': 'JTAG_TDO', '61': 'JTAG_TDI', '63': 'JTAG_TCK', '64': 'JTAG_TMS',
               '39': 'REG_SCK', '41': 'REG_MOSI', '40': 'REG_MISO', '44': 'REG_CSN', '45': 'FPGA_IRQ'},
              unit=2, group='fpga'))
# unit 3: banks 3/2 (PLL clock B, TFP410 bus)
tfp_pins = {'88': 'TFP_D0', '89': 'TFP_D1', '90': 'TFP_D2', '91': 'TFP_D3', '92': 'TFP_D4', '93': 'TFP_D5',
            '94': 'TFP_IDCK', '95': 'TFP_D6', '97': 'TFP_D7', '98': 'TFP_D8', '99': 'TFP_D9',
            '102': 'TFP_D10', '103': 'TFP_D11', '104': 'TFP_DE', '105': 'TFP_HS', '106': 'TFP_VS',
            '107': 'FPGA_LED', '69': 'PIXCLK_B'}
F.append(Part('U', ECP, 'LFE5U-25F-6TG144C', FP, tfp_pins, unit=3, group='fpga'))
# unit 4: banks 1/0 (VGA option, PSRAM option, REFCLK)
F.append(Part('U', ECP, 'LFE5U-25F-6TG144C', FP,
              {'110': 'VGA_R', '111': 'VGA_G', '112': 'VGA_B', '113': 'VGA_HS', '114': 'VGA_VS',
               '115': 'PS_CLK', '116': 'PS_CS', '117': 'PS_D0', '118': 'PS_D1', '119': 'PS_D2', '120': 'PS_D3',
               '128': 'REFCLK'}, unit=4, group='fpga'))
# unit 5: power (filled by build from pin names)
F.append(Part('U', ECP, 'LFE5U-25F-6TG144C', FP, {'@power': True}, unit=5, group='fpga'))
F.append(FB('+2V5', 'VCCAUX'))
F += [C('10u', 'VCCAUX')] + decap('VCCAUX', 4)
F += [C('10u', '+1V1') for _ in range(3)] + decap('+1V1', 6)
F += [C('10u', '+3V3') for _ in range(4)] + decap('+3V3', 9)
# config straps: SSPI = CFG[2:0] = 001 (Lattice FPGA-TN-02039 Table 4.6)
F += [R('4.7k', '+3V3', 'CFG0'), R('330', 'CFG1', 'GND'), R('330', 'CFG2', 'GND'),
      R('4.7k', '+3V3', 'CFG_CSN'), R('4.7k', '+3V3', 'FPGA_HOLDN'), R('1k', '+3V3', 'CFG_SCK'),
      R('4.7k', '+3V3', 'FPGA_PROGRAMN'), R('4.7k', '+3V3', 'FPGA_INITN'), R('4.7k', '+3V3', 'FPGA_DONE')]
# JTAG (Lattice FPGA-TN-02038 Table 6.1)
F += [R('4.7k', '+3V3', 'JTAG_TDI'), R('4.7k', '+3V3', 'JTAG_TMS'), R('4.7k', '+3V3', 'JTAG_TDO'),
      R('4.7k', 'JTAG_TCK', 'GND')]
F.append(Part('J', 'Connector_Generic:Conn_01x06', 'JTAG', 'Connector_PinHeader_1.27mm:PinHeader_1x06_P1.27mm_Vertical',
              {'1': '+3V3', '2': 'JTAG_TCK', '3': 'JTAG_TDI', '4': 'JTAG_TDO', '5': 'JTAG_TMS', '6': 'GND'}, dnp=True))
F += [R('1k', 'FPGA_LED', 'LED_F_A'), LED('LED_F_A', v='FPGA')]
# PSRAM option: 60 Hz fallback frame buffer
F.append(Part('U', 'Memory_RAM:APS6404L-3SQRx-SN', 'APS6404L-3SQR-SN', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm',
              {'1': 'PS_CS', '6': 'PS_CLK', '5': 'PS_D0', '2': 'PS_D1', '3': 'PS_D2', '7': 'PS_D3',
               '8': '+3V3', '4': 'GND'}, dnp=True))
F += [C('100n', '+3V3', dnp=True), R('10k', '+3V3', 'PS_CS', dnp=True)]
SHEETS['fpga'] = F

# ------------------------------------------------------------------ clock + MCU
M = []
M.append(Part('U', 'Oscillator:Si5351A-B-GT', 'Si5351A-B-GT', 'Package_SO:MSOP-10_3x3mm_P0.5mm',
              {'1': 'VDD_CLK', '7': 'VDD_CLK', '8': 'GND', '2': 'XT25_A', '3': 'XT25_B',
               '4': 'CLK_SCL', '5': 'CLK_SDA', '10': 'CLK0', '6': 'CLK2', '9': 'CLK1'}))
M.append(Part('Y', 'Device:Crystal_GND24', '25MHz 8pF', 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm',
              {'1': 'XT25_A', '3': 'XT25_B', '2': 'GND', '4': 'GND'}))
M += [FB('+3V3', 'VDD_CLK'), C('10u', 'VDD_CLK'), C('100n', 'VDD_CLK'), C('100n', 'VDD_CLK'),
      R('4.7k', '+3V3', 'CLK_SCL'), R('4.7k', '+3V3', 'CLK_SDA'),
      R('33', 'CLK0', 'PIXCLK_A'), R('33', 'CLK2', 'PIXCLK_B'), R('33', 'CLK1', 'REFCLK')]
gp = {0: 'UART_TX', 1: 'UART_RX', 2: 'CFG_SCK_R', 3: 'CFG_MOSI', 4: 'CFG_MISO', 5: 'CFG_CSN',
      6: 'FPGA_PROGRAMN', 7: 'FPGA_INITN', 8: 'FPGA_DONE', 9: 'TFP_PDN',
      10: 'REG_SCK', 11: 'REG_MOSI', 12: 'REG_MISO', 13: 'REG_CSN', 14: 'FPGA_IRQ', 15: 'TFP_MSEN',
      16: 'CLK_SDA', 17: 'CLK_SCL', 18: 'DDC_SDA', 19: 'DDC_SCL',
      20: 'HDMI_HPD', 21: 'HDMI_CT_HPD', 22: 'HDMI_LS_OE', 23: 'BTN', 24: 'LED_LOCK', 25: 'LED_STAT',
      26: 'SENSE_1V1', 27: 'NEG5_EN', 28: 'SENSE_NEG5', 29: 'SENSE_VBUS'}
GPIO_PIN = {0: '2', 1: '3', 2: '4', 3: '5', 4: '6', 5: '7', 6: '8', 7: '9', 8: '11', 9: '12', 10: '13',
            11: '14', 12: '15', 13: '16', 14: '17', 15: '18', 16: '27', 17: '28', 18: '29', 19: '30',
            20: '31', 21: '32', 22: '34', 23: '35', 24: '36', 25: '37', 26: '38', 27: '39', 28: '40', 29: '41'}
rp = {GPIO_PIN[k]: v for k, v in gp.items()}
rp.update({'1': '+3V3', '23': '+1V1_MCU', '45': '+1V1_MCU', '44': '+3V3', '48': '+3V3', '43': '+3V3',
           '19': 'GND', '57': 'GND', '20': 'XT12_IN', '21': 'XT12_OUT', '24': 'SWCLK', '25': 'SWDIO',
           '26': 'RUN', '46': 'USB_DM_R', '47': 'USB_DP_R', '56': 'QSPI_SS', '52': 'QSPI_SCLK',
           '53': 'QSPI_SD0', '55': 'QSPI_SD1', '54': 'QSPI_SD2', '51': 'QSPI_SD3'})
M.append(Part('U', 'MCU_RaspberryPi:RP2040', 'RP2040', 'Package_DFN_QFN:QFN-56-1EP_7x7mm_P0.4mm_EP3.2x3.2mm', rp))
M += decap('+3V3', 6) + [C('10u', '+3V3'), C('1u', '+3V3'), C('1u', '+1V1_MCU')] + decap('+1V1_MCU', 2)
M.append(Part('Y', 'Device:Crystal_GND24', '12MHz', 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm',
              {'1': 'XT12_IN', '3': 'XT12_X', '2': 'GND', '4': 'GND'}))
M += [R('1k', 'XT12_OUT', 'XT12_X'), C('15p', 'XT12_IN'), C('15p', 'XT12_X')]
M += [R('27', 'USB_DP_R', 'USB_DP_C'), R('27', 'USB_DM_R', 'USB_DM_C'), R('33', 'CFG_SCK_R', 'CFG_SCK')]
M += [R('10k', '+3V3', 'RUN'), TP('RUN')]
M.append(Part('U', 'Memory_Flash:W25Q16JVSS', 'W25Q16JVSS', 'Package_SO:SOIC-8_5.3x5.3mm_P1.27mm',
              {'1': 'QSPI_SS', '6': 'QSPI_SCLK', '5': 'QSPI_SD0', '2': 'QSPI_SD1', '3': 'QSPI_SD2',
               '7': 'QSPI_SD3', '8': '+3V3', '4': 'GND'}))
M += [C('100n', '+3V3'), R('1k', 'QSPI_SS', 'BOOT_SW')]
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
tfp = {'1': '+3V3', '18': 'PVDD_TFP', '23': 'TVDD_TFP', '16': 'GND', '17': 'GND', '20': 'GND', '65': 'GND',
       '2': 'TFP_DE', '4': 'TFP_HS', '5': 'TFP_VS', '57': 'TFP_IDCK', '56': 'GND',
       '3': '+3V3', '6': 'GND', '7': 'GND', '8': 'GND', '9': '+3V3', '10': 'TFP_PDN', '11': 'TFP_MSEN',
       '13': 'GND', '14': 'GND', '15': 'GND', '19': 'TFADJ', '34': 'GND', '35': 'GND',
       '25': 'TMDS_D0_P', '24': 'TMDS_D0_N', '28': 'TMDS_D1_P', '27': 'TMDS_D1_N',
       '31': 'TMDS_D2_P', '30': 'TMDS_D2_N', '22': 'TMDS_CK_P', '21': 'TMDS_CK_N'}
for i, p in enumerate([63, 62, 61, 60, 59, 58, 55, 54, 53, 52, 51, 50]):
    tfp[str(p)] = f'TFP_D{i}'
for p in range(36, 48):
    tfp[str(p)] = 'GND'  # DATA[23:12] unused in 12-bit mode
H.append(Part('U', 'Video:TFP410PAP', 'TFP410PAP',
              'Package_QFP:Texas_TQFP-64-1EP_10x10mm_P0.5mm_EP8x8mm_Mask5x5mm_ThermalVias', tfp))
H += [FB('+3V3', 'PVDD_TFP'), C('10u', 'PVDD_TFP'), C('100n', 'PVDD_TFP'),
      FB('+3V3', 'TVDD_TFP'), C('10u', 'TVDD_TFP'), C('100n', 'TVDD_TFP'), C('100n', 'TVDD_TFP'),
      C('10u', '+3V3')] + decap('+3V3', 3)
H += [R('510 1%', 'TFADJ', 'TVDD_TFP'), R('10k', '+3V3', 'TFP_PDN'), R('5.1k', '+3V3', 'TFP_MSEN')]
H.append(Part('U', 'tenoxvga2:TPD12S016PW', 'TPD12S016PW', 'Package_SO:TSSOP-24_4.4x7.8mm_P0.65mm',
              {'24': '+3V3', '11': '+5V', '6': 'GND', '14': 'GND', '19': 'GND', '13': 'HDMI_5V',
               '12': 'HDMI_CT_HPD', '5': 'HDMI_LS_OE', '4': 'HDMI_HPD', '10': 'HDMI_HPD_B',
               '2': 'DDC_SCL', '3': 'DDC_SDA', '8': 'HDMI_SCL', '9': 'HDMI_SDA', '1': 'NC', '7': 'HDMI_CEC',
               '23': 'TMDS_D2_P', '22': 'TMDS_D2_N', '21': 'TMDS_D1_P', '20': 'TMDS_D1_N',
               '18': 'TMDS_D0_P', '17': 'TMDS_D0_N', '16': 'TMDS_CK_P', '15': 'TMDS_CK_N'}))
H += [C('100n', '+3V3'), C('100n', '+5V'), C('100n', 'HDMI_5V'),
      R('10k', '+3V3', 'HDMI_CT_HPD'), R('10k', '+3V3', 'HDMI_LS_OE')]
H.append(Part('J', 'Connector:HDMI_A', 'HDMI', 'Connector_Video:HDMI_A_Molex_208658-1001_Horizontal',
              {'1': 'TMDS_D2_P', '3': 'TMDS_D2_N', '4': 'TMDS_D1_P', '6': 'TMDS_D1_N', '7': 'TMDS_D0_P',
               '9': 'TMDS_D0_N', '10': 'TMDS_CK_P', '12': 'TMDS_CK_N', '2': 'GND', '5': 'GND', '8': 'GND',
               '11': 'GND', '17': 'GND', '13': 'HDMI_CEC', '14': 'NC', '15': 'HDMI_SCL', '16': 'HDMI_SDA',
               '18': 'HDMI_5V', '19': 'HDMI_HPD_B', 'SH': 'GND'}))
# VGA option (not fitted): 270R into 75R = 0.7 V from 3.3 V
H += [R('270', 'VGA_R', 'VGA_R_O', dnp=True), R('270', 'VGA_G', 'VGA_G_O', dnp=True),
      R('270', 'VGA_B', 'VGA_B_O', dnp=True), R('47', 'VGA_HS', 'VGA_HS_O', dnp=True),
      R('47', 'VGA_VS', 'VGA_VS_O', dnp=True)]
H.append(Part('J', 'Connector_Generic:Conn_01x06', 'VGA option', 'Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical',
              {'1': 'VGA_R_O', '2': 'VGA_G_O', '3': 'VGA_B_O', '4': 'VGA_HS_O', '5': 'VGA_VS_O', '6': 'GND'}, dnp=True))
SHEETS['hdmi'] = H

SHEET_TITLES = {'power': 'Power (USB-C, 3.3/1.1/2.5 V, -5 V)', 'input': 'TT input (ECL receiver, sync)',
                'fpga': 'FPGA ECP5', 'clock_mcu': 'Clock (Si5351) and MCU (RP2040)', 'hdmi': 'HDMI out (TFP410)'}
