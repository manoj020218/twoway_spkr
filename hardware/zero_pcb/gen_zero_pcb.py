#!/usr/bin/env python3
"""Zero-PCB build sheet generator: Smart Two Way Speaker, slave unit v1.

Single source of truth for the perfboard layout: parts (with hole positions),
solder-side bridges (bare tinned wire) and insulated wires. Before writing the
HTML it runs a net check: hole clashes, shorts, opens, wires landing on
nothing, parts sitting on used holes. Any error stops the build.

Hole coordinates: x = 1..58 left->right, y = 1..38 top->bottom, seen from the
COMPONENT (top) side. The solder-side view is the mirror image.

Run:  python gen_zero_pcb.py   -> writes zero_pcb_layout.html next to this file
"""
import html, os, sys, math

W, H = 58, 38
pins, parts, bridges, wires, internal, bottom_parts = [], [], [], [], [], []


def pin(ref, name, x, y, net, virtual=False):
    pins.append(dict(ref=ref, pin=name, x=x, y=y, net=net, virtual=virtual))


def part(ref, kind, value, desc, **kw):
    parts.append(dict(ref=ref, kind=kind, value=value, desc=desc, **kw))


def two(ref, kind, value, desc, a, b, na, nb, pa='1', pb='2', **kw):
    pin(ref, pa, *a, na)
    pin(ref, pb, *b, nb)
    part(ref, kind, value, desc, a=a, b=b, pa=pa, pb=pb, **kw)


def br(net, *pts):
    bridges.append((net, list(pts)))


def wire(sig, net, col, a, b, note=''):
    wires.append(dict(sig=sig, net=net, col=col, a=a, b=b, note=note))


# ---------------------------------------------------------------- POWER (top-left)
pin('J1', '+12V', 2, 4, '12V_IN'); pin('J1', 'GND', 2, 6, 'GND')
part('J1', 'term', '2-pin 5.08', '12 V DC input', box=(0.1, 2.9, 2.6, 7.1), label='J1 12V IN')
two('F1', 'ptc', 'PTC 1 A', 'Resettable fuse (or 1 A fuse)', (4, 4), (6, 4), '12V_IN', 'PTC_OUT')
two('D1', 'diode', '1N5822', 'Reverse-polarity Schottky 3 A (THT for SS34)', (7, 4), (11, 4), 'PTC_OUT', '12V_P', 'A', 'K')
two('C10', 'elec', '470µF 25V', 'Input bulk', (13, 4), (13, 6), '12V_P', 'GND', '+', '-', r=0.95)
two('C11', 'cer', '100nF', 'Input decoupling', (15, 4), (15, 6), '12V_P', 'GND')
two('D2', 'diode', 'P6KE15A', 'TVS 15 V (THT for SMBJ15A), band to +12V', (17, 6), (17, 4), 'GND', '12V_P', 'A', 'K')
for n, x, y, net in (('IN+', 8, 10, '12V_P'), ('IN-', 8, 14, 'GND'), ('OUT+', 16, 10, '5V'), ('OUT-', 16, 14, 'GND')):
    pin('U1', n, x, y, net)
part('U1', 'module', 'MP1584EN buck', 'Buck 12 V -> 5.10 V (set before load!)', box=(7.5, 9.1, 16.5, 14.9),
     label='U1 BUCK MP1584', sub='set 5.10 V first')
internal.append(('GND', [('U1', 'IN-'), ('U1', 'OUT-')]))
br('12V_IN', (2, 4), (4, 4))
br('PTC_OUT', (6, 4), (7, 4))
br('12V_P', (11, 4), (19, 4))
br('GND', (2, 6), (19, 6))
br('12V_P', (8, 10), (7, 10))
br('GND', (8, 14), (7, 14))
br('5V', (16, 10), (21, 10))
br('GND', (16, 14), (21, 14))      # STAR ground
wire('12V to buck IN+', '12V_P', 'orange', (12, 4), (7, 10))
wire('GND to buck IN-', 'GND', 'black', (5, 6), (7, 14))

# ---------------------------------------------------------------- ESP32-C3 SuperMini (top-centre)
LEFT = [('GPIO5', 'I2S_BCLK'), ('GPIO6', 'I2S_LRC'), ('GPIO7', 'I2S_DIN'), ('GPIO8', 'NC_G8'),
        ('GPIO9', 'NC_G9'), ('GPIO10', 'AMP_SD'), ('GPIO20', 'RX_3V'), ('GPIO21', 'DI')]
RIGHT = [('5V', '5V_C3'), ('GND', 'GND'), ('3V3', '3V3'), ('GPIO4', 'GPIO4'), ('GPIO3', 'N_PTT'),
         ('GPIO2', 'LED_K'), ('GPIO1', 'DE'), ('GPIO0', 'MIC_ADC')]
for i, (n, net) in enumerate(LEFT):
    pin('U2', n, 26, 3 + i, net)
for i, (n, net) in enumerate(RIGHT):
    pin('U2', n, 32, 3 + i, net)
part('U2', 'c3', 'ESP32-C3 SuperMini', 'MCU on 2 x 8 female headers, USB-C to board top edge',
     box=(25.4, 1.9, 32.6, 11.1), label='U2 ESP32-C3', sub='SuperMini')
for i, (n, net) in enumerate(LEFT):
    if not net.startswith('NC'):
        br(net, (26, 3 + i), (25, 3 + i))           # wire taps, left row
for y, net in ((6, 'GPIO4'), (7, 'N_PTT'), (8, 'LED_K'), (9, 'DE')):
    br(net, (32, y), (33, y))                       # wire taps, right row
br('5V_C3', (32, 3), (35, 3))
br('GND', (32, 4), (57, 4))                         # quiet GND bus (C3 GND pin -> mic zone)
br('3V3', (32, 5), (38, 5))
br('MIC_ADC', (32, 10), (39, 10), (39, 9))
two('C30', 'elec', '100µF 10V', 'C3 5 V bulk', (34, 3), (34, 4), '5V_C3', 'GND', '+', '-', r=0.6)
two('D3', 'diode', '1N5819', 'Blocks USB VBUS <-> 5 V rail (THT for SS14)', (39, 3), (35, 3), '5V', '5V_C3', 'A', 'K')
br('5V', (39, 3), (40, 3))
wire('5V to D3 (C3 supply)', '5V', 'red', (21, 10), (40, 3))
wire('GND STAR to C3 GND bus', 'GND', 'black', (19, 14), (36, 4))

