"""Finish the last few connections Freerouting leaves open (grid router, 2 layers + vias).

Step 1 (KiCad python):  finish_nets.py export  NET1 NET2 ...   -> obstacles.json (zones removed first)
Step 2 (system python): finish_nets.py route                    -> paths.json      (needs numpy + PIL)
Step 3 (KiCad python):  finish_nets.py apply                    -> tracks/vias added to the board
Then run pour_gnd.py and DRC as usual. BOARD_DIR selects the board (default node_rev1). Nets are routed in the
given order; each new path blocks the later ones.

Every copper item of another net is drawn on a grid grown by (its clearance + half the new track width);
the path may run on F.Cu / B.Cu and change layer with a via where both layers are free for the via.
"""
import fnmatch
import heapq
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / os.environ.get("BOARD_DIR", "node_rev1")
PCB = OUT / f"{OUT.name}.kicad_pcb"
JOBS = OUT / "finish_obstacles.json"
PATHS = OUT / "finish_paths.json"
TRACK, VIA, VIA_DRILL = 0.4, 1.1, 0.6        # Signal class
CLEAR = float(os.environ.get("FINISH_CLEAR", "0.4"))   # Default class gap (power, relay, no-net pads); node_rev1: 0.3
SIG_CLEAR = 0.25                              # Signal class to Signal class
SIGNAL_NETS = ("/EN", "/U0RXD", "/U0TXD", "/IO9_BOOT", "/I2S_*", "/AMP_*", "/*_5V", "/RS485_*", "/LED_*", "/LED?_A", "/PTT*",
               "/MIC_*", "/VREF*", "/VIN_SENSE")   # same list as make_pcb.SIGNAL_NETS
GRID = 0.1                                    # mm


def export(nets):
    import pcbnew
    board = pcbnew.LoadBoard(str(PCB))
    bb = board.GetBoardEdgesBoundingBox()            # read before any Remove(): KiCad 10's SWIG objects go stale after it
    pours = [z for z in board.Zones() if not z.GetIsRuleArea()]
    if pours:
        for z in pours:
            board.Remove(z)
        board.Save(str(PCB))
        board = pcbnew.LoadBoard(str(PCB))
    org = (pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY()))
    size = (pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight()))
    layers = {"F": pcbnew.F_Cu, "B": pcbnew.B_Cu}

    def polys(item, layer, grow):
        ps = pcbnew.SHAPE_POLY_SET()
        item.TransformShapeToPolygon(ps, layer, pcbnew.FromMM(grow), pcbnew.FromMM(0.01), pcbnew.ERROR_OUTSIDE)
        out = []
        for i in range(ps.OutlineCount()):
            o = ps.Outline(i)
            out.append([(pcbnew.ToMM(o.CPoint(k).x) - org[0], pcbnew.ToMM(o.CPoint(k).y) - org[1]) for k in range(o.PointCount())])
        return out

    items = [p for fp in board.GetFootprints() for p in fp.Pads()] + list(board.GetTracks())
    def sig(name): return any(fnmatch.fnmatch(name, p) for p in SIGNAL_NETS)
    job = {"origin": org, "size": size, "nets": {}, "obst": {}}
    for want in nets:
        code = board.GetNetsByName()[want].GetNetCode()
        job["nets"][want] = {L: [] for L in layers}
        job["obst"][want] = {L: {"track": [], "via": []} for L in layers}
        for it in items:
            for L, lid in layers.items():
                if not it.IsOnLayer(lid):
                    continue
                if it.GetNetCode() == code:
                    job["nets"][want][L] += polys(it, lid, 0.0)
                else:
                    cl = SIG_CLEAR if (sig(it.GetNetname()) and sig(want)) else CLEAR      # the larger of the two classes
                    job["obst"][want][L]["track"] += polys(it, lid, cl + TRACK / 2 + 0.07)
                    job["obst"][want][L]["via"] += polys(it, lid, cl + VIA / 2 + 0.07)
        # keep-out rule areas (e.g. a temporary "TEMP_KEEPOUT" to steer a path) block tracks and vias on their layers
        for z in [z for z in board.Zones() if z.GetIsRuleArea() and z.GetDoNotAllowTracks()]:
            o = z.Outline().Outline(0)
            pts = [(pcbnew.ToMM(o.CPoint(k).x) - org[0], pcbnew.ToMM(o.CPoint(k).y) - org[1]) for k in range(o.PointCount())]
            for L, lid in layers.items():
                if z.IsOnLayer(lid):
                    job["obst"][want][L]["track"].append(pts)
                    job["obst"][want][L]["via"].append(pts)
        # holes block vias on both layers (hole-to-hole)
        for p in [p for fp in board.GetFootprints() for p in fp.Pads() if p.HasHole()]:
            ps = pcbnew.SHAPE_POLY_SET()
            p.TransformHoleToPolygon(ps, pcbnew.FromMM(0.3 + VIA / 2), pcbnew.FromMM(0.01), pcbnew.ERROR_OUTSIDE)
            for i in range(ps.OutlineCount()):
                o = ps.Outline(i)
                pts = [(pcbnew.ToMM(o.CPoint(k).x) - org[0], pcbnew.ToMM(o.CPoint(k).y) - org[1]) for k in range(o.PointCount())]
                for L in layers:
                    job["obst"][want][L]["via"].append(pts)
    JOBS.write_text(json.dumps(job), encoding="utf-8")
    print("exported", nets, "board", size)


