"""Autoroute the SmartCall receiver PCB (copied from the Token Display route_pcb.py) on the BOTTOM copper only, import the tracks, run DRC.

    LITEBOX_DIR=LiteBox_rev2 "C:/Program Files/KiCad/10.0/bin/python.exe" kicad/route_pcb.py

1. LiteBox.dsn (from make_pcb.py) -> LiteBox_1side.dsn with F.Cu marked as a power plane, so
   Freerouting puts every track on B.Cu (no vias, no top tracks).
2. Freerouting 2.1.0 (tools/freerouting) -> LiteBox_1side.ses -> imported into LiteBox.kicad_pcb.
3. kicad-cli DRC -> drc.rpt. Connections the router could not make stay as ratsnest lines:
   each one is a wire link (insulated wire on the top side), listed at the end.
"""
import math
import os
import re
import subprocess
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
OUT = HERE / os.environ.get("BOARD_DIR", "node_rev1")
JAR = Path(r"D:/IOT Device/Ch32 RF PCB/P10 Driver/tools") / "freerouting" / "freerouting-2.1.0.jar"
KICAD_CLI = r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"


def bridge_neighbours(pcb):
    """Short same-net pad pairs (<= 10 mm) the router left open (e.g. HUB12 GND pins, CH32 C5 -> CLK): join them
    with a straight bottom track, kept only if KiCad's DRC finds no new copper error."""
    rpt = pcb.with_name(pcb.stem + "_bridge.rpt")

    def check():
        subprocess.run([KICAD_CLI, "pcb", "drc", "-o", str(rpt), str(pcb)], capture_output=True, text=True)
        return rpt.read_text(encoding="utf-8", errors="replace")

    r = check()
    pairs = re.findall(r"\[unconnected_items\].*?\n.*?\n\s+@\(([\d.]+) mm, ([\d.]+) mm\): PTH pad[^\n]*\n"
                       r"\s+@\(([\d.]+) mm, ([\d.]+) mm\): PTH pad", r)
    errs = len(re.findall(r"^\[(clearance|shorting_items|tracks_crossing|hole_clearance)\]", r, re.M))
    for x1, y1, x2, y2 in pairs:
        a, b = (float(x1), float(y1)), (float(x2), float(y2))
        if math.dist(a, b) > 10.5:        # short open pairs: try a straight track first
            continue
        board = pcbnew.LoadBoard(str(pcb))
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(a[0]), pcbnew.FromMM(a[1])))
        t.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(b[0]), pcbnew.FromMM(b[1])))
        t.SetLayer(pcbnew.B_Cu)
        t.SetWidth(pcbnew.FromMM(0.8))
        pad = next(p for fp in board.GetFootprints() for p in fp.Pads() if p.HitTest(t.GetStart()))
        t.SetNet(pad.GetNet())
        board.Add(t)
        backup = pcb.read_bytes()
        board.Save(str(pcb))
        r2 = check()
        if len(re.findall(r"^\[(clearance|shorting_items|tracks_crossing|hole_clearance)\]", r2, re.M)) > errs:
            pcb.write_bytes(backup)
            print(f"bridge {a}-{b}: would break clearance, left as a wire link")
        else:
            print(f"bridge {a}-{b}: joined with a bottom track ({pad.GetNetname()})")
    if rpt.exists():
        rpt.unlink()