# ---------------------------------------------------------------- MIC (top-right, quiet zone)
two('R1', 'res', '100R', 'Mic 12 V supply filter', (50, 2), (54, 2), '12V_P', 'MIC12')
br('12V_P', (49, 2), (50, 2))
br('MIC12', (54, 2), (57, 2))
two('C50', 'elec', '220µF 25V', 'Mic 12 V filter cap', (55, 2), (55, 3), 'MIC12', 'GND', '+', '-', r=0.75)
br('GND', (55, 3), (55, 4))
pin('J5', '1 +12V', 57, 2, 'MIC12'); pin('J5', '2 GND', 57, 4, 'GND'); pin('J5', '3 AUDIO', 57, 6, 'AUDIO'); pin('J5', '4 PTT', 57, 8, 'PTT_EXT')
part('J5', 'term', '4-pin 5.08', 'MIC + PTT box cable: 1 +12V, 2 GND (shield), 3 AUDIO, 4 PTT', box=(56.4, 0.9, 58.9, 9.1), label='J5 MIC BOX')
br('PTT_EXT', (57, 8), (56, 8))
br('AUDIO', (54, 6), (57, 6))
pin('VR1', '1', 54, 6, 'AUDIO'); pin('VR1', 'W', 53, 6, 'WIPER'); pin('VR1', '3', 52, 6, 'GND')
part('VR1', 'pot', '10k trimmer', 'Mic level (set: 0.25-0.3 V AC at GPIO0)', box=(51.5, 5.35, 54.5, 6.65), label='VR1')
br('GND', (52, 6), (52, 4))
br('WIPER', (53, 6), (53, 9))
two('C1', 'cer', '100nF', 'Mic coupling, X7R/film >=16 V (94 Hz HPF)', (53, 9), (51, 9), 'WIPER', 'BIAS')
br('BIAS', (43, 9), (51, 9))
two('R2', 'res', '100R', 'Bias supply filter', (38, 5), (42, 5), '3V3', 'VB')
br('VB', (42, 5), (44, 5))
two('C52', 'elec', '47µF', 'Bias supply filter cap', (43, 5), (43, 4), 'VB', 'GND', '+', '-', r=0.5)
two('R3', 'res', '47k', 'Bias divider top', (44, 5), (44, 9), 'VB', 'BIAS')
two('R4', 'res', '27k', 'Bias divider bottom (~1.2 V)', (46, 9), (46, 5), 'BIAS', 'GND')
br('GND', (46, 5), (46, 4))
two('R5', 'res', '4.7k', 'ADC series / pin protection', (43, 9), (39, 9), 'BIAS', 'MIC_ADC')
two('C53', 'cer', '4.7nF', 'Anti-alias (7.2 kHz) at GPIO0', (37, 10), (37, 11), 'MIC_ADC', 'GND')
wire('12V to mic filter R1', '12V_P', 'orange', (18, 4), (49, 2))
wire('C53 GND', 'GND', 'black', (37, 11), (38, 4))

# ---------------------------------------------------------------- AMP (bottom-left)
AMP = [('LRC', 6, 'I2S_LRC'), ('BCLK', 7, 'I2S_BCLK'), ('DIN', 8, 'I2S_DIN'), ('GAIN', 9, 'GAIN_NC'),
       ('SD', 10, 'AMP_SD'), ('GND', 11, 'GND'), ('VIN', 12, '5V')]
for n, x, net in AMP:
    pin('U3', n, x, 22, net)
pin('U3', 'OUT+', 7, 29.2, 'SPK+', virtual=True)
pin('U3', 'OUT-', 11, 29.2, 'SPK-', virtual=True)
part('U3', 'amp', 'MAX98357A breakout', 'I2S amp on 7-pin female header; GAIN open = 9 dB',
     box=(5.0, 21.4, 13.0, 29.9), label='U3 MAX98357A', sub='GAIN open')
for x, net in ((6, 'I2S_LRC'), (7, 'I2S_BCLK'), (8, 'I2S_DIN')):
    br(net, (x, 22), (x, 21))
br('AMP_SD', (10, 22), (10, 20))
br('GND', (11, 22), (11, 16))
br('GND', (10, 16), (11, 16))
br('GND', (11, 18), (18, 18))
br('5V', (12, 22), (12, 20), (18, 20))
two('R10', 'res', '10k', 'SD pull-down: amp OFF during boot (no pop)', (10, 20), (10, 16), 'AMP_SD', 'GND')
two('C20', 'elec', '1000µF 10V', 'Amp bulk, at VIN', (14, 20), (14, 18), '5V', 'GND', '+', '-', r=1.1)
two('C21', 'cer', '100nF', 'Amp decoupling', (17, 20), (17, 18), '5V', 'GND')
pin('J2', 'SPK+', 2, 30, 'SPK+'); pin('J2', 'SPK-', 2, 32, 'SPK-')
part('J2', 'term', '2-pin 5.08', 'Speaker 4-8 ohm 3-5 W (never to GND)', box=(0.1, 28.9, 2.6, 33.1), label='J2 SPK')
wire('5V to amp VIN', '5V', 'red', (19, 10), (18, 20))
wire('GND STAR to amp', 'GND', 'black', (18, 14), (18, 18))
wire('I2S BCLK  (GPIO5)', 'I2S_BCLK', 'green', (25, 3), (7, 21))
wire('I2S LRC  (GPIO6)', 'I2S_LRC', 'blue', (25, 4), (6, 21))
wire('I2S DIN  (GPIO7)', 'I2S_DIN', 'violet', (25, 5), (8, 21))
wire('AMP SD  (GPIO10)', 'AMP_SD', 'white', (25, 8), (10, 21))
wire('Speaker +', 'SPK+', 'spk', 'U3.OUT+', (2, 30), note='from amp screw terminal, twisted pair')
wire('Speaker -', 'SPK-', 'spk', 'U3.OUT-', (2, 32), note='from amp screw terminal, twisted pair')

# ---------------------------------------------------------------- UI (bottom-centre)
br('PTT_EXT', (25, 35), (25, 37))
two('R21', 'res', '1k', 'PTT series (ESD / cable)', (25, 31), (25, 35), 'N_PTT', 'PTT_EXT')
two('R20', 'res', '10k', 'PTT pull-up', (27, 27), (27, 31), '3V3', 'N_PTT')
two('C60', 'cer', '100nF', 'PTT debounce', (29, 31), (29, 32), 'N_PTT', 'GND')
br('N_PTT', (25, 31), (29, 31))
br('GND', (29, 32), (29, 35))
br('3V3', (27, 27), (33, 27))
two('R22', 'res', '470R', 'MIC-LIVE LED resistor', (31, 27), (31, 31), '3V3', 'LED_A')
br('LED_A', (31, 31), (31, 32))
two('LED1', 'led', 'Red 5 mm', 'MIC LIVE (active-low on GPIO2)', (31, 32), (31, 33), 'LED_A', 'LED_K', 'A', 'K')
two('R23', 'res', '10k', 'GPIO2 pull-up (strap pin stays HIGH)', (33, 27), (33, 31), '3V3', 'LED_K')
br('LED_K', (33, 31), (33, 33), (31, 33))
two('R24', 'res', '330R', 'WS2812 data series', (35, 26), (35, 30), 'GPIO4', 'PIX_DIN')
br('GPIO4', (34, 26), (35, 26))
br('PIX_DIN', (35, 30), (36, 30))
pin('LED2', 'DIN', 36, 30, 'PIX_DIN'); pin('LED2', 'VDD', 36, 31, 'PIX_VDD'); pin('LED2', 'GND', 36, 32, 'GND')
part('LED2', 'hdr', 'WS2812B breakout', 'Status pixel (check pin labels on your breakout)', box=(35.55, 29.55, 36.45, 32.45), label='LED2')
br('GND', (36, 32), (36, 35))
two('D4', 'diode', '1N4148', 'Drops WS2812 VDD to ~4.3 V so 3.3 V data is valid', (37, 27), (37, 31), '5V', 'PIX_VDD', 'A', 'K')
br('5V', (36, 26), (36, 27), (37, 27))
br('PIX_VDD', (37, 31), (36, 31))
br('PIX_VDD', (37, 31), (37, 32))
two('C61', 'cer', '100nF', 'WS2812 decoupling', (37, 32), (37, 33), 'PIX_VDD', 'GND')
br('GND', (37, 33), (37, 35))
br('GND', (27, 35), (37, 35))
wire('3V3 to UI pull-ups', '3V3', 'brown', (37, 5), (29, 27))
wire('5V to D4 (WS2812)', '5V', 'red', (20, 10), (36, 26))
wire('GND STAR to UI', 'GND', 'black', (20, 14), (30, 35))
wire('PTT  (GPIO3)', 'N_PTT', 'yellow', (33, 7), (28, 31))
wire('PTT from MIC box (J5 pin 4)', 'PTT_EXT', 'yellow', (56, 8), (25, 37), note='to R21; PTT network stays in UI zone')
wire('MIC-LIVE LED  (GPIO2)', 'LED_K', 'violet', (33, 8), (32, 33))
wire('Status pixel  (GPIO4)', 'GPIO4', 'blue', (33, 6), (34, 26))

