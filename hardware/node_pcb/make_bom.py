"""BOM + pick-and-place for the SMT fabricator, from the KiCad netlist (owner 2026-12-25: the BOM we send must say which
parts are specific to this product, so the assembler does not swap them for a "similar" part).

    python hardware/node_pcb/make_bom.py        -> <board>/fab/<NAME>_BOM.csv + <NAME>_CPL.csv

Columns: Item, Designators, Qty, Value, Package, Mount (SMT / THT), Part rule, Spec / note for the assembler,
Example part, Fit. Part rule:
    EXACT PART       - only this part number (or the listed equivalents); no substitution without asking Jenix
    SPEC MUST MATCH  - any brand, but every value in the note must be met
    GENERIC          - any brand, standard part
"""
import csv
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOARD = os.environ.get("BOARD_DIR", "node_rev1")
NAME = {"node_rev1": "JNX-2WS-N_rev1"}.get(BOARD, BOARD)
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
EX, SP, GN = "EXACT PART", "SPEC MUST MATCH", "GENERIC"

# key: reference (checked first) or value -> (rule, note, example part, fit)
NOTES = {
    "U1": (EX, "ESP32-C3-WROOM-02 with PCB antenna, 4 MB flash. Not the -02U (IPEX) version. Supplied blank: Jenix flashes "
               "the firmware after assembly. Keep the antenna end free of metal.", "Espressif ESP32-C3-WROOM-02-N4", "Fit"),
    "U2": (EX, "Buck regulator 5.0 V FIXED version (not ADJ), TO-263-5, input up to 40 V.", "LM2596S-5.0 (TI / onsemi)", "Fit"),
    "U3": (SP, "3.3 V FIXED LDO, SOT-223, 1 A.", "AMS1117-3.3", "Fit"),
    "U4": (SP, "Quad buffer with TTL-level inputs at 5 V supply (VIH max 2.0 V), SOIC-14, 74x125 pinout (active-LOW OE). "
               "Accepted: 74HCT125 or 74AHCT125, any brand. NOT accepted: 74HC125 / 74AHC125 / 74LVC125 (no level shift) "
               "and 74x126 (OE active-HIGH: outputs stay off).",
           "74HCT125D, SN74HCT125DR, SN74AHCT125DR", "Fit"),
    "U5": (EX, "NS4168 I2S class-D amplifier, eSOP-8 with exposed pad. The exposed pad MUST be soldered to the board "
               "(there is a hole under it for soldering from the back).", "Nsiway NS4168", "Fit"),
    "U6": (SP, "Dual op-amp, rail-to-rail in/out, 1.8-6 V, SOIC-8, MCP6002 pinout.", "MCP6002-I/SN", "Fit"),
    "U7": (EX, "3.3 V RS485 transceiver, SOIC-8. Do NOT fit MAX485 / SP485 (5 V parts): they do not work at 3.3 V.",
           "SP3485EN-L/TR or MAX3485ESA+", "Fit"),
    "D7": (EX, "SM712 asymmetric RS485 TVS (-7 / +12 V), SOT-23, pin 3 = common. Not a generic SOT-23 TVS / ESD diode.",
           "Semtech SM712.TCT", "Fit"),
    "D8": (SP, "LED GREEN 1206 (RS485 RX), 565-575 nm (yellow-green), Vf about 2.0-2.2 V. NOT 520-525 nm bright green "
               "(Vf about 3 V, too dim at 3.3 V). Cathode mark as on silkscreen.", "", "Fit"),
    "D9": (SP, "LED RED 1206 (RS485 TX), 620-630 nm, Vf about 2.0 V. Cathode mark as on silkscreen.", "", "Fit"),
    "F2": (SP, "Resettable PTC fuse 1206, hold 0.05 A, Vmax at least 30 V (the bus +V may be wired to A/B by mistake). "
               "Confirm Vmax with the supplier before buying.", "", "Fit"),
    "F1": (SP, "PTC resettable fuse, radial 5.08 mm, hold 0.75 A, Vmax 60 V (input up to 28 V).", "", "Fit"),
    "D3": (EX, "TVS unidirectional 26 V standoff, SMB, cathode band as on silkscreen.", "SMBJ26A", "Fit"),
    "SS34": (SP, "Schottky 3 A 40 V, SMA, cathode band as on silkscreen.", "SS34", "Fit"),
    "L1": (SP, "Power inductor 33 uH, saturation current at least 3 A, shielded, 12 x 12 mm SMD.", "", "Fit"),
    "C1": (SP, "Aluminium electrolytic 470 uF, 50 V or higher, 105 C, D10 mm, pitch 5 mm.", "", "Fit"),
    "C3": (SP, "Aluminium electrolytic 220 uF 16 V, LOW-ESR, 105 C, D8 mm, pitch 3.5 mm (buck output).", "", "Fit"),
    "C5": (SP, "Aluminium electrolytic 22 uF 16 V or higher, 105 C, D5 mm, pitch 2.0 mm.", "", "Fit"),
    "C11": (SP, "Aluminium electrolytic 100 uF 16 V or higher, 105 C, D6.3 mm, pitch 2.5 mm.", "", "Fit"),
    "C13": (SP, "Aluminium electrolytic 47 uF 16 V or higher, 105 C, D5 mm, pitch 2.0 mm.", "", "Fit"),
    "C16": (SP, "MLCC 220 pF 1206, C0G / NP0 (audio filter).", "", "Fit"),
    "C18": (SP, "MLCC 4.7 nF 1206, C0G / NP0 preferred, X7R accepted (audio filter).", "", "Fit"),
    "C19": (SP, "MLCC 10 uF 1206, X5R or X7R, 16 V or higher.", "", "Fit"),
    "100nF": (GN, "MLCC 100 nF 1206 X7R 50 V.", "", "Fit"),
    "1uF": (GN, "MLCC 1 uF 1206 X7R 25 V or higher.", "", "Fit"),
    "D5": (GN, "LED 5 mm THT, GREEN diffused (status).", "", "Fit"),
    "D6": (GN, "LED 5 mm THT, RED diffused (MIC LIVE).", "", "Fit"),
    "J1": (SP, "Screw terminal 4 pin, 5.08 mm pitch (KF128 / MKDS 1.5 equivalent), wire entry to the board edge. "
               "Pluggable 5.08 terminal accepted if the footprint matches.", "", "Fit"),
    "J3": (SP, "DC jack 2.1 mm, centre pin positive, horizontal THT (DC-005 style, BarrelJack_Horizontal footprint).", "", "Fit"),
    "J4": (SP, "Screw terminal 2 pin, 5.08 mm pitch (speaker).", "", "Fit"),
    "J10": (SP, "Wire-to-board socket 2 pin, 1.25 mm pitch, vertical THT, Molex PicoBlade 53047-0210 footprint "
                "(MX1.25 clones OK). Pin 1 = MIC+. Mates the IP-camera style electret mic lead (supplied by Jenix).",
            "Molex 53047-0210 or MX1.25-2P vertical", "Fit"),
    "J9": (GN, "2.54 mm male pin header 1x2 (remote PTT).", "", "Fit"),
    "JP1": (GN, "2.54 mm header 1x2 + one jumper shunt supplied loose (fitted only on the last node of the bus).", "", "Fit"),
    "JP3": (GN, "2.54 mm header 1x2 + one jumper shunt supplied loose (power link, set per site).", "", "Fit"),
    "SW1": (SP, "Tactile switch 12 x 12 mm THT, 4 pin (PTT), with cap.", "", "Fit"),
    "R25": (GN, "Resistor 120 R 1206 1% (terminator, used with jumper JP1).", "", "Fit"),
}
NOTES["F3"] = NOTES["F2"]
NOTES["J2"] = NOTES["J1"]
RS485_REFS = set()
SKIP = ("H",)                                   # mounting holes: not parts

