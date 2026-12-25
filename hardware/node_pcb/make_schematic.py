"""Schematic of the Jenix Smart Two Way Speaker node rev 1 (JNX-2WS-N): one classroom / ward unit on the RS485 bus.

    python hardware/node_pcb/make_schematic.py   -> node_rev1/node_rev1.kicad_sch (+ project, lib tables)

Follows PROJECT_MASTER.md v2 (sections 3 and 4), with the owner's decisions of 2026-12-24:
- power from the bus pair OR a local 12 V adapter (diode-OR), 12 V normal, 24 V allowed; JP3 splits power segments
- LM2596S-5.0 buck (40 V part, 28 V max in service), AMS1117-3.3 for the module / transceiver / mic
- NS4168 I2S class-D amp. Its inputs need 0.7 x VDD (3.5 V at 5 V), so a 74HCT125 / 74AHCT125 (TTL inputs, VIH 2.0 V) lifts the 3.3 V I2S lines to 5 V
- electret mic + MCP6002 preamp, 3.3 V RS485 transceiver with PTC + SM712 protection, PTT button + remote PTT header
- flashing exactly as the SmartCall receiver rev 2: PROG (GND TX RX 5V) + separate EN/GND and IO9/GND pairs
Connections are net labels and power symbols on short stubs, so ERC checks every pin.
"""
import json
import re
import uuid
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "node_rev1"
PROJECT = OUT.name
STOCK = Path(r"C:/Program Files/KiCad/10.0/share/kicad/symbols")
ROOT_UUID = "3c5f0a9e-7d21-4b6c-9e84-52a1f0d7b913"
G = 2.54
REV = "1"


def uid(): return str(uuid.uuid4())
def f(v): return f"{v:.4f}".rstrip("0").rstrip(".")


def block(text, name):
    i = text.find(f'(symbol "{name}"')
    if i < 0:
        raise KeyError(name)
    d = 0
    for j in range(i, len(text)):
        if text[j] == "(":
            d += 1
        elif text[j] == ")":
            d -= 1
            if d == 0:
                return text[i:j + 1]


def pins_of(blk):
    out = {}
    for m in re.finditer(r'\(pin \w+ \w+\s*\(at ([-\d.]+) ([-\d.]+) (\d+)\).*?\(name "([^"]*)".*?\(number "([^"]*)"', blk, re.S):
        x, y, a, name, num = m.groups()
        out[num] = (name, float(x), float(y), int(a))
    return out


def box(name, left, right, desc=""):
    """Plain IC box: left / right = [(number, name), ...] top to bottom. All pins passive (power via symbols)."""
    n = max(len(left), len(right))
    top = (n - 1) / 2 * G
    hw = 10.16 if max(len(p[1]) for p in left + right) > 4 else 7.62
    s = (f'(symbol "{name}" (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes)\n'
         f'  (property "Reference" "U" (at 0 {f(top + 2 * G)} 0) (effects (font (size 1.27 1.27))))\n'
         f'  (property "Value" "{name}" (at 0 {f(-top - 2 * G)} 0) (effects (font (size 1.27 1.27))))\n'
         f'  (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
         f'  (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
         f'  (property "Description" "{desc}" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
         f'  (symbol "{name}_0_1" (rectangle (start {f(-hw)} {f(top + G)}) (end {f(hw)} {f(-top - G)}) '
         f'(stroke (width 0.254) (type default)) (fill (type background))))\n  (symbol "{name}_1_1"\n')
    for side, pins in ((-1, left), (1, right)):
        for i, (num, pname) in enumerate(pins):
            x, y, a = side * (hw + G), top - i * G, 0 if side < 0 else 180
            s += (f'    (pin passive line (at {f(x)} {f(y)} {a}) (length 2.54) (name "{pname}" (effects (font (size 1.27 1.27))))'
                  f' (number "{num}" (effects (font (size 1.27 1.27)))))\n')
    return s + "  )\n)"


