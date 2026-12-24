"""Fabrication files for the single-sided Lite box PCB (run after route_pcb.py):

    LITEBOX_DIR=LiteBox_rev2 "C:/Program Files/KiCad/10.0/bin/python.exe" kicad/export_fab.py

- Labels every connection the router left open (from drc.rpt) as a wire link W1, W2 ... on the
  top silkscreen, next to both pads, and lists them in fab/WIRE_LINKS.txt.
- fab/gerber: B.Cu, B.Mask, F.Silkscreen, B.Silkscreen, F.Mask, Edge.Cuts + one Excellon drill
  file (PTH + NPTH merged) -> fab/<name>_gerber.zip for the PCB supplier (order as 1 layer).
- fab/preview_top.png / preview_bottom.png (3D render) to check before ordering.
"""
import itertools
import math
import os
import re
import subprocess
import zipfile
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
OUT = HERE / os.environ.get("BOARD_DIR", "node_rev1")
CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
NAME = "JNX-2WS-N_rev1"


def run(*args):
    r = subprocess.run([CLI, *args], capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"kicad-cli {' '.join(args[:3])} failed:\n{r.stdout}\n{r.stderr}")
    return r.stdout


def _islands(board, net):
    """Pads of one net grouped by the copper that joins them (tracks touching pads / each other)."""
    pads = [p for fp in board.GetFootprints() for p in fp.Pads() if p.GetNetname() == net]
    trks = [t for t in board.GetTracks() if t.GetNetname() == net]
    items = [("pad", p) for p in pads] + [("trk", t) for t in trks]
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    near = pcbnew.FromMM(0.05)
    for i, j in itertools.combinations(range(len(items)), 2):
        (ka, a), (kb, b) = items[i], items[j]
        if ka == kb == "pad":
            continue
        if ka == kb == "trk":
            ea, eb = [a.GetStart(), a.GetEnd()], [b.GetStart(), b.GetEnd()]
            hit = any((p - q).EuclideanNorm() < near for p in ea for q in eb) or \
                any(b.HitTest(p, 0) for p in ea) or any(a.HitTest(q, 0) for q in eb)
        else:
            pad, trk = (a, b) if ka == "pad" else (b, a)
            hit = pad.HitTest(trk.GetStart()) or pad.HitTest(trk.GetEnd())
        if hit:
            parent[find(i)] = find(j)
    groups = {}
    for i, (k, it) in enumerate(items):
        if k == "pad":      # plain data: SWIG objects go stale once the board is edited
            groups.setdefault(find(i), []).append((_name(it), pcbnew.ToMM(it.GetPosition().x),
                                                   pcbnew.ToMM(it.GetPosition().y)))
    return list(groups.values())


def _name(p):
    return f"{p.GetParentFootprint().GetReference()} pin {p.GetNumber()}"


