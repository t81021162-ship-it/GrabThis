"""Tiny 2-layer grid autorouter for pcbnew boards (A*, vias, per-net clearance)."""
import heapq, math
import numpy as np
import pcbnew
from pcbnew import FromMM as mm, ToMM

class Router:
    def __init__(self, board, ox, oy, w, h, res=0.1, track=0.3, clr=0.2, via_d=0.6, via_drill=0.3):
        self.b, self.ox, self.oy, self.res = board, ox, oy, res
        self.nx, self.ny = int(w / res) + 1, int(h / res) + 1
        self.track, self.clr, self.via_d, self.via_drill = track, clr, via_d, via_drill
        self.own = [np.zeros((self.ny, self.nx), np.int32) for _ in range(2)]   # 0 free, -1 multi, >0 net
        self.multi = [np.zeros((self.ny, self.nx), bool) for _ in range(2)]
        self.netid = {}
        self.pads = {}      # netname -> list of (layers, x0,y0,x1,y1, cx, cy)  (local mm)
        self.padmap = []
        self.ties = []
        self.gvias = set()
        self.copper = {}    # netname -> set((l,y,x)) routed or pad core cells
        self.rinfl = track / 2 + clr
        # board edge
        e = int(round((0.3 + track / 2) / res))
        for l in range(2):
            for arr in (self.multi[l],):
                arr[:e, :] = True; arr[-e:, :] = True; arr[:, :e] = True; arr[:, -e:] = True

    def nid(self, name):
        if name not in self.netid: self.netid[name] = len(self.netid) + 1
        return self.netid[name]
    def loc(self, v, o): return ToMM(v) - o
    def cell(self, x, y): return int(round(y / self.res)), int(round(x / self.res))

    def mark(self, l, x0, y0, x1, y1, net, infl):
        r = self.res
        j0, j1 = max(0, int(math.floor((x0 - infl) / r))), min(self.nx - 1, int(math.ceil((x1 + infl) / r)))
        i0, i1 = max(0, int(math.floor((y0 - infl) / r))), min(self.ny - 1, int(math.ceil((y1 + infl) / r)))
        o = self.own[l][i0:i1 + 1, j0:j1 + 1]; m = self.multi[l][i0:i1 + 1, j0:j1 + 1]
        m |= (o != 0) & (o != net)
        o[(o == 0)] = net

    def keepout(self, x0, y0, x1, y1):
        for l in range(2): self.mark(l, x0, y0, x1, y1, -1, 0); self.multi[l][:] |= (self.own[l] == -1)

    def add_pads(self):
        for fp in self.b.GetFootprints():
            for p in fp.Pads():
                name = p.GetNetname()
                if p.GetNumber() == "" : continue
                bb = p.GetBoundingBox()
                x0, y0 = self.loc(bb.GetX(), self.ox), self.loc(bb.GetY(), self.oy)
                x1, y1 = x0 + ToMM(bb.GetWidth()), y0 + ToMM(bb.GetHeight())
                layers = [l for l, L in enumerate((pcbnew.F_Cu, pcbnew.B_Cu)) if p.IsOnLayer(L)]
                net = self.nid(name) if name else 10**6 + id(p) % 10**5
                for l in layers: self.mark(l, x0, y0, x1, y1, net, self.rinfl)
                if name:
                    self.pads.setdefault(name, []).append((layers, x0, y0, x1, y1, (x0 + x1) / 2, (y0 + y1) / 2, p.GetNumber()))
                    self.padmap.append((layers, x0, y0, x1, y1))

    def core(self, pad, shrink=0.05):
        layers, x0, y0, x1, y1 = pad[:5]
        out = set()
        r = self.res
        for l in layers:
            for i in range(int(math.ceil((y0 + shrink) / r)), int(math.floor((y1 - shrink) / r)) + 1):
                for j in range(int(math.ceil((x0 + shrink) / r)), int(math.floor((x1 - shrink) / r)) + 1):
                    out.add((l, i, j))
        if not out:
            i, j = self.cell(pad[5], pad[6]); out = {(l, i, j) for l in layers}
        return out

    def free(self, l, i, j, net, allow):
        if not (0 <= i < self.ny and 0 <= j < self.nx): return False
        if (l, i, j) in allow: return True
        if self.multi[l][i, j]: return False
        o = self.own[l][i, j]
        return o == 0 or o == net

    def in_pad(self, i, j):
        x, y = j * self.res, i * self.res
        for layers, x0, y0, x1, y1 in self.padmap:
            m = 0.6 if len(layers) == 2 else 0.1
            if x0 - m <= x <= x1 + m and y0 - m <= y <= y1 + m: return True
        return False

    def via_ok(self, i, j, net):
        k = int(math.ceil((self.via_d / 2 + self.clr) / self.res)) - 1   # cells around centre
        for l in range(2):
            if not (k <= i < self.ny - k and k <= j < self.nx - k): return False
            if self.multi[l][i - k:i + k + 1, j - k:j + k + 1].any(): return False
            o = self.own[l][i - k:i + k + 1, j - k:j + k + 1]
            if ((o != 0) & (o != net)).any(): return False
        return True

    def search(self, net, sources, targets, allow, goal_via=False, maxcost=None):
        res = self.res
        tset = set(targets)
        if targets:
            tc = [(t[1], t[2]) for t in targets]
            ti = sum(a for a, b in tc) / len(tc); tj = sum(b for a, b in tc) / len(tc)
        pq = []; g = {}; prev = {}
        for s in sources:
            g[s] = 0; heapq.heappush(pq, (0, 0, s))
        while pq:
            f, c, s = heapq.heappop(pq)
            if c > g.get(s, 1e18): continue
            l, i, j = s
            if goal_via:
                if l == 0 and ((i, j) in self.gvias or (self.via_ok(i, j, net) and not self.in_pad(i, j) and not any(abs(i - a) < 9 and abs(j - b) < 9 for a, b in self.gvias))): 
                    return self._trace(prev, s)
            elif s in tset:
                return self._trace(prev, s)
            if maxcost and c > maxcost: continue
            for dl, di, dj, cost in ((l, i + 1, j, 1), (l, i - 1, j, 1), (l, i, j + 1, 1), (l, i, j - 1, 1), (1 - l, i, j, 12)):
                n = (dl, di, dj)
                if dl != l:
                    if not self.via_ok(i, j, net): continue
                elif not self.free(dl, di, dj, net, allow): continue
                nc = c + cost + (0.4 if dl == 1 else 0)
                if nc < g.get(n, 1e18):
                    g[n] = nc; prev[n] = s
                    h = 0 if goal_via else (abs(di - ti) + abs(dj - tj))
                    heapq.heappush(pq, (nc + h, nc, n))
        return None

    def _trace(self, prev, s):
        path = [s]
        while s in prev: s = prev[s]; path.append(s)
        return path[::-1]

    def commit(self, net, name, path):
        cells = self.copper.setdefault(name, set())
        r = self.res; infl = self.rinfl
        for (l, i, j) in path:
            cells.add((l, i, j)); self.mark(l, j * r, i * r, j * r, i * r, net, infl)
        for a, b in zip(path, path[1:]):
            if a[0] != b[0]: self.mark(0, a[2] * r, a[1] * r, a[2] * r, a[1] * r, net, self.via_d / 2 + self.clr); self.mark(1, a[2] * r, a[1] * r, a[2] * r, a[1] * r, net, self.via_d / 2 + self.clr)

    # ---- to pcbnew
    def P(self, x, y): return pcbnew.VECTOR2I(mm(self.ox + x), mm(self.oy + y))
    def emit(self, name, path, endpads):
        net = self.b.FindNet(name)
        r = self.res
        pts = [(l, j * r, i * r) for (l, i, j) in path]
        def seg(l, a, b):
            if a == b: return
            t = pcbnew.PCB_TRACK(self.b); t.SetStart(self.P(*a)); t.SetEnd(self.P(*b)); t.SetWidth(mm(self.track))
            t.SetLayer((pcbnew.F_Cu, pcbnew.B_Cu)[l]); t.SetNetCode(net.GetNetCode()); self.b.Add(t)
        def via(a):
            v = pcbnew.PCB_VIA(self.b); v.SetPosition(self.P(*a)); v.SetWidth(mm(self.via_d)); v.SetDrill(mm(self.via_drill))
            v.SetViaType(pcbnew.VIATYPE_THROUGH); v.SetNetCode(net.GetNetCode()); self.b.Add(v)
        # snap ends to pad centres
        start, end = endpads
        if start: pts = [(pts[0][0], start[0], start[1])] + pts
        if end: pts = pts + [(pts[-1][0], end[0], end[1])]
        runs = []
        cur = [pts[0]]
        for p in pts[1:]:
            if p[0] != cur[-1][0]:
                via((cur[-1][1], cur[-1][2])); runs.append(cur); cur = [p]
            else: cur.append(p)
        runs.append(cur)
        for run in runs:
            l = run[0][0]; xy = [(p[1], p[2]) for p in run]
            # merge collinear
            out = [xy[0]]
            for k in range(1, len(xy) - 1):
                a, b, c = out[-1], xy[k], xy[k + 1]
                if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) > 1e-6: out.append(b)
            out.append(xy[-1])
            for a, b in zip(out, out[1:]): seg(l, a, b)