OWN = {
    "LM2596S-5.0": box("LM2596S-5.0", [("1", "VIN"), ("5", "~{ON}/OFF")], [("2", "OUT"), ("4", "FB"), ("3", "GND")],
                       "3 A step-down, fixed 5 V, 40 V max in, TO-263-5"),
    "74AHCT125": box("74AHCT125", [("2", "1A"), ("5", "2A"), ("9", "3A"), ("12", "4A"), ("1", "1~{OE}"), ("4", "2~{OE}"),
                                   ("10", "3~{OE}"), ("13", "4~{OE}")],
                     [("3", "1Y"), ("6", "2Y"), ("8", "3Y"), ("11", "4Y"), ("14", "VCC"), ("7", "GND")],
                     "quad buffer, TTL inputs (3.3 V logic in, 5 V out), SOIC-14"),
    "NS4168": box("NS4168", [("3", "BCLK"), ("2", "LRCLK"), ("4", "SDATA"), ("1", "CTRL")],
                  [("8", "VoP"), ("5", "VoN"), ("6", "VDD"), ("7", "GND"), ("9", "EP")],
                  "2.5 W I2S class-D mono amp, eSOP-8 (Nsiway). CTRL: <0.4 V off, 0.9-1.15 V left, >1.5 V right"),
    "MCP6002": box("MCP6002", [("3", "+INA"), ("2", "-INA"), ("5", "+INB"), ("6", "-INB")],
                   [("1", "OUTA"), ("7", "OUTB"), ("8", "VDD"), ("4", "VSS")], "dual rail-to-rail op-amp, 1 MHz, SOIC-8"),
    "SP3485": box("SP3485", [("4", "DI"), ("3", "DE"), ("2", "~{RE}"), ("1", "RO")], [("6", "A"), ("7", "B"), ("8", "VCC"), ("5", "GND")],
                  "3.3 V RS485 transceiver, SOIC-8, MAX3485 / SP3485 pinout"),
    "SM712": box("SM712", [("1", "IO1"), ("2", "IO2")], [("3", "GND")], "RS485 TVS array -7 / +12 V, SOT-23"),
}
LIBS = {"RF_Module:ESP32-C3-WROOM-02": block((STOCK / "RF_Module.kicad_sym").read_text(encoding="utf-8"), "ESP32-C3-WROOM-02"),
        "Regulator_Linear:AP1117-15": block((STOCK / "Regulator_Linear.kicad_sym").read_text(encoding="utf-8"), "AP1117-15")}
for lib, n in [("Device", "R"), ("Device", "C"), ("Device", "C_Polarized"), ("Device", "D_Schottky"), ("Device", "D_TVS"),
               ("Device", "LED"), ("Device", "Polyfuse"), ("Device", "L"), ("Switch", "SW_Push"),
               ("Connector_Generic", "Conn_01x02"), ("Connector_Generic", "Conn_01x03"), ("Connector_Generic", "Conn_01x04"),
               ("Mechanical", "MountingHole"), ("power", "+5V"), ("power", "+3V3"), ("power", "GND"), ("power", "PWR_FLAG")]:
    LIBS[f"{lib}:{n}"] = block((STOCK / f"{lib}.kicad_sym").read_text(encoding="utf-8"), n)
for n, s in OWN.items():
    LIBS[f"Jenix_Node:{n}"] = s
PINS = {k: pins_of(v) for k, v in LIBS.items()}

items = []
pwr_count = [0]


def place(lib_id, ref, value, x, y, footprint="", fields_dy=None, fx=0.0):
    pins = PINS[lib_id]
    ys = [p[2] for p in pins.values()] or [0]
    top, bot = y - max(ys) - 3.81, y - min(ys) + 3.81
    if fields_dy:
        top, bot = y + fields_dy[0], y + fields_dy[1]
    hide_ref = ref.startswith("#")
    s = (f'  (symbol (lib_id "{lib_id}") (at {f(x)} {f(y)} 0) (unit 1)\n'
         f'    (exclude_from_sim no) (in_bom {"no" if hide_ref or ref.startswith("H") else "yes"}) (on_board {"no" if hide_ref else "yes"}) (dnp no)\n'
         f'    (uuid "{uid()}")\n'
         f'    (property "Reference" "{ref}" (at {f(x + fx)} {f(top)} 0) (effects (font (size 1.27 1.27)){" hide" if hide_ref else ""}))\n'
         f'    (property "Value" "{value}" (at {f(x + fx)} {f(bot)} 0) (effects (font (size 1.27 1.27))))\n'
         f'    (property "Footprint" "{footprint}" (at {f(x)} {f(y)} 0) (effects (font (size 1.27 1.27)) hide))\n'
         f'    (property "Datasheet" "" (at {f(x)} {f(y)} 0) (effects (font (size 1.27 1.27)) hide))\n')
    for num in pins:
        s += f'    (pin "{num}" (uuid "{uid()}"))\n'
    s += f'    (instances (project "{PROJECT}" (path "/{ROOT_UUID}" (reference "{ref}") (unit 1))))\n  )\n'
    items.append(s)
    return {num: (x + px, y - py, a) for num, (name, px, py, a) in pins.items()}


def wire(x1, y1, x2, y2):
    items.append(f'  (wire (pts (xy {f(x1)} {f(y1)}) (xy {f(x2)} {f(y2)})) (stroke (width 0) (type default)) (uuid "{uid()}"))\n')