# ---------------------------------------------------------------- RS485 (bottom-right)
for n, x, y, net in (('1 RO', 44, 26, 'RO_5V'), ('2 /RE', 44, 27, 'DE'), ('3 DE', 44, 28, 'DE'), ('4 DI', 44, 29, 'DI'),
                     ('5 GND', 47, 29, 'GND'), ('6 A', 47, 28, 'A'), ('7 B', 47, 27, 'B'), ('8 VCC', 47, 26, '5V')):
    pin('U4', n, x, y, net)
part('U4', 'dip', 'MAX485 DIP-8', 'RS485 transceiver in DIP-8 socket, notch up', box=(43.55, 25.45, 47.45, 29.55), label='U4 MAX485')
bottom_parts.append(dict(ref='C40', value='100nF', desc='Decoupling, solder side, straight across U4 pin 8 and pin 5', a=(47, 26), b=(47, 29)))
br('RO_5V', (43, 26), (44, 26))
two('R30', 'res', '2.2k', 'RO divider top (5 V -> 3.0 V)', (43, 26), (39, 26), 'RO_5V', 'RX_3V')
two('R31', 'res', '3.3k', 'RO divider bottom', (39, 27), (39, 31), 'RX_3V', 'GND')
br('RX_3V', (38, 26), (39, 26), (39, 27))
br('GND', (39, 31), (39, 33))
br('DE', (44, 27), (44, 28), (42, 28))
two('R32', 'res', '10k', 'DE pull-down: receive mode at boot', (42, 28), (42, 31), 'DE', 'GND')
br('GND', (42, 31), (42, 33))
br('DI', (44, 29), (44, 30))
br('GND', (47, 29), (47, 33))
br('GND', (39, 33), (53, 33))
br('5V', (47, 26), (48, 26), (48, 25))
br('B', (47, 27), (48, 27))
br('A', (47, 28), (48, 28))
br('A', (49, 22), (57, 22))
br('B', (49, 24), (57, 24))
br('BUS_G', (53, 26), (57, 26))
pin('J6', 'A', 57, 22, 'A'); pin('J6', 'B', 57, 24, 'B'); pin('J6', 'G', 57, 26, 'BUS_G')
part('J6', 'term', '3-pin 5.08', 'RS485 BUS IN', box=(56.4, 20.9, 58.9, 27.1), label='J6 BUS IN')
pin('J7', 'A', 57, 30, 'A'); pin('J7', 'B', 57, 32, 'B'); pin('J7', 'G', 57, 34, 'BUS_G')
part('J7', 'term', '3-pin 5.08', 'RS485 BUS OUT (parallel to J6)', box=(56.4, 28.9, 58.9, 35.1), label='J7 BUS OUT')
pin('JP1', '1', 51, 22, 'A'); pin('JP1', '2', 51, 23, 'JP1_2')
part('JP1', 'hdr', '2-pin + jumper', 'TERM: fit ONLY on the two end units', box=(50.55, 21.55, 51.45, 23.45), label='JP1 TERM')
br('JP1_2', (51, 23), (52, 23))
two('R33', 'resh', '120R', 'Termination', (52, 23), (52, 24), 'JP1_2', 'B')
two('R34', 'resh', '560R', 'Fail-safe bias A -> 5V (master only)', (50, 22), (50, 21), 'A', 'JP2A')
pin('JP2A', '1', 51, 21, 'JP2A'); pin('JP2A', '2', 52, 21, '5V')
part('JP2A', 'hdr', '2-pin + jumper', 'BIAS A: fit ONLY on the master', box=(50.55, 20.55, 52.45, 21.45), label='JP2A')
br('JP2A', (50, 21), (51, 21))
br('5V', (52, 21), (53, 21))
two('R35', 'resh', '560R', 'Fail-safe bias B -> GND (master only)', (50, 24), (50, 25), 'B', 'JP2B')
pin('JP2B', '1', 51, 25, 'JP2B'); pin('JP2B', '2', 52, 25, 'GND')
part('JP2B', 'hdr', '2-pin + jumper', 'BIAS B: fit ONLY on the master', box=(50.55, 24.55, 52.45, 25.45), label='JP2B')
br('JP2B', (50, 25), (51, 25))
br('GND', (52, 25), (52, 33))
two('R36', 'res', '100R 1/2W', 'Bus G to local GND (limits ground-loop current)', (53, 26), (53, 30), 'BUS_G', 'GND')
br('GND', (53, 30), (53, 33))
wire('RS485 RX  (GPIO20)', 'RX_3V', 'grey', (25, 9), (38, 26))
wire('RS485 TX -> DI  (GPIO21)', 'DI', 'yellow', (25, 10), (44, 30))
wire('RS485 DE//RE  (GPIO1)', 'DE', 'green', (33, 9), (43, 28))
wire('5V to MAX485 VCC', '5V', 'red', (17, 10), (48, 26))
wire('5V to bias jumper', '5V', 'red', (48, 25), (53, 21))
wire('GND STAR to RS485', 'GND', 'black', (21, 14), (41, 33))
wire('Bus A (U4 pin 6)', 'A', 'busA', (48, 28), (49, 22), note='twist with B')
wire('Bus B (U4 pin 7)', 'B', 'busB', (48, 27), (49, 24), note='twist with A')
wire('J7 A to J6 A', 'A', 'busA', (57, 30), (55, 22))
wire('J7 B to J6 B', 'B', 'busB', (57, 32), (55, 24))
wire('J7 G to J6 G', 'BUS_G', 'grey', (57, 34), (55, 26))

# ---------------------------------------------------------------- NET CHECK
errors = []