_none = frozenset()
def sources_none(): return _none

def route_all(R, order, log=print):
    failed = []
    for name in order:
        pads = R.pads.get(name, [])
        if len(pads) < 2: continue
        net = R.nid(name)
        cores = [R.core(p) for p in pads]
        for (tn, (tx, ty), tcells) in R.ties:
            if tn == name:
                for k, p in enumerate(pads):
                    if abs(p[5] - tx) < 0.1 and abs(p[6] - ty) < 0.1: cores[k] = cores[k] | tcells
        allow = set().union(*cores)
        connected = {0}
        R.copper.setdefault(name, set()).update(cores[0])
        remaining = set(range(1, len(pads)))
        while remaining:
            # pick nearest remaining pad to connected set (centre distance)
            cx = [pads[k][5:7] for k in connected]
            best = min(remaining, key=lambda q: min(math.hypot(pads[q][5] - a, pads[q][6] - b) for a, b in cx))
            src = set()
            for k in connected: src |= cores[k]
            src |= {c for c in R.copper[name]}
            path = R.search(net, src, cores[best], allow)
            if not path: log("FAILED", name, "pad", best); failed.append((name, best)); remaining.discard(best); continue
            # end pads
            def padcen(cell):
                for k in list(connected) + [best]:
                    if cell in cores[k]: return pads[k][5:7]
                return None
            R.commit(net, name, path)
            R.emit(name, path, (padcen(path[0]), padcen(path[-1])))
            R.copper[name] |= set(path)
            connected.add(best); remaining.discard(best)
    return failed

def gnd_vias(R, name="GND", log=print):
    net = R.nid(name)
    done = []
    for p in R.pads.get(name, []):
        layers = p[0]
        if layers == [1]: continue            # bottom-side SMD pads touch the B.Cu pour directly
        if len(layers) == 2 and p[7] not in ('A1', 'A12'): continue   # THT pads join the pour directly (except connector shell-side GND)
        if any(abs(p[5] - q[0]) < 0.9 and abs(p[6] - q[1]) < 0.9 for q in done): continue  # share via for tiny sub-pads
        core = R.core(p); allow = core
        path = R.search(net, set(core), [], allow, goal_via=True, maxcost=60)
        if not path: log("GND via fail at", p[5], p[6]); continue
        l, i, j = path[-1]
        if (i, j) in R.gvias:
            R.commit(net, name, path); R.emit(name, path, (p[5:7], None))
        else:
            R.commit(net, name, path + [(1, i, j)])
            R.emit(name, path + [(1, i, j)], (p[5:7], None))
            R.gvias.add((i, j))
        done.append((j * R.res, i * R.res))
