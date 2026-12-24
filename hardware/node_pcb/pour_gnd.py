"""GND pour on the bottom copper (POUR_LAYERS=FB: both sides) after routing (same as the Token Display rev 2.1), then DRC:

    "C:/Program Files/KiCad/10.0/bin/python.exe" PCB/pour_gnd.py

The C3 antenna keep-out (rule area from make_pcb.py) stays empty.
"""
import os
import subprocess
from pathlib import Path

import pcbnew

PCB = Path(__file__).resolve().parent / os.environ.get("BOARD_DIR", "node_rev1") / (os.environ.get("BOARD_DIR", "node_rev1") + ".kicad_pcb")
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"


def mm(v): return pcbnew.FromMM(v)


board = pcbnew.LoadBoard(str(PCB))
gnd = board.GetNetsByName()["GND"].GetNetCode()


def _d(a, b):
    try:
        return ((a.x - b.x) ** 2 + (a.y - b.y) ** 2) ** 0.5
    except AttributeError:          # item whose point API did not come back as VECTOR2I: treat as far away
        return float("inf")


def drop_dangling(board):
    """Remove router stubs: track segments (and vias) with an end that touches nothing of their net."""
    near = mm(0.05)
    removed = 0
    while True:
        items = list(board.GetTracks())
        pads = [p for fp in board.GetFootprints() for p in fp.Pads()]
        dead = None
        for t in items:
            if t.GetClass() == "PCB_VIA":
                ends = [t.GetPosition()]
            else:
                ends = [t.GetStart(), t.GetEnd()]
            for e in ends:
                hit = any(p.GetNetCode() == t.GetNetCode() and p.HitTest(e) for p in pads)
                for o in items:
                    if hit:
                        break
                    if o is t or o.GetNetCode() != t.GetNetCode():
                        continue
                    if o.GetClass() == "PCB_VIA":
                        hit = _d(o.GetPosition(), e) <= o.GetWidth(pcbnew.F_Cu) / 2
                    else:
                        hit = _d(o.GetStart(), e) < near or _d(o.GetEnd(), e) < near or o.HitTest(e, 0)
                if t.GetClass() == "PCB_VIA" and hit:
                    # a via needs tracks on it from both sides of the board to be useful: count them
                    sides = {o.GetLayer() for o in items if o is not t and o.GetClass() != "PCB_VIA" and o.GetNetCode() == t.GetNetCode()
                             and (_d(o.GetStart(), e) < near or _d(o.GetEnd(), e) < near)}
                    hit = len(sides) >= 2 or any(p.GetNetCode() == t.GetNetCode() and p.HitTest(e) for p in pads)
                if not hit:
                    dead = t
                    break
            if dead:
                break
        if not dead:
            return removed
        board.Remove(dead)
        removed += 1


# stubs are removed after the pour, from KiCad's own DRC list (drop_dangling() breaks KiCad 10's track list)
for z in [z for z in board.Zones() if not z.GetIsRuleArea()]:
    board.Delete(z)
bb = board.GetBoardEdgesBoundingBox()
# POUR_LAYERS: "B" = bottom only (default), "FB" = both sides (node_rev1: ties GND islands through vias / THT pads)
for side in os.environ.get("POUR_LAYERS", "B"):
    z = pcbnew.ZONE(board)
    z.SetLayer(pcbnew.B_Cu if side == "B" else pcbnew.F_Cu)
    z.SetNetCode(gnd)
    z.SetLocalClearance(mm(0.5))
    z.SetMinThickness(mm(0.3))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.5))
    z.SetThermalReliefSpokeWidth(mm(0.6))
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    o = z.Outline()
    o.NewOutline()
    for x, y in [(bb.GetLeft(), bb.GetTop()), (bb.GetRight(), bb.GetTop()), (bb.GetRight(), bb.GetBottom()), (bb.GetLeft(), bb.GetBottom())]:
        o.Append(x, y)
    board.Add(z)
pcbnew.ZONE_FILLER(board).Fill(board.Zones())
board.Save(str(PCB))

# stubs my geometry check above can miss: let KiCad's DRC name them, delete, refill, repeat
import json
for _ in range(6):
    jr = PCB.with_name("drc_stubs.json")
    subprocess.run([CLI, "pcb", "drc", "--format", "json", "-o", str(jr), str(PCB)], capture_output=True, text=True)
    stubs = {it["uuid"] for v in json.loads(jr.read_text(encoding="utf-8")).get("violations", [])
             if v.get("type") in ("track_dangling", "via_dangling") for it in v.get("items", [])}
    jr.unlink()
    board = pcbnew.LoadBoard(str(PCB))
    dead = [t for t in board.GetTracks() if t.m_Uuid.AsString() in stubs]
    if not dead:
        break
    for t in dead:
        board.Remove(t)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(str(PCB))
    print("DRC stubs removed:", len(dead))
rpt = PCB.with_name("drc.rpt")
subprocess.run([CLI, "pcb", "drc", "--schematic-parity", "-o", str(rpt), str(PCB)], capture_output=True, text=True)
for line in rpt.read_text(encoding="utf-8", errors="replace").splitlines():
    if line.startswith("**") and ("Found" in line or "violations" in line):
        print(line)