def route():
    import numpy as np
    from PIL import Image, ImageDraw
    job = json.loads(JOBS.read_text(encoding="utf-8"))
    W, H = job["size"]
    nx, ny = int(W / GRID) + 1, int(H / GRID) + 1
    edge = int(round((0.5 + TRACK / 2) / GRID))

    def raster(poly_list):
        im = Image.new("1", (nx, ny), 0)
        d = ImageDraw.Draw(im)
        for pts in poly_list:
            if len(pts) >= 3:
                d.polygon([(x / GRID, y / GRID) for x, y in pts], fill=1, outline=1)
        a = np.array(im, dtype=bool)
        return a

    result = {}
    # copper added for earlier nets in this run blocks the later ones (nets are routed one after another)
    taken = {L: np.zeros((ny, nx), dtype=bool) for L in "FB"}
    vtaken = np.zeros((ny, nx), dtype=bool)

    def stamp(arr, y, x, r_mm):
        r = int(r_mm / GRID + 0.999)
        yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
        disk = yy * yy + xx * xx <= r * r
        y0, y1, x0, x1 = max(0, y - r), min(ny, y + r + 1), max(0, x - r), min(nx, x + r + 1)
        arr[y0:y1, x0:x1] |= disk[y0 - y + r:y1 - y + r, x0 - x + r:x1 - x + r]

    for net, mine in job["nets"].items():
        ob = job["obst"][net]
        block = {L: raster(ob[L]["track"]) | taken[L] for L in "FB"}
        vblock = raster(ob["F"]["via"]) | raster(ob["B"]["via"]) | vtaken
        for a in list(block.values()) + [vblock]:
            a[:edge, :] = a[-edge:, :] = True
            a[:, :edge] = a[:, -edge:] = True
        own = {L: raster(mine[L]) for L in "FB"}
        # the copper of this net is split in groups; start from the group with the first pad, reach any other
        lab = {}
        from collections import deque
        seen = np.zeros((2, ny, nx), dtype=np.int32)
        comp = 0
        for li, L in enumerate("FB"):
            ys, xs = np.nonzero(own[L])
            for y, x in zip(ys, xs):
                if seen[li, y, x]:
                    continue
                comp += 1
                q = deque([(li, y, x)])
                seen[li, y, x] = comp
                while q:
                    l, yy, xx = q.popleft()
                    for dl, dy, dx in ((0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1), (1 - 2 * l, 0, 0)):
                        l2, y2, x2 = l + dl, yy + dy, xx + dx
                        if 0 <= l2 < 2 and 0 <= y2 < ny and 0 <= x2 < nx and not seen[l2, y2, x2] and own["FB"[l2]][y2, x2]:
                            # layer change only through a through-hole item: own on both layers at that cell
                            if dl and not (own["F"][y2, x2] and own["B"][y2, x2]):
                                continue
                            seen[l2, y2, x2] = comp
                            q.append((l2, y2, x2))
        if comp < 2:
            print(net, "already connected")
            continue
        # route from component 1 to any other; repeat until one component (usually 1 step)
        paths = []
        for _ in range(comp - 1):
            src = np.argwhere(seen == 1)
            dst = seen > 1
            free = np.stack([~block["F"], ~block["B"]])
            free |= seen > 0
            INF = 1 << 30
            dist = np.full((2, ny, nx), INF, dtype=np.int64)
            prev = {}
            h = []
            for l, y, x in src:
                dist[l, y, x] = 0
                heapq.heappush(h, (0, int(l), int(y), int(x)))
            moves = [(1, 0, 10), (-1, 0, 10), (0, 1, 10), (0, -1, 10), (1, 1, 14), (1, -1, 14), (-1, 1, 14), (-1, -1, 14)]
            end = None
            while h:
                c, l, y, x = heapq.heappop(h)
                if c != dist[l, y, x]:
                    continue
                if dst[l, y, x]:
                    end = (l, y, x)
                    break
                for dy, dx, w in moves:
                    y2, x2 = y + dy, x + dx
                    if 0 <= y2 < ny and 0 <= x2 < nx and free[l, y2, x2]:
                        c2 = c + w + (0 if seen[l, y2, x2] else 1)
                        if c2 < dist[l, y2, x2]:
                            dist[l, y2, x2] = c2
                            prev[(l, y2, x2)] = (l, y, x)
                            heapq.heappush(h, (c2, l, y2, x2))
                if not vblock[y, x] and free[1 - l, y, x]:
                    c2 = c + 400                                   # a via costs ~40 mm of track
                    if c2 < dist[1 - l, y, x]:
                        dist[1 - l, y, x] = c2
                        prev[(1 - l, y, x)] = (l, y, x)
                        heapq.heappush(h, (c2, 1 - l, y, x))
            if end is None:
                print(net, "NO PATH")
                break
            pts = [end]
            while pts[-1] in prev:
                pts.append(prev[pts[-1]])
            pts.reverse()
            paths.append([[int(l), x * GRID, y * GRID] for l, y, x in pts])
            target = seen[end]
            seen[seen == target] = 1
            for l, y, x in pts:
                seen[l, y, x] = 1
            for i, (l, y, x) in enumerate(pts):
                L = "FB"[l]
                stamp(taken[L], y, x, TRACK + CLEAR + 0.07)               # new track vs a later new track
                stamp(vtaken, y, x, TRACK / 2 + CLEAR + VIA / 2 + 0.07)   # vs a later new via
                if i and pts[i - 1][0] != l:                              # a via here: blocks both layers
                    for LL in "FB":
                        stamp(taken[LL], y, x, VIA / 2 + CLEAR + TRACK / 2 + 0.07)
                    stamp(vtaken, y, x, VIA + CLEAR + 0.07)
        result[net] = paths
        print(net, "routed", sum(len(p) for p in paths), "grid steps")
    PATHS.write_text(json.dumps({"origin": job["origin"], "paths": result}), encoding="utf-8")