def expand(pts):
    out = []
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        if x1 != x2 and y1 != y2:
            errors.append(f'bridge segment not straight: {(x1, y1)}->{(x2, y2)}')
            continue
        n = max(abs(x2 - x1), abs(y2 - y1))
        for i in range(n + 1):
            out.append((x1 + (x2 - x1) * i // n if n else x1, y1 + (y2 - y1) * i // n if n else y1))
    return list(dict.fromkeys(out))


parent = {}


def find(k):
    parent.setdefault(k, k)
    while parent[k] != k:
        parent[k] = parent[parent[k]]
        k = parent[k]
    return k


def union(a, b):
    parent[find(a)] = find(b)


pin_at = {}
key_of = {}
for p in pins:
    k = ('V', p['ref'], p['pin']) if p['virtual'] else (p['x'], p['y'])
    key_of[(p['ref'], p['pin'])] = k
    if not p['virtual']:
        if not (1 <= p['x'] <= W and 1 <= p['y'] <= H):
            errors.append(f"{p['ref']}.{p['pin']} off board at {(p['x'], p['y'])}")
        if k in pin_at:
            errors.append(f"hole {k} used by {pin_at[k]['ref']}.{pin_at[k]['pin']} and {p['ref']}.{p['pin']}")
        pin_at[k] = p
    find(k)

bridge_holes = {}
for net, pts in bridges:
    hs = expand(pts)
    for h in hs:
        if not (1 <= h[0] <= W and 1 <= h[1] <= H):
            errors.append(f'bridge {net} off board at {h}')
        bridge_holes.setdefault(h, set()).add(net)
    for a, b in zip(hs, hs[1:]):
        union(a, b)


def wkey(e):
    if isinstance(e, str):
        ref, pn = e.split('.')
        return key_of[(ref, pn)]
    return tuple(e)


landings = {}
for i, w in enumerate(wires):
    ka, kb = wkey(w['a']), wkey(w['b'])
    for k in (ka, kb):
        if k[0] != 'V':
            if k not in pin_at and k not in bridge_holes:
                errors.append(f"wire '{w['sig']}' lands on empty hole {k} (connects to nothing)")
            if k in pin_at and pin_at[k]['ref'] in ('U1', 'U2', 'U3', 'U4'):
                errors.append(f"wire '{w['sig']}' lands in module/IC pin hole {k}; use a tap hole")
            landings.setdefault(k, []).append(i)
    union(ka, kb)
for net, members in internal:
    ks = [key_of[m] for m in members]
    for a in ks[1:]:
        union(ks[0], a)

comp_nets = {}
for p in pins:
    comp_nets.setdefault(find(key_of[(p['ref'], p['pin'])]), set()).add(p['net'])
for c, nets in comp_nets.items():
    if len(nets) > 1:
        errors.append(f'SHORT between nets {sorted(nets)}')
net_comps = {}
for p in pins:
    net_comps.setdefault(p['net'], set()).add(find(key_of[(p['ref'], p['pin'])]))
for net, cs in net_comps.items():
    if len(cs) > 1:
        errors.append(f'OPEN: net {net} is split into {len(cs)} pieces')
for net, pts in bridges:
    c = find(expand(pts)[0])
    got = comp_nets.get(c, set())
    if got and net not in got:
        errors.append(f'bridge labelled {net} is actually on {sorted(got)}')
for w in wires:
    got = comp_nets.get(find(wkey(w['a'])), set())
    if got and w['net'] not in got:
        errors.append(f"wire '{w['sig']}' labelled {w['net']} is actually on {sorted(got)}")

# axial bodies must not cover a pin or a wire landing
for pt in parts:
    if pt['kind'] in ('res', 'diode') and 'a' in pt:
        (x1, y1), (x2, y2) = pt['a'], pt['b']
        for h in expand([(x1, y1), (x2, y2)])[1:-1]:
            if h in pin_at or h in landings:
                errors.append(f"{pt['ref']} body covers used hole {h}")

if errors:
    print('NET CHECK FAILED:')
    for e in errors:
        print('  -', e)
    sys.exit(1)

# hot spots: orthogonally adjacent used holes on different nets (solder-bridge risk)
hole_net = {}
for k, p in pin_at.items():
    hole_net[k] = p['net']
for k, ns in bridge_holes.items():
    hole_net.setdefault(k, next(iter(ns)))
hot = []
for (x, y), n in hole_net.items():
    for d in ((1, 0), (0, 1)):
        o = (x + d[0], y + d[1])
        if o in hole_net and hole_net[o] != n:
            hot.append(((x, y), o, n, hole_net[o]))
NETS = sorted({p['net'] for p in pins})
print(f'net check OK: {len(pins)} pins, {len(NETS)} nets, {len(bridges)} bridges, {len(wires)} wires, '
      f'0 shorts, 0 opens; {len(hot)} adjacent-hole spots to inspect')

# ---------------------------------------------------------------- RENDER
S, M = 18, 46
PW, PH = 2 * M + W * S, 2 * M + H * S
COL = {'orange': '#f08a24', 'red': '#d92626', 'brown': '#8a5a2b', 'black': '#1d1d1f', 'green': '#169b4b',
       'blue': '#2563eb', 'violet': '#7c3aed', 'white': '#f4f4f2', 'yellow': '#e8b500', 'grey': '#8c939c',
       'spk': '#b4232a', 'busA': '#e8b500', 'busB': '#2563eb'}
CNAME = {'spk': 'speaker cable', 'busA': 'yellow (twisted pair)', 'busB': 'blue (twisted pair)'}
e = html.escape


def X(x, mir):
    return M + ((W + 0.5 - x) if mir else (x - 0.5)) * S


def Y(y):
    return M + (y - 0.5) * S


def pt_xy(endp, mir):
    if isinstance(endp, str):
        ref, pn = endp.split('.')
        p = next(q for q in pins if q['ref'] == ref and q['pin'] == pn)
        return X(p['x'], mir), Y(p['y'])
    return X(endp[0], mir), Y(endp[1])


def rect(b, mir, **a):
    x0, y0, x1, y1 = b
    xa, xb = sorted((X(x0, mir), X(x1, mir)))
    attrs = ' '.join(f'{k.rstrip("_").replace("_", "-")}="{v}"' for k, v in a.items())
    return f'<rect x="{xa:.1f}" y="{Y(y0):.1f}" width="{xb - xa:.1f}" height="{Y(y1) - Y(y0):.1f}" {attrs}/>'


def text(x, y, s, cls='lbl', anchor='middle'):
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}">{e(s)}</text>'


ZONES = [((0.6, 0.6, 22.4, 15.4), 'POWER'), ((0.6, 15.6, 22.4, 38.4), 'AMP'), ((23.6, 0.6, 33.6, 12.4), 'ESP32-C3'),
         ((33.8, 0.6, 58.4, 12.4), 'MIC · quiet zone'), ((23.6, 25.4, 38.0, 38.4), 'UI'), ((38.2, 20.4, 58.4, 38.4), 'RS485')]


def draw(mir):
    o = [f'<svg viewBox="0 0 {PW} {PH}" role="img" aria-label="Zero PCB layout, '
         f'{"solder side (mirrored)" if mir else "component side"}" class="brd {"mir" if mir else "top"}">']
    o.append(f'<defs><pattern id="h{int(mir)}" x="{M}" y="{M}" width="{S}" height="{S}" patternUnits="userSpaceOnUse">'
             f'<circle cx="{S / 2}" cy="{S / 2}" r="4.2" fill="#c98f4a"/><circle cx="{S / 2}" cy="{S / 2}" r="1.7" fill="#3a2a17"/></pattern></defs>')
    o.append(f'<rect x="{M - 8}" y="{M - 8}" width="{W * S + 16}" height="{H * S + 16}" rx="6" class="board"/>')
    o.append(f'<rect x="{M}" y="{M}" width="{W * S}" height="{H * S}" fill="url(#h{int(mir)})"/>')
    for x in list(range(1, W + 1, 5)) + [W]:
        o.append(text(X(x, mir), M - 14, str(x), 'ax'))
    for y in list(range(1, H + 1, 5)) + [H]:
        o.append(text(M - 16, Y(y) + 4, str(y), 'ax'))
    o.append(text(X(1, mir), PH - 12, '(1,1) corner: mark it on both sides', 'ax', 'start' if not mir else 'end'))
    for b, name in ZONES:
        o.append(rect(b, mir, class_='zone'))
        xa = min(X(b[0], mir), X(b[2], mir)) + 6
        o.append(text(xa, Y(b[3]) - 5, name, 'zl', 'start'))
    # bridges
    for i, (net, pts) in enumerate(bridges):
        d = ' '.join(f'{X(x, mir):.1f},{Y(y):.1f}' for x, y in pts)
        o.append(f'<polyline points="{d}" class="br {"bb" if mir else "bt"}" data-net="{e(net)}"><title>{e(net)} bridge</title></polyline>')
    # solder-side parts
    for bp in bottom_parts:
        (x1, y1), (x2, y2) = bp['a'], bp['b']
        o.append(f'<line x1="{X(x1, mir):.1f}" y1="{Y(y1):.1f}" x2="{X(x2, mir):.1f}" y2="{Y(y2):.1f}" class="{"botpart" if mir else "botghost"}"><title>{e(bp["ref"] + " " + bp["value"] + ": " + bp["desc"])}</title></line>')
        if mir:
            o.append(text(X(x1, mir) - 22, (Y(y1) + Y(y2)) / 2 + 4, bp['ref'], 'lbl'))
    # parts
    pg = ['<g class="parts">']
    for pt in parts:
        k = pt['kind']
        tip = f'<title>{e(pt["ref"] + " · " + pt["value"] + " · " + pt["desc"])}</title>'
        if 'box' in pt:
            cls = {'term': 'p-term', 'module': 'p-mod', 'c3': 'p-c3', 'amp': 'p-amp', 'dip': 'p-dip', 'hdr': 'p-hdr', 'pot': 'p-pot'}[k]
            pg.append(f'<g>{tip}{rect(pt["box"], mir, class_=cls, rx=3)}')
            bx = (X(pt['box'][0], mir) + X(pt['box'][2], mir)) / 2
            if k == 'c3':
                pg.append(rect((27.6, 0.7, 30.4, 2.3), mir, class_='usb', rx=2))
                pg.append(text(bx, Y(1.6) + 3.5, 'USB-C', 'tiny'))
            if k in ('module', 'c3', 'amp', 'dip'):
                cy = (Y(pt['box'][1]) + Y(pt['box'][3])) / 2
                pg.append(text(bx, cy - 2, pt['label'], 'plbl'))
                if pt.get('sub'):
                    pg.append(text(bx, cy + 12, pt['sub'], 'tiny'))
                if k == 'dip':
                    nx = X(45.5, mir)
                    pg.append(f'<path d="M{nx - 5:.1f},{Y(25.45):.1f} a5,5 0 0 0 10,0" class="notch"/>')
            else:
                if k == 'term':
                    ly = Y(pt['box'][1]) - 5
                    pg.append(text(bx, ly, pt['label'], 'lbl'))
                elif k == 'pot':
                    pg.append(f'<circle cx="{X(53, mir):.1f}" cy="{Y(6):.1f}" r="5" class="knob"/>')
                    pg.append(text(bx, Y(5.0), pt['label'], 'lbl'))
                else:
                    pg.append(text(bx, Y(pt['box'][1]) - 4, pt['label'], 'lbl'))
            pg.append('</g>')
            continue
        (x1, y1), (x2, y2) = pt['a'], pt['b']
        ax, ay, bx2, by2 = X(x1, mir), Y(y1), X(x2, mir), Y(y2)
        mx, my = (ax + bx2) / 2, (ay + by2) / 2
        L = math.hypot(bx2 - ax, by2 - ay)
        ang = math.degrees(math.atan2(by2 - ay, bx2 - ax))
        pg.append(f'<g>{tip}<line x1="{ax:.1f}" y1="{ay:.1f}" x2="{bx2:.1f}" y2="{by2:.1f}" class="ld"/>')
        horiz = abs(by2 - ay) < 1
        lx, ly = (mx, my - 9) if horiz else (mx + 11, my + 4)
        anchor = 'middle' if horiz else 'start'
        if k in ('res', 'diode', 'ptc'):
            bl = min(L - 12, 2.7 * S) if k != 'ptc' else 13
            bw = 8 if k != 'ptc' else 13
            cls = {'res': 'p-res', 'diode': 'p-dio', 'ptc': 'p-ptc'}[k]
            pg.append(f'<g transform="translate({mx:.1f},{my:.1f}) rotate({ang:.1f})"><rect x="{-bl / 2:.1f}" y="{-bw / 2}" width="{bl:.1f}" height="{bw}" rx="3.5" class="{cls}"/>')
            if k == 'diode':
                pg.append(f'<rect x="{bl / 2 - 5:.1f}" y="{-bw / 2}" width="3.2" height="{bw}" class="band"/>')
            pg.append('</g>')
        elif k == 'resh':
            pg.append(f'<circle cx="{ax:.1f}" cy="{ay:.1f}" r="5.5" class="p-res"/>')
            lx, ly, anchor = (ax - 9, ay + 4, 'end') if mir is False else (ax + 9, ay + 4, 'start')
        elif k == 'cer':
            pg.append(f'<ellipse cx="{mx:.1f}" cy="{my:.1f}" rx="{6 if horiz else 4.5}" ry="{4.5 if horiz else 6}" class="p-cer"/>')
        elif k == 'elec':
            r = pt.get('r', 0.7) * S
            pg.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="{r:.1f}" class="p-ele"/>')
            pg.append(text(ax + (ax - mx) * 0.0, ay - 6 if ay <= by2 else ay + 12, '+', 'plus'))
            lx, ly = (mx + r + 3, my + 4) if not horiz else (mx, my - r - 4)
            anchor = 'start' if not horiz else 'middle'
        elif k == 'led':
            pg.append(f'<circle cx="{mx:.1f}" cy="{my:.1f}" r="{0.62 * S:.1f}" class="p-led"/>')
            lx, ly, anchor = mx - 14, my + 4, 'end'
        pg.append(text(lx, ly, pt['ref'], 'lbl', anchor))
        pg.append('</g>')
    pg.append('</g>')
    o += pg
    # pins
    for p in pins:
        if not p['virtual']:
            o.append(f'<circle cx="{X(p["x"], mir):.1f}" cy="{Y(p["y"]):.1f}" r="3.6" class="pad"/>')
    # wires
    wg = ['<g class="wires">']
    for i, w in enumerate(wires):
        (x1, y1), (x2, y2) = pt_xy(w['a'], mir), pt_xy(w['b'], mir)
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy) or 1
        bow = (0.10 if i % 2 else -0.10) * L
        if mir:
            bow = -bow
        cx, cy = (x1 + x2) / 2 - dy / L * bow, (y1 + y2) / 2 + dx / L * bow
        c = COL[w['col']]
        edge = ' stroke="#555" ' if w['col'] == 'white' else ''
        wg.append(f'<g class="w" id="w{i}{"m" if mir else ""}" data-i="{i}"><title>W{i + 1} {e(w["sig"])}</title>'
                  f'<path d="M{x1:.1f},{y1:.1f} Q{cx:.1f},{cy:.1f} {x2:.1f},{y2:.1f}" class="wo"/>'
                  f'<path d="M{x1:.1f},{y1:.1f} Q{cx:.1f},{cy:.1f} {x2:.1f},{y2:.1f}" class="wi" stroke="{c}"/>'
                  f'<circle cx="{x1:.1f}" cy="{y1:.1f}" r="3.4" fill="{c}"{edge}/><circle cx="{x2:.1f}" cy="{y2:.1f}" r="3.4" fill="{c}"{edge}/></g>')
    wg.append('</g>')
    o += wg
    # hot spots (solder side only)
    if mir:
        for a, b, n1, n2 in hot:
            hx, hy = (X(a[0], mir) + X(b[0], mir)) / 2, (Y(a[1]) + Y(b[1])) / 2
            o.append(f'<circle cx="{hx:.1f}" cy="{hy:.1f}" r="3" class="hot"><title>Keep apart: {e(n1)} / {e(n2)}</title></circle>')
    o.append('</svg>')
    return '\n'.join(o)