def main():
    pcb = OUT / os.environ.get("PCB_NAME", f"{OUT.name}.kicad_pcb")     # variants: PCB_NAME=try_x.kicad_pcb
    dsn = pcb.with_suffix(".dsn")
    one = pcb.with_name(pcb.stem + "_1side.dsn")
    t = dsn.read_text(encoding="utf-8")
    two = os.environ.get("ROUTE_LAYERS", "1") == "2"      # rev 2.1: 2-layer board, tracks on both sides + vias
    t2 = t if two else t.replace("(layer F.Cu\n      (type signal)", "(layer F.Cu\n      (type power)", 1)
    if t2 == t and not two:
        raise SystemExit("could not mark F.Cu as a plane in the DSN")
    one.write_text(t2, encoding="utf-8")
    # Freerouting is not deterministic and its own "unrouted" count does not always match what
    # KiCad imports: import every run, let KiCad's DRC count the open connections, keep the best.
    base_pcb = pcb.read_bytes()
    best = None
    for run in range(int(os.environ.get("ROUTE_RUNS", "6"))):
        ses_try = pcb.with_name(f"{pcb.stem}_1side_{run}.ses")
        # Freerouting 2.1 ignores its pass limit and never ends while a connection stays open: stop it after
        # ROUTE_TIMEOUT s and kill the whole process tree (the Windows java launcher leaves a child running).
        logf = pcb.with_name(f"{pcb.stem}_route_{run}.log")
        with open(logf, "w", encoding="utf-8", errors="replace") as lf:
            # Freerouting 2.1 ignores -mp and never stops while a connection stays open; its job timeout does
            # end the job AND write the SES. The optimizer pass is off: it costs most of the time, gains little.
            jt = max(60, int(os.environ.get("ROUTE_TIMEOUT", "300")) - 40)
            p = subprocess.Popen(["java", "-Xmx3g", "-jar", str(JAR), "-de", str(one), "-do", str(ses_try),
                                  "--router.max_passes=200", f"--router.optimizer.enabled={os.environ.get('ROUTE_OPTIMIZE', '0') == '1'}".lower(),
                                  f"--router.job_timeout=00:{jt // 60:02d}:{jt % 60:02d}", "--gui.enabled=false"],
                                 stdout=lf, stderr=subprocess.STDOUT)
            try:
                p.wait(timeout=int(os.environ.get("ROUTE_TIMEOUT", "300")))
            except subprocess.TimeoutExpired:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
                try:
                    p.wait(timeout=30)
                except subprocess.TimeoutExpired:     # 2026-12-25: a hung java survived taskkill /T for 10 h
                    p.kill()
                    p.wait(timeout=30)
        log = subprocess.CompletedProcess([], 0, logf.read_text(encoding="utf-8", errors="replace"), "")
        logf.unlink()
        if not ses_try.exists():
            print(f"run {run}: no result (router did not finish)", flush=True)
            continue
        pcb.write_bytes(base_pcb)
        board = pcbnew.LoadBoard(str(pcb))
        if not pcbnew.ImportSpecctraSES(board, str(ses_try)):
            print(f"run {run}: SES import failed", flush=True)
            continue
        on_top = 0 if two else sum(1 for tr in board.GetTracks() if tr.GetLayer() != pcbnew.B_Cu)
        length = sum(pcbnew.ToMM(tr.GetLength()) for tr in board.GetTracks())
        board.Save(str(pcb))
        rpt = pcb.with_name(pcb.stem + "_check.rpt")
        subprocess.run([KICAD_CLI, "pcb", "drc", "-o", str(rpt), str(pcb)], capture_output=True, text=True)
        r = rpt.read_text(encoding="utf-8", errors="replace")
        opened = len(re.findall(r"^\[unconnected_items\]", r, re.M))
        errors = len(re.findall(r"^\[(clearance|shorting_items|tracks_crossing|hole_clearance|copper_edge_clearance)\]", r, re.M))
        score = (errors + on_top, opened, length)
        print(f"run {run}: {opened} open connections, {errors} copper errors, {on_top} top tracks, length {length:.0f} mm",
              flush=True)
        pcb.with_name(f"{pcb.stem}_run{run}.kicad_pcb").write_bytes(pcb.read_bytes())   # keep every run to pick by hand
        if best is None or score < best[0]:
            best = (score, pcb.read_bytes(), log.stdout + log.stderr, ses_try.read_bytes())
        rpt.unlink()
    if best is None:
        raise SystemExit("no usable routing run")
    pcb.write_bytes(best[1])
    pcb.with_name(pcb.stem + "_route.log").write_text(best[2], encoding="utf-8")
    one.with_suffix(".ses").write_bytes(best[3])
    for f in OUT.glob(pcb.stem + "_1side_*.ses"):
        f.unlink()
    print(f"best run: {best[0][1]} open connections")

    bridge_neighbours(pcb)

    rpt = pcb.with_name("drc.rpt" if pcb.stem == OUT.name else pcb.stem + "_drc.rpt")
    subprocess.run([KICAD_CLI, "pcb", "drc", "--schematic-parity", "-o", str(rpt), str(pcb)],
                   capture_output=True, text=True)
    r = rpt.read_text(encoding="utf-8", errors="replace")
    for line in r.splitlines():
        if line.startswith("**") and ("Found" in line or "violations" in line or "unconnected" in line.lower()):
            print(line)
    links = re.findall(r"\[unconnected_items\].*?\n\s+@\(([^)]*)\): ([^\n]*)\n\s+@\(([^)]*)\): ([^\n]*)", r)
    for i, (p1, a, p2, b) in enumerate(links, 1):
        print(f"wire link {i}: {a.strip()}  <->  {b.strip()}")


if __name__ == "__main__":
    main()
