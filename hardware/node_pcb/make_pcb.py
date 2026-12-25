"""Place the Smart Two Way Speaker node parts on the PCB (KiCad python, after make_schematic.py + netlist):

    "C:/Program Files/KiCad/10.0/bin/python.exe" hardware/node_pcb/make_pcb.py

Reads node_rev1/node_rev1.net, places every part, draws the outline (the WROOM-02 antenna hangs past the left edge),
silkscreen labels, and writes node_rev1.kicad_pcb + .dsn for Freerouting (route_pcb.py, ROUTE_LAYERS=2).
Rules: 0.6 mm / 0.3 mm default, Signal 0.4 / 0.25 mm (MCU lines), Bus 1.5 mm (bus +V passes through J1 -> JP3 -> J2).
Zones: top-left MCU + flashing, top-middle PTT + LEDs, top-right mic (far from buck and amp), middle RS485 / 3V3 /
level shifter, bottom power band, bottom edge bus terminals + DC jack, right edge speaker terminal.
"""
import json
import os
import re
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
OUT = HERE / "node_rev1"
JM = HERE / "lib" / "Jenix_Modules.pretty"
STD = Path(r"C:/Program Files/KiCad/10.0/share/kicad/footprints")
W, H = 100.0, 72.0
X0 = 6.0                               # left edge: the WROOM-02 antenna (x 0..6) hangs out past the board
ORIGIN = (40.0, 40.0)

R1206 = ("Resistor_SMD", "R_1206_3216Metric_Pad1.30x1.75mm_HandSolder")
C1206 = ("Capacitor_SMD", "C_1206_3216Metric_Pad1.33x1.80mm_HandSolder")
F1206 = ("Fuse", "Fuse_1206_3216Metric_Pad1.42x1.75mm_HandSolder")
CP5 = ("Capacitor_THT", "CP_Radial_D5.0mm_P2.00mm")
HDR = "Connector_PinHeader_2.54mm"
TB = "TerminalBlock_Phoenix"
SMA = ("Diode_SMD", "D_SMA_Handsoldering")


def row(refs, _kind, x0, y, dx=3.0, rot=90):
    """Standing 1206 parts in a row; the footprint follows the reference (R / C / F), as in the schematic."""
    fp = {"R": R1206, "C": C1206, "F": F1206}
    return {r: (*fp[r[0]], x0 + i * dx, y, rot, False) for i, r in enumerate(refs) if r}