def label_links(pcb):
    """Every net still in pieces gets wire links pad-to-pad (shortest pairs, like a spanning tree)."""
    rpt = (OUT / "drc.rpt").read_text(encoding="utf-8", errors="replace")
    nets = sorted(set(re.findall(r"\[unconnected_items\].*?\n.*?\n.*?\[([^\]]+)\]", rpt)))
    board = pcbnew.LoadBoard(str(pcb))
    islands = {net: _islands(board, net) for net in nets}   # before any Remove(): KiCad 10 SWIG crashes otherwise
    taken = [(pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)) for t in board.GetDrawings()
             if t.GetClass() == "PCB_TEXT" and not re.match(r"W\d+$", t.GetText())]
    taken += [(pcbnew.ToMM(f.GetPosition().x), pcbnew.ToMM(f.GetPosition().y)) for fp in board.GetFootprints()
              for f in fp.GetFields() if f.IsVisible()]
    taken += [(pcbnew.ToMM(pd.GetPosition().x), pcbnew.ToMM(pd.GetPosition().y)) for fp in board.GetFootprints()
              for pd in fp.Pads()]
    for d in list(board.GetDrawings()):              # old link labels from an earlier run
        if d.GetClass() == "PCB_TEXT" and re.match(r"W\d+$", d.GetText()):
            board.Remove(d)
    lines, n = [], 0
    for net in nets:
        groups = islands[net]
        merged = True              # e.g. U1 pin 2 = module GND pin + its prog-header GND hole: joined on the module
        while merged:
            merged = False
            for i, j in itertools.combinations(range(len(groups)), 2):
                if {p[0] for p in groups[i]} & {p[0] for p in groups[j]}:
                    groups[i] += groups.pop(j)
                    merged = True
                    break
        joined = [groups.pop(0)]
        while groups:
            d, gi, p, q = min((math.dist(p[1:], q[1:]), gi, p, q) for gi, g in enumerate(groups)
                              for p in g for j in joined for q in j)
            joined.append(groups.pop(gi))
            n += 1
            for _, x, y in (p, q):
                # the corner next to the pad that is farthest from other text and pads
                spots = [(x + dx, y + dy) for dx, dy in ((1.9, -1.9), (-1.9, -1.9), (-1.9, 1.9), (1.9, 1.9))]
                sx, sy = max(spots, key=lambda c: min(math.dist(c, o) for o in taken))
                taken.append((sx, sy))
                t = pcbnew.PCB_TEXT(board)
                t.SetText(f"W{n}")
                t.SetLayer(pcbnew.F_SilkS)
                t.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(sx), pcbnew.FromMM(sy)))
                t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(1.0), pcbnew.FromMM(1.0)))
                t.SetTextThickness(pcbnew.FromMM(0.15))
                board.Add(t)
            lines.append(f"W{n} ({net.lstrip('/')}, {d:.0f} mm): {p[0]}  <->  {q[0]}")
    board.Save(str(pcb))
    return lines


def main():
    pcb = OUT / f"{OUT.name}.kicad_pcb"
    fab = OUT / "fab"
    ger = fab / "gerber"
    ger.mkdir(parents=True, exist_ok=True)
    for f in ger.iterdir():
        f.unlink()
    links = label_links(pcb)
    (fab / "WIRE_LINKS.txt").write_text(
        "Wire links (insulated wire on the TOP side, soldered to the two pads underneath):\n"
        + ("\n".join(links) if links else "none") + "\n", encoding="utf-8")
    print("\n".join(links) or "no wire links")

    board = pcbnew.LoadBoard(str(pcb))      # 2-layer board (rev 2.1): copper on F.Cu too
    two = any(t.GetLayer() == pcbnew.F_Cu for t in board.GetTracks()) or any(
        z.GetLayer() == pcbnew.F_Cu and not z.GetIsRuleArea() for z in board.Zones())
    run("pcb", "export", "gerbers", "-o", str(ger) + "/", "--layers",
        ("F.Cu," if two else "") + "B.Cu,B.Mask,F.Mask,F.Silkscreen,B.Silkscreen,Edge.Cuts", "--subtract-soldermask", "--no-netlist",       # no net names (e.g. MCU pins) in the files
        "--use-drill-file-origin", str(pcb))
    run("pcb", "export", "drill", "-o", str(ger) + "/", "--format", "excellon", "--excellon-units", "mm",
        "--generate-map", "--map-format", "pdf", str(pcb))
    zpath = fab / f"{NAME}_gerber.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(ger.iterdir()):
            if f.suffix.lower() != ".pdf" and (two or f.suffix.lower() != ".gbrjob"):   # 1 layer: job file says 2, leave it out
                z.write(f, f.name)
    print(f"{zpath.name} ({'2 layers' if two else '1 layer'}): {', '.join(n for n in zipfile.ZipFile(zpath).namelist())}")

    for side in ("top", "bottom"):
        run("pcb", "render", "--side", side, "--width", "1400", "--height", "1600", "--quality", "basic",
            "-o", str(fab / f"preview_{side}.png"), str(pcb))
    run("pcb", "export", "pdf", "-o", str(fab / "bottom_copper_check.pdf"), "--layers", "B.Cu,Edge.Cuts,F.Silkscreen",
        "--mode-single", str(pcb))
    print("previews written")


if __name__ == "__main__":
    main()