def hdesc(endp):
    if isinstance(endp, str):
        ref, pn = endp.split('.')
        return f'{ref} {pn} (on module)'
    k = tuple(endp)
    if k in pin_at:
        p = pin_at[k]
        return f'{p["ref"]}.{p["pin"]} ({k[0]},{k[1]})'
    return f'({k[0]},{k[1]}) · {next(iter(bridge_holes[k]))}'


def length_cm(w):
    (x1, y1), (x2, y2) = pt_xy(w['a'], False), pt_xy(w['b'], False)
    mm = math.hypot(x2 - x1, y2 - y1) / S * 2.54
    return max(3, round(mm * 1.25 / 10 + 1))


wire_rows = ''.join(
    f'<tr data-i="{i}"><td><input type="checkbox" class="ck" data-k="w{i}" aria-label="W{i + 1} done"></td><td class="n">W{i + 1}</td>'
    f'<td>{e(w["sig"])}</td><td>{e(hdesc(w["a"]))}</td><td>{e(hdesc(w["b"]))}</td>'
    f'<td><span class="sw" style="background:{COL[w["col"]]}"></span>{e(CNAME.get(w["col"], w["col"]))}</td>'
    f'<td class="n">{length_cm(w)}</td><td>{e(w["note"])}</td></tr>' for i, w in enumerate(wires))