# ref: (library, footprint, x, y, rotation, bottom side)
PLACE = {
    # ---- MCU + flashing (top-left) ----
    "U1": (JM, "ESP32-C3-WROOM-02_NoVias", 13.1, 12.5, 90, False),
    "J5": (HDR, "PinHeader_1x02_P2.54mm_Vertical", 24.0, 11.0, 90, False),     # EN + GND
    "J8": (HDR, "PinHeader_1x02_P2.54mm_Vertical", 30.5, 11.0, 90, False),     # IO9 + GND
    "J6": (HDR, "PinHeader_1x04_P2.54mm_Vertical", 24.0, 17.5, 90, False),    # PROG GND TX RX 5V
    # ---- PTT + LEDs (top-middle) ----
    "SW1": ("Button_Switch_THT", "SW_PUSH-12mm", 38.5, 5.0, 0, False),
    "J9": (HDR, "PinHeader_1x02_P2.54mm_Vertical", 42.0, 20.0, 90, False),
    "D5": ("LED_THT", "LED_D5.0mm", 55.5, 4.5, 0, False),
    "D6": ("LED_THT", "LED_D5.0mm", 55.5, 13.5, 0, False),
    "R7": (*R1206, 63.0, 4.5, 0, False), "R8": (*R1206, 63.0, 13.5, 0, False),
    # ---- mic (top-right) ----
    "J10": ("Connector_Molex", "Molex_PicoBlade_53047-0210_1x02_P1.25mm_Vertical", W - 4.0, 9.6, 270, False),   # 1.25 mm mic plug
    "U6": ("Package_SO", "SOIC-8_3.9x4.9mm_P1.27mm", 83.0, 13.5, 0, False),
    "C13": (*CP5, 90.0, 19.5, 0, False),
    # ---- RS485 (left, under the module) ----
    "U7": ("Package_SO", "SOIC-8_3.9x4.9mm_P1.27mm", 17.0, 31.0, 0, False),
    "R24": (*R1206, 10.0, 29.5, 90, False), "C20": (*C1206, 23.0, 28.5, 90, False),
    "F2": (*F1206, 10.0, 38.0, 90, False), "F3": (*F1206, 13.0, 38.0, 90, False),
    "D7": ("Package_TO_SOT_SMD", "SOT-23", 18.0, 38.0, 0, False),
    "R25": (*R1206, 23.0, 38.0, 90, False),
    "JP1": (HDR, "PinHeader_1x02_P2.54mm_Vertical", 27.0, 36.5, 0, False),
    # RS485 link LEDs next to BUS OUT (site diagnosis): row 1 RX, row 2 TX
    "R26": (*R1206, 56.0, 63.0, 0, False), "D8": ("LED_SMD", "LED_1206_3216Metric_Pad1.42x1.75mm_HandSolder", 61.0, 63.0, 180, False),
    "R27": (*R1206, 56.0, 67.2, 0, False), "D9": ("LED_SMD", "LED_1206_3216Metric_Pad1.42x1.75mm_HandSolder", 61.0, 67.2, 180, False),
    # ---- 3V3 (middle) ----
    "U3": ("Package_TO_SOT_SMD", "SOT-223-3_TabPin2", 37.0, 31.5, 0, False),
    "C5": (*CP5, 33.5, 39.5, 0, False), "C6": (*C1206, 30.5, 26.5, 90, False),
    # ---- level shifter (middle) ----
    "U4": ("Package_SO", "SOIC-14_3.9x8.7mm_P1.27mm", 52.0, 32.0, 0, False),
    "C10": (*C1206, 45.5, 28.0, 90, False),
    "R15": (*R1206, 46.5, 36.5, 90, False),
    # ---- power band ----
    "D1": (*SMA, 11.0, 46.2, 0, False), "D2": (*SMA, 11.0, 51.0, 0, False),
    "F1": (JM, "PTC_Radial_P5.08mm", 18.0, 47.0, 0, False),
    "D3": ("Diode_SMD", "D_SMB_Handsoldering", 30.5, 45.0, 0, False),
    "C1": ("Capacitor_THT", "CP_Radial_D10.0mm_P5.00mm", 27.5, 53.0, 0, False),
    "U2": ("Package_TO_SOT_SMD", "TO-263-5_TabPin3", 52.5, 49.5, 0, False),
    "D4": (*SMA, 58.5, 57.5, 0, False),
    "L1": ("Inductor_SMD", "L_12x12mm_H6mm", 66.0, 48.5, 0, False),
    "C3": ("Capacitor_THT", "CP_Radial_D8.0mm_P3.50mm", 76.0, 48.5, 0, False),
    "C4": (*C1206, 82.0, 54.5, 0, False),
    # ---- bottom edge: bus terminals, power link, DC jack ----
    "J1": (TB, "TerminalBlock_Phoenix_MKDS-1,5-4-5.08_1x04_P5.08mm_Horizontal", 26.0, H - 6.0, 180, False),
    "J2": (TB, "TerminalBlock_Phoenix_MKDS-1,5-4-5.08_1x04_P5.08mm_Horizontal", 50.0, H - 6.0, 180, False),
    "JP3": (HDR, "PinHeader_1x02_P2.54mm_Vertical", 38.5, 47.0, 0, False),
    "J3": ("Connector_BarrelJack", "BarrelJack_Horizontal", 72.0, H - 14.3, 90, False),
    # ---- amp + speaker (bottom-right) ----
    "U5": (JM, "SOIC-8-1EP_HandSolderEP", 84.5, 38.0, 0, False),
    "C11": ("Capacitor_THT", "CP_Radial_D6.3mm_P2.50mm", 84.0, 45.0, 0, False),
    "C12": (*C1206, 84.5, 33.0, 0, False),
    "J4": (TB, "TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal", W - 6.0, 36.0, -90, False),
    # ---- mounting holes ----
    "H1": ("MountingHole", "MountingHole_3.2mm_M3", 36.5, 24.0, 0, False),
    "H2": ("MountingHole", "MountingHole_3.2mm_M3", W - 3.8, 25.0, 0, False),
    "H3": ("MountingHole", "MountingHole_3.2mm_M3", X0 + 3.8, H - 15.4, 0, False),
    "H4": ("MountingHole", "MountingHole_3.2mm_M3", W - 3.8, H - 3.8, 0, False),
}
PLACE.update(row(["R3", "C7", "R4", "R5", "R6", "C8"], C1206, 22.5, 3.0, 2.6))                  # EN RC + strap pull-ups
PLACE["C7"] = (*PLACE["C7"][:4], 270, False)   # GND pad down (open side), EN pad joins R3 on top: as routed
PLACE.update(row(["R9", "R10", "C9"], R1206, 47.5, 20.5))                                  # PTT
PLACE.update(row(["R16", "R17", "C14", "R18", "R19", "C16", "R20", "C17"], R1206, 69.0, 4.0))    # mic row 1
PLACE.update(row(["R21", "C18", "R22", "R23", "C19", "C15"], R1206, 69.0, 20.0))            # mic row 2
PLACE.update(row(["R11", "R12", "R13", "R14"], R1206, 58.5, 31.0))                          # 100R to the amp
PLACE.update(row(["R1", "R2", "C2"], R1206, 71.0, 31.0))                                    # VIN sense
for ref, v in json.loads(os.environ.get("PLACE_JSON", "{}")).items():                      # experiments: {"R1": [x, y, rot]}
    lib, name, *_rest = PLACE[ref]
    PLACE[ref] = (lib, name, v[0], v[1], v[2], PLACE[ref][5])