SMD_HINT = ("_1206_", "SOT-", "SOIC", "SOD-", "D_SMA", "D_SMB", "TO-263", "L_12x12", "WROOM")


def parts(net):
    t = net.read_text(encoding="utf-8")
    return re.findall(r'\(comp\s*\(ref "([^"]+)"\)\s*\(value "([^"]*)"\)\s*\(footprint "([^"]*)"\)', t)


def natkey(r):
    m = re.match(r"([A-Z]+)(\d+)", r)
    return (m.group(1), int(m.group(2))) if m else (r, 0)


def main():
    d = HERE / BOARD
    fab = d / "fab"
    fab.mkdir(exist_ok=True)
    groups = {}
    for ref, val, fp in parts(d / f"{BOARD}.net"):
        if ref.startswith(SKIP) and not ref.startswith("HDR"):
            continue
        note = NOTES.get(ref) or NOTES.get(val)
        if note is None:
            if ref[0] == "R":
                note = (GN, f"Resistor {val} 1206, 1%, 1/4 W.", "", "Fit")
            elif ref[0] == "J":
                note = (GN, "2.54 mm male pin header, straight (programming / service).", "", "Fit")
            else:
                note = (GN, "", "", "Fit")
        rule, text, example, fit = note
        if ref in RS485_REFS and fit == "Fit":
            fit = RS485
        package = fp.split(":")[-1]
        mount = "SMT" if any(h in package for h in SMD_HINT) else "THT"
        key = (val, package, rule, text, example, fit, mount)
        groups.setdefault(key, []).append(ref)
    rows = sorted(groups.items(), key=lambda kv: (kv[0][6] != "SMT", natkey(sorted(kv[1], key=natkey)[0])))
    out = fab / f"{NAME}_BOM.csv"
    with open(out, "w", newline="", encoding="utf-8-sig") as f:      # utf-8-sig: opens cleanly in Excel
        w = csv.writer(f)
        w.writerow([f"Jenix {NAME} - BOM for assembly (per board). Part rule: EXACT PART = no substitution without asking "
                    "Jenix; SPEC MUST MATCH = any brand meeting every value in the note; GENERIC = any brand."])
        w.writerow(["General: resistors 1206 1% 1/4 W, MLCC X7R unless noted. DNP = do not place. Polarity (diodes, "
                    "LEDs, electrolytics, ICs) as on the silkscreen. RS485 parts only for the RS485 variant."])
        w.writerow([])
        w.writerow(["Item", "Designators", "Qty", "Value", "Package", "Mount", "Part rule", "Spec / note for the assembler",
                    "Example part", "Fit"])
        for i, ((val, package, rule, text, example, fit, mount), refs) in enumerate(rows, 1):
            refs = sorted(refs, key=natkey)
            w.writerow([i, ", ".join(refs), len(refs), val, package, mount, rule, text, example, fit])
    print("BOM:", out, len(rows), "lines")
    cpl = fab / f"{NAME}_CPL.csv"
    r = subprocess.run([CLI, "pcb", "export", "pos", "--format", "csv", "--units", "mm", "--side", "both",
                        "--exclude-dnp", "-o", str(cpl), str(d / f"{BOARD}.kicad_pcb")], capture_output=True, text=True)
    print("CPL:", cpl if r.returncode == 0 else r.stderr.strip())


if __name__ == "__main__":
    sys.exit(main())