br_rows = ''.join(
    f'<tr><td><input type="checkbox" class="ck" data-k="b{i}" aria-label="bridge {i + 1} done"></td><td class="n">B{i + 1}</td><td>{e(net)}</td>'
    f'<td>{e(" → ".join(f"({x},{y})" for x, y in pts))}</td><td class="n">{len(expand(pts))}</td></tr>'
    for i, (net, pts) in enumerate(bridges))
by_ref = {}
for p in pins:
    by_ref.setdefault(p['ref'], []).append(p)
def pinlist(ref):
    return ', '.join('%s(%d,%d)' % (p['pin'], p['x'], p['y']) for p in by_ref.get(ref, []) if not p['virtual'])


part_rows = ''.join(
    f'<tr><td><input type="checkbox" class="ck" data-k="p{pt["ref"]}" aria-label="{e(pt["ref"])} fitted"></td><td>{e(pt["ref"])}</td><td>{e(pt["value"])}</td><td>{e(pt["desc"])}</td>'
    f'<td>{e(pinlist(pt["ref"]))}</td></tr>'
    for pt in parts) + ''.join(
    f'<tr><td><input type="checkbox" class="ck" data-k="p{bp["ref"]}" aria-label="{e(bp["ref"])} fitted"></td><td>{e(bp["ref"])}</td><td>{e(bp["value"])}</td><td>{e(bp["desc"])}</td><td>solder side, U4 pins 8 &amp; 5</td></tr>'
    for bp in bottom_parts)
legend = ''.join(f'<li><span class="sw" style="background:{COL[c]}"></span>{e(t)}</li>' for c, t in (
    ('orange', '12 V'), ('red', '5 V'), ('brown', '3V3'), ('black', 'GND (from STAR)'), ('green', 'BCLK / DE'),
    ('blue', 'LRC / pixel / bus B'), ('violet', 'DIN / LED'), ('white', 'AMP SD'), ('yellow', 'TX→DI / PTT / bus A'), ('grey', 'RX / bus G')))

TOP, BOT = draw(False), draw(True)
n_parts = len(parts) + len(bottom_parts)

STEPS = [
    ('1 · Power', 'J1, F1, D1, C10, C11, D2, U1 (MP1584 on 4 corner pins), bridges B1–B8, W1–W2.',
     'Feed 12 V with <b>nothing else fitted</b>. Turn U1 trimmer to <b>5.10 V</b> at the 5V pad (row 10). '
     'Reverse the 12 V leads: output must stay 0 V (D1 blocks). Load 5 V with a 10 Ω 5 W resistor: still ≥5.0 V.'),
    ('2 · ESP32-C3', 'Two 8-pin female headers, C30, D3, GND bus row 4, 3V3 row 5, taps, W3–W4 (5V to D3, STAR to GND bus).',
     'Plug the SuperMini. 12 V in → 3V3 pin reads 3.3 V. Plug USB to the PC as well: nothing gets hot, the PC sees the port. Flash a blink sketch.'),
    ('3 · Amp', '7-pin female header, R10, C20, C21, J2, bridges, wires 5V/GND/BCLK/LRC/DIN/SD and the speaker pair.',
     'Before plugging the amp: SD tap reads 0 V (R10). Plug amp + speaker, power up: silent (no pop). Run the 1 kHz tone test: clean tone; SD LOW mutes it.'),
    ('4 · Mic', 'R1, C50, J5 (4-pin), VR1, C1, R2, C52, R3, R4, R5, C53, the 12 V wire and the C53 GND wire.',
     'No mic connected: GPIO0 ≈ 1.2 V DC, J5 +12V ≈ 11–12 V. Connect mic, speak at 30 cm, set VR1 for 0.25–0.3 V AC at GPIO0. Dump ADC over USB, view in Audacity.'),
    ('5 · UI', 'R20–R24, C60, C61, LED1, LED2, D4, wires 3V3/5V/GND/GPIO2/3/4.',
     'GPIO3 reads HIGH; LOW while the PTT in the MIC box is pressed (or J5 pin 4 shorted to pin 2). GPIO2 HIGH at boot (LED off); LOW lights MIC LIVE. Pixel shows red/green/blue.'),
    ('6 · RS485', 'DIP-8 socket, C40 (solder side), R30–R36, JP1, JP2A/B, J6, J7, wires.',
     'Socket empty: pin 1 to GPIO20 divider reads 0 V; DE (pin 3) reads 0 V with C3 unplugged. Fit MAX485. Loopback with a USB-RS485 dongle at 250 kbit/s, 10 000 frames, 0 errors. Power-cycle 20× with the dongle listening: no bytes at boot.'),
]
steps_html = ''.join(f'<li><h3>{t}</h3><p><b>Fit:</b> {fit}</p><p><b>Test:</b> {test}</p></li>' for t, fit, test in STEPS)