SIGNAL_NETS = ("/EN", "/U0RXD", "/U0TXD", "/IO9_BOOT", "/I2S_*", "/AMP_*", "/*_5V", "/RS485_*", "/LED_*", "/LED?_A", "/PTT*",
               "/MIC_*", "/VREF*", "/VIN_SENSE")
BUS_NETS = ("/BUS_V", "/BUS_V_OUT")


def mm(v): return pcbnew.FromMM(v)
def at(x, y): return pcbnew.VECTOR2I(mm(x + ORIGIN[0]), mm(y + ORIGIN[1]))


def netlist():
    t = (OUT / f"{OUT.name}.net").read_text(encoding="utf-8")
    pin_net = {}
    for blk in re.split(r"\(net\s*\(code", t[t.find("(nets"):])[1:]:
        name = re.search(r'\(name "([^"]+)"\)', blk).group(1)
        for ref, pin in re.findall(r'\(ref "([^"]+)"\)\s*\(pin "([^"]+)"\)', blk):
            pin_net[(ref, pin)] = name
    values = dict(re.findall(r'\(comp\s*\(ref "([^"]+)"\)\s*\(value "([^"]*)"\)', t))
    return pin_net, values


def seg(board, layer, a, b, w=0.15):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetLayer(layer)
    s.SetWidth(mm(w))
    s.SetStart(at(*a))
    s.SetEnd(at(*b))
    board.Add(s)


def silk(board, txt, x, y, size=1.0, layer=pcbnew.F_SilkS, angle=0):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(txt)
    t.SetLayer(layer)
    t.SetPosition(at(x, y))
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(max(0.15, size * 0.15)))
    t.SetTextAngleDegrees(angle)
    if layer == pcbnew.B_SilkS:
        t.SetMirrored(True)
    board.Add(t)


def pad_xy(board, ref, num):
    p = next(p for p in board.FindFootprintByReference(ref).Pads() if p.GetNumber() == num)
    return pcbnew.ToMM(p.GetPosition().x) - ORIGIN[0], pcbnew.ToMM(p.GetPosition().y) - ORIGIN[1]


def netclass(ds, name, track, clear, via, drill, prio, patterns):
    nc = pcbnew.NETCLASS(name)
    nc.SetTrackWidth(mm(track))
    nc.SetClearance(mm(clear))
    nc.SetViaDiameter(mm(via))
    nc.SetViaDrill(mm(drill))
    nc.SetPriority(prio)
    ds.m_NetSettings.SetNetclass(name, nc)
    for pat in patterns:
        ds.m_NetSettings.SetNetclassPatternAssignment(pat, name)