def apply():
    import pcbnew
    data = json.loads(PATHS.read_text(encoding="utf-8"))
    ox, oy = data["origin"]
    board = pcbnew.LoadBoard(str(PCB))
    lay = [pcbnew.F_Cu, pcbnew.B_Cu]

    def pt(x, y): return pcbnew.VECTOR2I(pcbnew.FromMM(x + ox), pcbnew.FromMM(y + oy))
    for net, paths in data["paths"].items():
        n = board.GetNetsByName()[net]
        for path in paths:
            # corners only: keep points where the direction or the layer changes
            keep = [path[0]]
            for a, b, c in zip(path, path[1:], path[2:]):
                if b[0] != a[0] or b[0] != c[0]:
                    keep.append(b)
                    continue
                d1 = (round((b[1] - a[1]) / GRID), round((b[2] - a[2]) / GRID))
                d2 = (round((c[1] - b[1]) / GRID), round((c[2] - b[2]) / GRID))
                if d1 != d2:
                    keep.append(b)
            keep.append(path[-1])
            for a, b in zip(keep, keep[1:]):
                if a[0] != b[0]:
                    v = pcbnew.PCB_VIA(board)
                    v.SetPosition(pt(a[1], a[2]))
                    v.SetWidth(pcbnew.FromMM(VIA))
                    v.SetDrill(pcbnew.FromMM(VIA_DRILL))
                    v.SetNet(n)
                    board.Add(v)
                    continue
                if (a[1], a[2]) == (b[1], b[2]):
                    continue
                t = pcbnew.PCB_TRACK(board)
                t.SetStart(pt(a[1], a[2]))
                t.SetEnd(pt(b[1], b[2]))
                t.SetLayer(lay[a[0]])
                t.SetWidth(pcbnew.FromMM(TRACK))
                t.SetNet(n)
                board.Add(t)
        print(net, "added")
    board.Save(str(PCB))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "export":
        export(sys.argv[2:])
    elif cmd == "route":
        route()
    else:
        apply()