PAGE = f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Slave zero PCB layout</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Hanken+Grotesk:wght@400;500;700&display=swap" rel="stylesheet">
<style>
/* VOICE: workshop build sheet, exact and calm
   IDEA: an assembly drawing pinned above the bench, with a traveller checklist
   PICTURE: the perfboard itself, hole-accurate, flip between component and solder side
   COLOUR and TYPE: white/black, concrete planes, safety yellow only on the solder-risk marks; Hanken Grotesk
   LAYOUT: title, drawing full width, then build order and the three check tables */
:root{{color-scheme:light dark;--bg:light-dark(#ffffff,#1a1a19);--ink:light-dark(#151515,#ecebe7);--mut:light-dark(#5d5d5a,#a9a8a2);--pl:light-dark(#ecece8,#262624);--ln:light-dark(#d8d8d4,#3a3a37);--y:#ffe600}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 "Hanken Grotesk",system-ui,sans-serif;overflow-x:clip}}
.band{{padding:clamp(24px,4vw,56px) max(4vw,16px)}}
.wrap{{max-width:1240px;margin:0 auto}}
h1{{font-size:clamp(30px,4vw,46px);line-height:1.05;margin:0 0 10px;font-weight:700;text-wrap:balance}}
h2{{font-size:26px;margin:0 0 14px;font-weight:700}}h3{{font-size:17px;margin:0 0 4px}}
.lead{{color:var(--mut);max-width:70ch;margin:0}}
.stat{{display:flex;flex-wrap:wrap;gap:8px 22px;margin:16px 0 0;padding:0;list-style:none;font-size:15px}}
.stat b{{font-size:20px}}.ok{{background:var(--y);color:#151515;padding:1px 8px;border-radius:3px;font-weight:700}}
.bar{{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin:18px 0 10px}}
button{{font:inherit;font-size:15px;min-height:44px;padding:0 18px;border:1.5px solid var(--ink);background:transparent;color:var(--ink);border-radius:4px;cursor:pointer}}
button[aria-pressed=true]{{background:var(--ink);color:var(--bg)}}button:focus-visible,input:focus-visible{{outline:3px solid var(--y);outline-offset:2px}}
.hint{{color:var(--mut);font-size:14px}}
.fig{{margin:0;background:var(--pl);border-radius:6px;padding:10px;overflow-x:auto}}
.fig svg{{display:block;width:100%;min-width:880px;height:auto}}
figcaption{{font-size:14px;color:var(--mut);margin-top:8px}}
.legend{{display:flex;flex-wrap:wrap;gap:6px 16px;list-style:none;padding:0;margin:10px 0 0;font-size:14px}}
.sw{{display:inline-block;width:22px;height:7px;border-radius:4px;margin-right:6px;vertical-align:middle;border:1px solid #0004}}
.board{{fill:#e3c98c;stroke:#a88446;stroke-width:2}}
.zone{{fill:#00000008;stroke:#7d6534;stroke-dasharray:5 4;stroke-width:1.2}}
.zl{{font:700 12px "Hanken Grotesk",sans-serif;fill:#5c4a22}}
.ax{{font:11px "Hanken Grotesk",sans-serif;fill:light-dark(#555,#aaa)}}
.lbl{{font:500 10.5px "Hanken Grotesk",sans-serif;fill:#1d1a12;paint-order:stroke;stroke:#e9d6a6;stroke-width:3px}}
.plbl{{font:700 12px "Hanken Grotesk",sans-serif;fill:#fff}}.tiny{{font:10px "Hanken Grotesk",sans-serif;fill:#ffffffcc}}
.plus{{font:700 12px sans-serif;fill:#b00}}
.ld{{stroke:#9aa0a6;stroke-width:1.6}}
.p-res{{fill:#d8c08e;stroke:#6e5a2e}}.p-dio{{fill:#26282b;stroke:#000}}.band{{fill:#cfd3d6}}.p-ptc{{fill:#f2c230;stroke:#806010}}
.p-cer{{fill:#3d7fc4;stroke:#123c6b}}.p-ele{{fill:#22305a;stroke:#0c142b;fill-opacity:.85}}.p-led{{fill:#e0262699;stroke:#7a0b0b}}
.p-term{{fill:#2f7fd3;stroke:#13467e}}.p-mod{{fill:#1c5c37;fill-opacity:.88;stroke:#0d2e1b}}.p-c3{{fill:#1d1d1f;fill-opacity:.86;stroke:#000}}
.p-amp{{fill:#5b2a86;fill-opacity:.85;stroke:#2b1342}}.p-dip{{fill:#2a2a2a;fill-opacity:.88;stroke:#000}}.p-hdr{{fill:#111;fill-opacity:.8}}
.p-pot{{fill:#2f6fc4;stroke:#123c6b}}.knob{{fill:#f0f0f0;stroke:#333}}.usb{{fill:#b9bec4;stroke:#666}}.notch{{fill:#e3c98c}}
.pad{{fill:#d9a55f;stroke:#6b4a1d;stroke-width:1.2}}
.br{{fill:none;stroke-linecap:round;stroke-linejoin:round}}
.bt{{stroke:#5b6168;stroke-width:2;stroke-dasharray:3 3;opacity:.75}}
.bb{{stroke:#5f666e;stroke-width:7.5;opacity:.95}}.mir .bb{{filter:drop-shadow(0 0 0.6px #fff)}}
.botghost{{stroke:#3d7fc4;stroke-width:2;stroke-dasharray:2 3}}.botpart{{stroke:#3d7fc4;stroke-width:7;stroke-linecap:round}}
.wo{{fill:none;stroke:#0007;stroke-width:4.2;stroke-linecap:round}}.wi{{fill:none;stroke-width:2.6;stroke-linecap:round}}.top .w{{opacity:.9}}
.mir .w{{opacity:.28}}.mir .parts{{opacity:.35}}
.w.hi .wo{{stroke:var(--y);stroke-width:10}}.mir .w.hi{{opacity:1}}
.hot{{fill:none;stroke:var(--y);stroke-width:2.4;filter:drop-shadow(0 0 1px #000)}}
.hidden{{display:none}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:22px}}
.steps{{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:14px}}
.steps li{{background:var(--pl);border-radius:6px;padding:14px 16px}}.steps p{{margin:4px 0;font-size:15px}}
.notes{{margin:0;padding-left:20px}}.notes li{{margin:6px 0}}
table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid var(--ln);vertical-align:top}}
th{{font-weight:700;background:var(--pl)}}td.n{{text-align:right;white-space:nowrap}}
tbody tr:hover,tbody tr.hi{{background:color-mix(in srgb,var(--y) 28%,transparent)}}
input[type=checkbox]{{width:20px;height:20px;accent-color:#151515}}
tr.done td:not(:first-child){{opacity:.45;text-decoration:line-through}}
pre,.scroll{{overflow-x:auto}}
@media(max-width:600px){{table{{font-size:13px}}.stack thead{{display:none}}.stack tr{{display:grid;padding-block:10px}}.stack td{{display:flow-root;border:0;padding:3px 0;padding-inline-start:8em;text-align:start}}.stack td::before{{content:attr(data-l);float:inline-start;width:7.5em;margin-inline-start:-8em;white-space:normal}}.stack td:empty{{display:none}}}}
@media(prefers-reduced-motion:no-preference){{.w .wo{{transition:stroke-width .15s}}}}
</style><script>new MutationObserver(()=>{{for(const c of document.querySelectorAll('.stack td:not([data-l])')){{let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}}}).observe(document,{{childList:true,subtree:true}})</script></head>
<body>
<header class="band"><div class="wrap">
<h1>Slave unit v1: zero PCB layout</h1>
<p class="lead">Hole-by-hole layout for the Smart Two Way Speaker slave (same board for the master) on a 58 × 38-hole zero PCB, about 15 × 10 cm.
Parts and insulated wires are on the component side. Bare tinned-wire bridges are on the solder side. Every connection was checked against the schematic in PROJECT_MASTER.md before this sheet was drawn.</p>
<ul class="stat"><li><b>{n_parts}</b> parts</li><li><b>{len(wires)}</b> wires</li><li><b>{len(bridges)}</b> solder bridges</li><li><b>{len(NETS)}</b> nets</li>
<li><span class="ok">Net check: 0 shorts · 0 opens</span></li><li><b>{len(hot)}</b> adjacent-hole spots to inspect</li></ul>
<div class="bar" role="group" aria-label="Board side">
<button id="vt" aria-pressed="true">Component side</button><button id="vb" aria-pressed="false">Solder side (mirrored)</button>
<span class="hint">Hover a wire or a table row to highlight it. Yellow rings on the solder side mark neighbouring holes on different nets.</span></div>
<figure class="fig" id="fig"><div id="ft">{TOP}</div><div id="fb" class="hidden">{BOT}</div></figure>
<figcaption>Coordinates are (x, y): x counts holes left→right and y top→bottom as seen from the component side. On the solder side, the same hole numbers sit mirrored left↔right.</figcaption>
<ul class="legend">{legend}<li><span class="sw" style="background:#5f666e"></span>solder-side bridge</li></ul>
</div></header>

<section class="band" style="padding-top:0"><div class="wrap grid">
<div><h2>Before you start</h2><ul class="notes">
<li><b>Mark hole (1,1)</b> with a marker on both sides. Count every coordinate from it.</li>
<li><b>Modules sit on female headers</b> (C3, amp) or a socket (MAX485), never soldered direct. Solder the headers with the module plugged in so the spacing is exact.</li>
<li><b>SuperMini orientation</b>: USB-C at the top edge, chip side up. The drawing assumes the left row is GPIO5,6,7,8,9,10,20,21 and the right row is 5V, GND, 3V3, GPIO4,3,2,1,0, top to bottom. <b>Read your module's silkscreen first.</b> If it is mirrored, swap which side each wire lands. Wires are named by GPIO.</li>
<li><b>MAX98357A header order</b> assumed: LRC, BCLK, DIN, GAIN, SD, GND, VIN (Adafruit and most clones). Check yours.</li>
<li><b>Buck module</b>: the layout is sized for MP1584EN (22 × 17 mm). An LM2596 board is bigger: mount it off-board and wire it to the same four holes.</li>
<li><b>Bridges</b> are bare tinned copper wire on the solder side, soldered at every hole they cross. <b>Wires</b> are insulated single-core 0.5 mm (24 AWG). Use 22 AWG for 12 V, 5 V and STAR GND, and twisted 22 AWG for the speaker.</li>
<li><b>J5 = MIC + PTT box</b>, 4 pins: 1 +12V, 2 GND, 3 AUDIO, 4 PTT. Use 4-core shielded cable up to 5 m, with the shield on pin 2 at the board end only. In the box: mic DC jack to pins 1/2, RCA centre to 3, RCA sleeve to 2, PTT switch between 4 and 2.</li>
<li><b>Testing with the RS485 breakout</b> instead of a MAX485 in the socket: leave U4 empty and follow section 4.5a of PROJECT_MASTER.md. The wiring depends on the chip marking.</li>
<li><b>C40</b> (100 nF) goes on the solder side, straight across MAX485 socket pins 8 and 5.</li>
<li>THT parts replace the SMD ones in the BOM: D1 <b>1N5822</b> (for SS34), D2 <b>P6KE15A</b> (for SMBJ15A), D3 <b>1N5819</b> (for SS14).</li>
<li>Jumpers: <b>JP1 TERM</b> only on the two end units of the chain. <b>JP2A + JP2B BIAS</b> only on the master.</li>
</ul></div>
<div><h2>Build order: one block, then its test</h2><ol class="steps">{steps_html}</ol></div>
</div></section>

<section class="band" style="padding-top:0"><div class="wrap">
<h2>Wire list</h2><p class="hint">Lengths include about 25 % slack. Tick each wire as you fit it; ticks stay in this browser only.</p>
<div class="scroll"><table class="stack" id="tw"><thead><tr><th>✓</th><th>#</th><th>Signal</th><th>From</th><th>To</th><th>Colour</th><th>cm</th><th>Note</th></tr></thead><tbody>{wire_rows}</tbody></table></div>
</div></section>

<section class="band" style="padding-top:0"><div class="wrap grid">
<div><h2>Solder-side bridges</h2><div class="scroll"><table class="stack"><thead><tr><th>✓</th><th>#</th><th>Net</th><th>Path (corner holes)</th><th>Holes</th></tr></thead><tbody>{br_rows}</tbody></table></div></div>
<div><h2>Parts and holes</h2><div class="scroll"><table class="stack"><thead><tr><th>✓</th><th>Ref</th><th>Value</th><th>Role</th><th>Pins (x,y)</th></tr></thead><tbody>{part_rows}</tbody></table></div></div>
</div></section>
<footer class="band hint" style="padding-top:0"><div class="wrap">Generated by hardware/zero_pcb/gen_zero_pcb.py, which holds the layout and runs the net check. Edit the script, not this page.</div></footer>
<script>
{{
const ft=document.getElementById('ft'),fb=document.getElementById('fb'),vt=document.getElementById('vt'),vb=document.getElementById('vb');
const show=b=>{{ft.classList.toggle('hidden',b);fb.classList.toggle('hidden',!b);vt.setAttribute('aria-pressed',!b);vb.setAttribute('aria-pressed',b)}};
vt.addEventListener('click',()=>show(false));vb.addEventListener('click',()=>show(true));
const hi=(i,on)=>{{for(const id of ['w'+i,'w'+i+'m']){{const g=document.getElementById(id);if(g)g.classList.toggle('hi',on)}}const r=document.querySelector('#tw tr[data-i="'+i+'"]');if(r)r.classList.toggle('hi',on)}};
document.querySelectorAll('.w').forEach(g=>{{g.addEventListener('mouseenter',()=>hi(g.dataset.i,true));g.addEventListener('mouseleave',()=>hi(g.dataset.i,false))}});
document.querySelectorAll('#tw tbody tr').forEach(r=>{{r.addEventListener('mouseenter',()=>hi(r.dataset.i,true));r.addEventListener('mouseleave',()=>hi(r.dataset.i,false))}});
let st={{}};try{{st=JSON.parse(localStorage.getItem('stws-zero-pcb')||'{{}}')}}catch(e){{}}
document.querySelectorAll('.ck').forEach(c=>{{c.checked=!!st[c.dataset.k];c.closest('tr').classList.toggle('done',c.checked);
c.addEventListener('change',()=>{{st[c.dataset.k]=c.checked;c.closest('tr').classList.toggle('done',c.checked);try{{localStorage.setItem('stws-zero-pcb',JSON.stringify(st))}}catch(e){{}}}})}});
}}
</script>
</body></html>'''

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'zero_pcb_layout.html')
with open(out, 'w', encoding='utf-8') as f:
    f.write(PAGE)
print('wrote', out)