def main():
    board = pcbnew.BOARD()
    ds = board.GetDesignSettings()
    ds.SetCopperLayerCount(2)
    ds.m_TrackMinWidth = mm(0.4)
    ds.m_MinClearance = mm(0.25)
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetTrackWidth(mm(0.6))            # 0.6 mm carries 1.5 A; 0.3 mm gap lets power reach the 1.27 mm SOIC pins
    nc.SetClearance(mm(0.3))
    nc.SetViaDiameter(mm(1.2))
    nc.SetViaDrill(mm(0.6))
    netclass(ds, "Signal", 0.4, 0.25, 1.1, 0.6, 0, SIGNAL_NETS)
    netclass(ds, "Bus", 1.5, 0.5, 1.6, 0.8, 1, BUS_NETS)

    pin_net, values = netlist()
    nets = {}
    for name in sorted(set(pin_net.values())):
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
        nets[name] = n

    missing = sorted(set(r for r, _ in pin_net) - set(PLACE))
    if missing:
        raise SystemExit(f"not placed: {missing}")
    for ref, (lib, name, x, y, rot, bottom) in PLACE.items():
        path = lib if isinstance(lib, Path) else STD / f"{lib}.pretty"
        fp = pcbnew.FootprintLoad(str(path), name)
        if fp is None:
            raise SystemExit(f"footprint not found: {path}/{name}")
        fp.SetReference(ref)
        fp.SetValue(values.get(ref, ref))
        fp.SetFPID(pcbnew.LIB_ID("Jenix_Modules" if path == JM else path.stem, name))
        fp.SetPosition(at(x, y))
        fp.SetOrientationDegrees(rot)
        board.Add(fp)
        if bottom:
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        for pad in fp.Pads():
            net = pin_net.get((ref, pad.GetNumber()))
            if net:
                pad.SetNet(nets[net])
        fp.Value().SetVisible(False)
        if ref.startswith("H"):
            fp.Reference().SetVisible(False)
        t = fp.Reference()
        t.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
        t.SetTextThickness(mm(0.15))

    for ref, (lib, name, x, y, rot, bottom) in PLACE.items():
        if rot in (90, 270) and name.startswith(("R_1206", "C_1206", "Fuse_1206")):
            t = board.FindFootprintByReference(ref).Reference()
            t.SetPosition(at(x, y + 4.4))
            t.SetTextAngleDegrees(90)
    for a, b in [((X0, 0), (W, 0)), ((W, 0), (W, H)), ((W, H), (X0, H)), ((X0, H), (X0, 0))]:
        seg(board, pcbnew.Edge_Cuts, a, b, 0.1)

    # ---- pin labels ----
    def labels(ref, names, dx, dy, size=0.8):
        for num, txt in names:
            x, y = pad_xy(board, ref, num)
            silk(board, txt, x + dx, y + dy, size)
        board.FindFootprintByReference(ref).Reference().SetVisible(False)
    labels("J5", [("1", "EN"), ("2", "GND")], 0, 2.3)
    labels("J8", [("1", "IO9"), ("2", "GND")], 0, 2.3)
    labels("J6", [("1", "GND"), ("2", "TX"), ("3", "RX"), ("4", "5V")], 0, 2.3)
    labels("J9", [("1", "PTT"), ("2", "GND")], 0, -2.3)
    labels("J10", [("1", "MIC+"), ("2", "GND")], -3.2, 0)
    labels("JP1", [("1", "TERM")], 0, -2.3)
    labels("JP3", [], 0, 0)
    silk(board, "PWR LINK", 36.6, 48.3, 0.8, pcbnew.F_SilkS, 90)
    for ref in ("J1", "J2"):
        labels(ref, [("1", "A"), ("2", "B"), ("3", "+V"), ("4", "GND")], 0, -7.0, 1.2)
    silk(board, "BUS IN", 18.4, H - 15.2, 1.2)
    silk(board, "BUS OUT", 42.4, H - 15.2, 1.2)
    labels("J4", [], 0, 0)
    silk(board, "SPK+", W - 6.0, 31.6, 1.0)
    silk(board, "SPK-", W - 6.0, 45.6, 1.0)
    labels("J3", [], 0, 0)
    silk(board, "DC 12-24V", 80.2, H - 6.0, 0.8, pcbnew.F_SilkS, 90)
    board.FindFootprintByReference("SW1").Reference().SetVisible(False)
    board.FindFootprintByReference("C1").Reference().SetPosition(at(23.0, 54.0))
    board.FindFootprintByReference("D4").Reference().SetPosition(at(58.5, 60.2))
    for ref, (x, y) in {"R26": (56.0, 61.3), "D8": (61.0, 61.3), "R27": (56.0, 65.5), "D9": (61.0, 65.5)}.items():
        t = board.FindFootprintByReference(ref).Reference()
        t.SetVisible(True)
        t.SetTextAngleDegrees(0)
        t.SetPosition(at(x, y))
    silk(board, "RX", 65.0, 63.0, 0.8)
    silk(board, "TX", 65.0, 67.2, 0.8)
    silk(board, "RX+TX blink = OK", 59.8, 70.3, 0.8)
    board.FindFootprintByReference("C11").Reference().SetPosition(at(89.6, 48.2))
    for p in board.FindFootprintByReference("U5").Pads():      # eSOP-8: pins sit 0.3 mm from the exposed pad
        p.SetLocalClearance(mm(0.25))
    silk(board, "PTT", 44.75, 7.5, 1.5)
    silk(board, "STATUS", 59.5, 8.8, 0.8)
    silk(board, "MIC LIVE", 59.5, 17.8, 0.8)
    silk(board, "Jenix 2-Way Speaker", 11.0, 12.5, 1.0, pcbnew.B_SilkS, 90)
    silk(board, "JNX-2WS-N rev 1", 13.5, 12.5, 1.0, pcbnew.B_SilkS, 90)
    silk(board, "S/N ______  QC ___", 16.0, 12.5, 0.9, pcbnew.B_SilkS, 90)

    OUT.mkdir(exist_ok=True)
    pcb = OUT / f"{OUT.name}.kicad_pcb"
    ds.m_NetSettings.RecomputeEffectiveNetclasses()
    board.SynchronizeNetsAndNetClasses(True)
    board.Save(str(pcb))
    ok = pcbnew.ExportSpecctraDSN(board, str(pcb.with_suffix(".dsn")))
    print(f"wrote {pcb.name}, {len(board.GetFootprints())} parts, {len(nets)} nets, DSN {'ok' if ok else 'FAILED'}")


if __name__ == "__main__":
    main()