def stub_end(pt, length=5.08):
    x, y, a = pt
    dx, dy = {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[a]
    ex, ey = x + dx * length, y + dy * length
    wire(x, y, ex, ey)
    return ex, ey, (dx, dy)


def label(pt, net):
    ex, ey, (dx, dy) = stub_end(pt)
    angle = {(-1, 0): 180, (1, 0): 0, (0, -1): 90, (0, 1): 270}[(dx, dy)]
    just = "right" if angle in (180, 270) else "left"
    items.append(f'  (label "{net}" (at {f(ex)} {f(ey)} {angle}) (fields_autoplaced yes)\n'
                 f'    (effects (font (size 1.27 1.27)) (justify {just} bottom)) (uuid "{uid()}"))\n')


def power(pt, net):
    ex, ey, (dx, dy) = stub_end(pt, 2.54)
    pwr_count[0] += 1
    lib = {"GND": "power:GND", "+5V": "power:+5V", "+3V3": "power:+3V3"}[net]
    down = net == "GND"
    place(lib, f"#PWR0{pwr_count[0]:02d}", net, ex, ey, fields_dy=(5.08, 6.35) if down else (-3.81, 3.81))


def flag_on(pt):
    """PWR_FLAG on a pin's stub end: marks the net as driven (power comes in through connectors here)."""
    x, y, a = pt
    pwr_count[0] += 1
    place("power:PWR_FLAG", f"#FLG0{pwr_count[0]:02d}", "PWR_FLAG", x, y, fields_dy=(-5.08, -3.81))


def nc(pt):
    items.append(f'  (no_connect (at {f(pt[0])} {f(pt[1])}) (uuid "{uid()}"))\n')


def text(s, x, y, size=1.27):
    s = s.replace('"', "'")
    items.append(f'  (text "{s}" (exclude_from_sim no) (at {f(x)} {f(y)} 0)\n'
                 f'    (effects (font (size {f(size)} {f(size)})) (justify left bottom)) (uuid "{uid()}"))\n')


def connect(pins, mapping):
    for num, pt in pins.items():
        net = mapping.get(num)
        if net is None:
            nc(pt)
        elif net in ("GND", "+5V", "+3V3"):
            power(pt, net)
        else:
            label(pt, net)


def two(lib_id, ref, value, x, y, fp, n1, n2, fx=3.81):
    """Two-pin part (R, C, L, fuse, diode...): pin 1 -> n1, pin 2 -> n2."""
    p = place(lib_id, ref, value, x, y, fp, fx=fx)
    connect(p, {"1": n1, "2": n2})
    return p


JM = "Jenix_Modules:"
LED1206 = "LED_SMD:LED_1206_3216Metric_Pad1.42x1.75mm_HandSolder"
R1206 = "Resistor_SMD:R_1206_3216Metric_Pad1.30x1.75mm_HandSolder"
C1206 = "Capacitor_SMD:C_1206_3216Metric_Pad1.33x1.80mm_HandSolder"
F1206 = "Fuse:Fuse_1206_3216Metric_Pad1.42x1.75mm_HandSolder"
HDR2 = "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
TB = "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-{}-5.08_1x0{}_P5.08mm_Horizontal"
R, C, CP = "Device:R", "Device:C", "Device:C_Polarized"

# =============== power: bus or local, LM2596 5 V, AMS1117 3.3 V ===============
text("POWER: bus pair (J1 BUS IN) or local 12 V adapter (J3), diode-OR. 12 V normal, 24 V allowed (28 V max).", 4 * G, 6 * G, 1.5)
j1 = place("Connector_Generic:Conn_01x04", "J1", "BUS IN (A B +V GND)", 6 * G, 16 * G, TB.format(4, 4))
connect(j1, {"1": "BUS_A", "2": "BUS_B", "3": "BUS_V", "4": "GND"})
j2 = place("Connector_Generic:Conn_01x04", "J2", "BUS OUT (A B +V GND)", 6 * G, 30 * G, TB.format(4, 4))
connect(j2, {"1": "BUS_A", "2": "BUS_B", "3": "BUS_V_OUT", "4": "GND"})
jp3 = place("Connector_Generic:Conn_01x02", "JP3", "PWR LINK", 16 * G, 30 * G, HDR2)
connect(jp3, {"1": "BUS_V", "2": "BUS_V_OUT"})
text("JP3 PWR LINK fitted: bus +V passes on to the next node. Open: next node starts a new power segment (own supply).", 4 * G, 38 * G)
j3 = place("Connector_Generic:Conn_01x03", "J3", "DC 12V (2.1 mm jack)", 6 * G, 46 * G, "Connector_BarrelJack:BarrelJack_Horizontal")
connect(j3, {"1": "LOCAL_V", "2": "GND", "3": "GND"})
d1 = place("Device:D_Schottky", "D1", "SS34", 22 * G, 16 * G, "Diode_SMD:D_SMA_Handsoldering", fields_dy=(-3.81, 3.81))
connect(d1, {"2": "BUS_V", "1": "VIN_OR"})
d2 = place("Device:D_Schottky", "D2", "SS34", 22 * G, 46 * G, "Diode_SMD:D_SMA_Handsoldering", fields_dy=(-3.81, 3.81))
connect(d2, {"2": "LOCAL_V", "1": "VIN_OR"})
f1 = two("Device:Polyfuse", "F1", "PTC 0.75A 60V", 32 * G, 16 * G, JM + "PTC_Radial_P5.08mm", "VIN_OR", "VIN")
d3 = place("Device:D_TVS", "D3", "SMBJ26A", 40 * G, 18 * G, "Diode_SMD:D_SMB_Handsoldering", fields_dy=(-3.81, 3.81))
connect(d3, {"2": "VIN", "1": "GND"})
c1 = two(CP, "C1", "470uF 50V 105C", 48 * G, 18 * G, "Capacitor_THT:CP_Radial_D10.0mm_P5.00mm", "VIN", "GND")
r1 = two(R, "R1", "150k", 56 * G, 16 * G, R1206, "VIN", "VIN_SENSE")
r2 = two(R, "R2", "10k", 62 * G, 16 * G, R1206, "VIN_SENSE", "GND")
c2 = two(C, "C2", "100nF", 68 * G, 16 * G, C1206, "VIN_SENSE", "GND")
text("VIN_SENSE: 150k / 10k -> IO1 (36 V -> 2.25 V). Node reports its supply to the master (long-bus volume limit).", 52 * G, 26 * G)
u2 = place("Jenix_Node:LM2596S-5.0", "U2", "LM2596S-5.0", 34 * G, 40 * G, "Package_TO_SOT_SMD:TO-263-5_TabPin3")
connect(u2, {"1": "VIN", "5": "GND", "2": "SW", "4": "+5V", "3": "GND"})
d4 = place("Device:D_Schottky", "D4", "SS34", 46 * G, 46 * G, "Diode_SMD:D_SMA_Handsoldering", fields_dy=(-3.81, 3.81))
connect(d4, {"1": "SW", "2": "GND"})
l1 = place("Device:L", "L1", "33uH 3A (12x12)", 52 * G, 40 * G, "Inductor_SMD:L_12x12mm_H6mm", fx=3.81)
connect(l1, {"1": "SW", "2": "+5V"})
c3 = two(CP, "C3", "220uF 16V 105C low-ESR", 60 * G, 40 * G, "Capacitor_THT:CP_Radial_D8.0mm_P3.50mm", "+5V", "GND")
c4 = two(C, "C4", "100nF", 66 * G, 40 * G, C1206, "+5V", "GND")
text("U2 LM2596S-5.0: ON/OFF tied low = always on. D4 SS34 catch diode, L1 33uH, C3 220uF low-ESR. 40 V part.", 26 * G, 52 * G)
u3 = place("Regulator_Linear:AP1117-15", "U3", "AMS1117-3.3", 34 * G, 60 * G, "Package_TO_SOT_SMD:SOT-223-3_TabPin2", fields_dy=(-5.08, 5.08))
connect(u3, {"3": "+5V", "2": "+3V3", "1": "GND"})
c5 = two(CP, "C5", "22uF 16V", 44 * G, 60 * G, "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm", "+3V3", "GND")
c6 = two(C, "C6", "100nF", 50 * G, 60 * G, C1206, "+3V3", "GND")
text("U3 AMS1117-3.3 (tab = 3V3): module, transceiver, mic. C5 electrolytic keeps it stable, C6 at the module.", 26 * G, 68 * G)
# PWR_FLAGs: power enters through connectors, the regulators drive +5V / +3V3 through passive pins
for net, x in (("BUS_V", 76), ("LOCAL_V", 80), ("VIN", 84), ("VIN_OR", 88), ("+5V", 92), ("GND", 100), ("SW", 104)):
    pwr_count[0] += 1
    pt = (x * G, 12 * G)
    place("power:PWR_FLAG", f"#FLG0{pwr_count[0]:02d}", "PWR_FLAG", pt[0], pt[1], fields_dy=(-5.08, -3.81))
    if net in ("+5V", "+3V3", "GND"):
        wire(pt[0], pt[1], pt[0], pt[1] + 2 * G)
        pwr_count[0] += 1
        place({"GND": "power:GND", "+5V": "power:+5V", "+3V3": "power:+3V3"}[net], f"#PWR0{pwr_count[0]:02d}", net,
              pt[0], pt[1] + 2 * G, fields_dy=(5.08, 6.35) if net == "GND" else (-3.81, 3.81))
    else:
        wire(pt[0], pt[1], pt[0], pt[1] + 2 * G)
        items.append(f'  (label "{net}" (at {f(pt[0])} {f(pt[1] + 2 * G)} 270) (fields_autoplaced yes)\n'
                     f'    (effects (font (size 1.27 1.27)) (justify right bottom)) (uuid "{uid()}"))\n')

# =============== ESP32-C3-WROOM-02 ===============
text("MCU: ESP32-C3-WROOM-02 (PROJECT_MASTER v2 section 3 pin plan). Antenna over the board edge, no copper near it.", 4 * G, 78 * G, 1.5)
u1 = place("RF_Module:ESP32-C3-WROOM-02", "U1", "ESP32-C3-WROOM-02 (4MB)", 24 * G, 96 * G, JM + "ESP32-C3-WROOM-02_NoVias")
connect(u1, {"1": "+3V3", "2": "EN", "3": "RS485_DE", "4": "I2S_BCLK", "5": "I2S_LRCK", "6": "I2S_DOUT", "7": "LED_RED",
             "8": "IO9_BOOT", "9": "GND", "10": "AMP_EN", "11": "U0RXD", "12": "U0TXD", "13": "RS485_TX", "14": "RS485_RX",
             "15": "PTT", "16": "LED_GREEN", "17": "VIN_SENSE", "18": "MIC_ADC", "19": "GND"})
text("IO0 MIC_ADC, IO1 VIN_SENSE, IO2 LED_GREEN (low = on), IO3 PTT (low), IO4 RS485_DE, IO5/6/7 I2S BCLK/LRCK/DOUT,", 4 * G, 114 * G)
text("IO8 LED_RED mic live (low = on), IO9 BOOT, IO10 AMP_EN, IO18 RS485_TX, IO19 RS485_RX, IO20/21 PROG only.", 4 * G, 116 * G)
two(R, "R3", "10k", 44 * G, 86 * G, R1206, "+3V3", "EN")
two(C, "C7", "1uF", 50 * G, 86 * G, C1206, "EN", "GND")
for i, (ref, net) in enumerate([("R4", "IO9_BOOT"), ("R5", "LED_RED"), ("R6", "LED_GREEN")]):
    two(R, ref, "10k", (56 + 6 * i) * G, 86 * G, R1206, "+3V3", net)
two(C, "C8", "100nF", 74 * G, 86 * G, C1206, "+3V3", "GND")
text("Strapping pins IO2 / IO8 / IO9 held HIGH (R4-R6) = normal boot; LEDs are active-low so they never pull a strap low.", 40 * G, 94 * G)
# LEDs: 3V3 -> 470R -> LED -> GPIO (active low)
two(R, "R7", "470", 44 * G, 102 * G, R1206, "+3V3", "LEDG_A")
d5 = place("Device:LED", "D5", "GREEN 5mm (status)", 50 * G, 104 * G, "LED_THT:LED_D5.0mm", fields_dy=(-3.81, 3.81))
connect(d5, {"2": "LEDG_A", "1": "LED_GREEN"})
two(R, "R8", "470", 60 * G, 102 * G, R1206, "+3V3", "LEDR_A")
d6 = place("Device:LED", "D6", "RED 5mm (MIC LIVE)", 66 * G, 104 * G, "LED_THT:LED_D5.0mm", fields_dy=(-3.81, 3.81))
connect(d6, {"2": "LEDR_A", "1": "LED_RED"})
# PTT: onboard 12 mm button + remote PTT header in parallel
two(R, "R9", "10k", 44 * G, 112 * G, R1206, "+3V3", "PTT")
two(R, "R10", "1k", 50 * G, 112 * G, R1206, "PTT", "PTT_SW")
two(C, "C9", "100nF", 56 * G, 112 * G, C1206, "PTT", "GND")
sw1 = place("Switch:SW_Push", "SW1", "PTT 12x12", 64 * G, 112 * G, "Button_Switch_THT:SW_PUSH-12mm", fields_dy=(-3.81, 3.81))
connect(sw1, {"1": "PTT_SW", "2": "GND"})
j9 = place("Connector_Generic:Conn_01x02", "J9", "REMOTE PTT", 74 * G, 112 * G, HDR2)
connect(j9, {"1": "PTT_SW", "2": "GND"})
text("PTT: press = talk to reception. J9: second button (desk / bed) in parallel, 2 wires up to a few metres.", 40 * G, 120 * G)

# =============== flashing (same as SmartCall receiver rev 2) ===============
j6 = place("Connector_Generic:Conn_01x04", "J6", "PROG (USB-TTL)", 6 * G, 134 * G, "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical")
connect(j6, {"1": "GND", "2": "U0TXD", "3": "U0RXD", "4": "+5V"})
j5 = place("Connector_Generic:Conn_01x02", "J5", "RESET (EN / GND)", 18 * G, 134 * G, HDR2)
connect(j5, {"1": "EN", "2": "GND"})
j8 = place("Connector_Generic:Conn_01x02", "J8", "BOOT (IO9 / GND)", 28 * G, 134 * G, HDR2)
connect(j8, {"1": "IO9_BOOT", "2": "GND"})
text("Flash: jumper cap on J8 (IO9-GND), short J5 (EN-GND) once, flash, remove the J8 cap, short J5 once more.", 4 * G, 142 * G)
text("J6: 1 GND, 2 TX (to adapter RX), 3 RX (to adapter TX), 4 5V. Unplug the bus / DC jack while the adapter powers the board.", 4 * G, 144 * G)

# =============== speaker amp: 74AHCT125 level shift + NS4168 ===============
text("SPEAKER: I2S 3.3 V -> 74HCT125 or 74AHCT125 (5 V out) -> NS4168 class-D (5 V, 2.5 W into 4 ohm). Inputs need 0.7 x VDD = 3.5 V.", 90 * G, 30 * G, 1.5)
u4 = place("Jenix_Node:74AHCT125", "U4", "74HCT125 / 74AHCT125", 100 * G, 44 * G, "Package_SO:SOIC-14_3.9x8.7mm_P1.27mm")
connect(u4, {"2": "I2S_BCLK", "5": "I2S_LRCK", "9": "I2S_DOUT", "12": "AMP_EN", "1": "GND", "4": "GND", "10": "GND", "13": "GND",
             "3": "BCLK_5V", "6": "LRCK_5V", "8": "DOUT_5V", "11": "CTRL_5V", "14": "+5V", "7": "GND"})
two(C, "C10", "100nF", 112 * G, 54 * G, C1206, "+5V", "GND")
for i, (ref, a, b) in enumerate([("R11", "BCLK_5V", "AMP_BCLK"), ("R12", "LRCK_5V", "AMP_LRCK"), ("R13", "DOUT_5V", "AMP_DIN"),
                                 ("R14", "CTRL_5V", "AMP_CTRL")]):
    two(R, ref, "100", (118 + 6 * i) * G, 40 * G, R1206, a, b)
two(R, "R15", "10k", 118 * G, 54 * G, R1206, "AMP_EN", "GND")
u5 = place("Jenix_Node:NS4168", "U5", "NS4168", 150 * G, 44 * G, JM + "SOIC-8-1EP_HandSolderEP")
connect(u5, {"3": "AMP_BCLK", "2": "AMP_LRCK", "4": "AMP_DIN", "1": "AMP_CTRL", "8": "SPK_P", "5": "SPK_N", "6": "+5V", "7": "GND", "9": "GND"})
two(CP, "C11", "100uF 16V", 162 * G, 54 * G, "Capacitor_THT:CP_Radial_D6.3mm_P2.50mm", "+5V", "GND")
two(C, "C12", "1uF", 168 * G, 54 * G, C1206, "+5V", "GND")
j4 = place("Connector_Generic:Conn_01x02", "J4", "SPEAKER 4-8 ohm 3W", 172 * G, 42 * G, TB.format(2, 2))
connect(j4, {"1": "SPK_P", "2": "SPK_N"})
text("AMP_EN (IO10) LOW at boot (R15) -> CTRL 0 V = amp off, no pop. HIGH -> CTRL 5 V = right channel: firmware sends mono", 90 * G, 64 * G)
text("in both I2S slots. Outputs are bridged: never connect a speaker wire to GND. R11-R14 100R per the datasheet circuit.", 90 * G, 66 * G)

# =============== mic: electret + MCP6002 ===============
text("MIC: electret on a lead, IP-camera type 1.25 mm 2-pin plug (J10) -> MCP6002 stage A gain ~220, 160 Hz - 3.3 kHz -> IO0 ADC.", 90 * G, 76 * G, 1.5)
two(R, "R16", "100", 96 * G, 86 * G, R1206, "+3V3", "MIC_VCC")
two(CP, "C13", "47uF 16V", 102 * G, 86 * G, "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm", "MIC_VCC", "GND")
two(R, "R17", "2.2k", 108 * G, 86 * G, R1206, "MIC_VCC", "MIC_P")
j10 = place("Connector_Generic:Conn_01x02", "J10", "MIC 1.25mm 2P (+ / GND)", 116 * G, 86 * G,
            "Connector_Molex:Molex_PicoBlade_53047-0210_1x02_P1.25mm_Vertical")   # IP-camera mic lead plugs in
connect(j10, {"1": "MIC_P", "2": "GND"})
two(C, "C14", "1uF", 124 * G, 86 * G, C1206, "MIC_P", "MIC_IN")
two(R, "R18", "100k", 130 * G, 86 * G, R1206, "MIC_IN", "VREF")
u6 = place("Jenix_Node:MCP6002", "U6", "MCP6002", 150 * G, 96 * G, "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm")
connect(u6, {"3": "MIC_IN", "2": "MIC_FB", "1": "MIC_OUT", "5": "VREF_DIV", "6": "VREF", "7": "VREF", "8": "MIC_VCC", "4": "GND"})
two(C, "C15", "100nF", 162 * G, 106 * G, C1206, "MIC_VCC", "GND")
two(R, "R19", "220k", 136 * G, 106 * G, R1206, "MIC_OUT", "MIC_FB")
two(C, "C16", "220pF", 142 * G, 106 * G, C1206, "MIC_OUT", "MIC_FB")
two(R, "R20", "1k", 148 * G, 106 * G, R1206, "MIC_FB", "MIC_RG")
two(C, "C17", "1uF", 154 * G, 106 * G, C1206, "MIC_RG", "GND")
two(R, "R21", "1k", 168 * G, 92 * G, R1206, "MIC_OUT", "MIC_ADC")
two(C, "C18", "4.7nF", 174 * G, 92 * G, C1206, "MIC_ADC", "GND")
two(R, "R22", "100k", 136 * G, 118 * G, R1206, "MIC_VCC", "VREF_DIV")
two(R, "R23", "62k", 142 * G, 118 * G, R1206, "VREF_DIV", "GND")
two(C, "C19", "10uF", 148 * G, 118 * G, C1206, "VREF_DIV", "GND")
text("Gain = 1 + R19/R20 = 221 (louder hall: R19 470k, quieter: 100k). R20+C17 = 160 Hz high-pass, R19 || C16 = 3.3 kHz low-pass.", 90 * G, 126 * G)
text("VREF = 1.26 V (R22/R23, buffered by stage B): middle of the C3 ADC range at 12 dB attenuation. R21/C18 anti-alias.", 90 * G, 128 * G)

# =============== RS485 (3.3 V) ===============
text("RS485: 3.3 V transceiver, PTC + SM712 per line, A/B/+V/GND straight through J1 -> J2. Bias only on the master.", 90 * G, 140 * G, 1.5)
u7 = place("Jenix_Node:SP3485", "U7", "SP3485 / MAX3485", 110 * G, 156 * G, "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm")
connect(u7, {"4": "RS485_TX", "3": "RS485_DE", "2": "RS485_DE", "1": "RS485_RX", "6": "RS_A", "7": "RS_B", "8": "+3V3", "5": "GND"})
two(R, "R24", "10k", 96 * G, 166 * G, R1206, "RS485_DE", "GND")
two(C, "C20", "100nF", 122 * G, 166 * G, C1206, "+3V3", "GND")
two("Device:Polyfuse", "F2", "PTC 1206 50mA", 128 * G, 152 * G, F1206, "RS_A", "BUS_A")
two("Device:Polyfuse", "F3", "PTC 1206 50mA", 134 * G, 152 * G, F1206, "RS_B", "BUS_B")
d7 = place("Jenix_Node:SM712", "D7", "SM712", 146 * G, 164 * G, "Package_TO_SOT_SMD:SOT-23")
connect(d7, {"1": "RS_A", "2": "RS_B", "3": "GND"})
two(R, "R25", "120", 152 * G, 152 * G, R1206, "BUS_A", "TERM")
jp1 = place("Connector_Generic:Conn_01x02", "JP1", "TERM (last node only)", 160 * G, 152 * G, HDR2)
connect(jp1, {"1": "TERM", "2": "BUS_B"})
text("DE (IO4) LOW at boot = receive (R24). F2/F3 + SM712: survive +V wired to A or B by mistake (PTC opens).", 90 * G, 174 * G)
# RS485 link LEDs, no GPIO (owner 2026-12-24): D8 RX green lit while RO low = bus data arriving (solid with an idle bus =
# A/B swapped, bias is at the master); D9 TX red lit while DE high = this node answering. Both blinking = link established.
two(R, "R26", "1k", 96 * G, 180 * G, R1206, "+3V3", "RS485_LED_RX")
d8 = place("Device:LED", "D8", "GREEN 1206 (RS485 RX)", 104 * G, 180 * G, LED1206)
connect(d8, {"2": "RS485_LED_RX", "1": "RS485_RX"})
two(R, "R27", "1k", 116 * G, 180 * G, R1206, "RS485_DE", "RS485_LED_TX")
d9 = place("Device:LED", "D9", "RED 1206 (RS485 TX)", 124 * G, 180 * G, LED1206)
connect(d9, {"2": "RS485_LED_TX", "1": "GND"})
text("D8 RX green: blinks = master data arrives, solid = A/B swapped, off = no bus. D9 TX red: blinks = this node answers.", 90 * G, 186 * G)

for i in range(4):
    place("Mechanical:MountingHole", f"H{i + 1}", "M3", (40 + 6 * i) * G, 160 * G, "MountingHole:MountingHole_3.2mm_M3", fields_dy=(-3.81, 3.81))

# =============== write ===============
lib_symbols = ""
for name, blk in LIBS.items():
    short = name.split(":", 1)[1]
    lib_symbols += "    " + blk.replace(f'(symbol "{short}"', f'(symbol "{name}"', 1) + "\n"

sch = (f'(kicad_sch (version 20231120) (generator "eeschema") (generator_version "8.0")\n'
       f'  (uuid "{ROOT_UUID}")\n  (paper "A1")\n'
       f'  (title_block (title "Jenix Smart Two Way Speaker node (JNX-2WS-N) rev 1") (date "{date.today()}") (rev "{REV}")\n'
       f'    (company "Jenix") (comment 1 "ESP32-C3-WROOM-02, RS485 bus node: I2S amp, electret mic, PTT, bus or local 12-24 V")\n'
       f'    (comment 2 "Generated by hardware/node_pcb/make_schematic.py - edit the script, not this file"))\n'
       f'  (lib_symbols\n{lib_symbols}  )\n' + "".join(items) +
       '  (sheet_instances (path "/" (page "1")))\n)\n')

OUT.mkdir(exist_ok=True)
(OUT / f"{PROJECT}.kicad_sch").write_text(sch, encoding="utf-8")
(HERE / "lib" / "Jenix_Node.kicad_sym").write_text(
    '(kicad_symbol_lib (version 20231120) (generator "make_schematic.py")\n' + "\n".join(OWN.values()) + "\n)\n", encoding="utf-8")
SIGNAL_NETS = ("/EN", "/U0RXD", "/U0TXD", "/IO9_BOOT", "/I2S_*", "/AMP_*", "/*_5V", "/RS485_*", "/LED_*", "/LED?_A", "/PTT*",
               "/MIC_*", "/VREF*", "/VIN_SENSE")
pro = OUT / f"{PROJECT}.kicad_pro"
pj = json.loads(pro.read_text(encoding="utf-8")) if pro.exists() else {"meta": {"filename": f"{PROJECT}.kicad_pro", "version": 1}}
classes = pj.setdefault("net_settings", {}).setdefault("classes", [])
for name, prio, vals in (("Default", 2147483647, {"clearance": 0.3, "track_width": 0.6, "via_diameter": 1.2, "via_drill": 0.6}),
                         ("Signal", 0, {"clearance": 0.25, "track_width": 0.4, "via_diameter": 1.1, "via_drill": 0.6}),
                         ("Bus", 1, {"clearance": 0.5, "track_width": 1.5, "via_diameter": 1.6, "via_drill": 0.8})):
    c = next((c for c in classes if c.get("name") == name), None)
    if c is None:
        c = {"name": name, "priority": prio}
        classes.append(c)
    c.update(vals)
pj["net_settings"]["netclass_patterns"] = ([{"netclass": "Signal", "pattern": p} for p in SIGNAL_NETS] +
                                           [{"netclass": "Bus", "pattern": p} for p in ("/BUS_V", "/BUS_V_OUT")])
pj.setdefault("board", {}).setdefault("design_settings", {}).setdefault("rules", {}).update({"min_clearance": 0.25, "min_track_width": 0.4})
pro.write_text(json.dumps(pj, indent=2) + "\n", encoding="utf-8")
(OUT / "sym-lib-table").write_text('(sym_lib_table\n  (version 7)\n  (lib (name "Jenix_Node")(type "KiCad")(uri "${KIPRJMOD}/../lib/Jenix_Node.kicad_sym")(options "")(descr "Jenix node ICs"))\n)\n', encoding="utf-8")
(OUT / "fp-lib-table").write_text('(fp_lib_table\n  (version 7)\n  (lib (name "Jenix_Modules")(type "KiCad")(uri "${KIPRJMOD}/../lib/Jenix_Modules.pretty")(options "")(descr "Jenix modules"))\n)\n', encoding="utf-8")
print(f"wrote {OUT / (PROJECT + '.kicad_sch')}")
