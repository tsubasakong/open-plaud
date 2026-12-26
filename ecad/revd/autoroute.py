#!/usr/bin/env -S uv run --no-project --with numpy --with numba python
"""Grid auto-router (negotiated congestion) for the nets that do not need hand routing.

    uv run --no-project --with numpy --with numba python autoroute.py problem.json solution.json

board.py writes the problem with every obstacle already grown by the exact clearance KiCad will
check, so a legal path here is a legal track there. KiCad's design-rule check stays the referee.
Routes may overlap at first; every round makes contested cells dearer until nobody shares one.
"""
from __future__ import annotations

import json
import math
import sys
import time

import numpy as np
from numba import njit

BLOCKED = -2


@njit(cache=True)
def fill_poly(own, px, py, nid):
    ny, nx = own.shape
    n = len(px)
    xs = np.empty(n)
    for y in range(max(0, int(np.ceil(py.min()))), min(ny - 1, int(np.floor(py.max()))) + 1):
        k = 0
        for i in range(n):
            j = i + 1 if i + 1 < n else 0
            a, b = py[i], py[j]
            if (a <= y and b > y) or (b <= y and a > y):
                xs[k] = px[i] + (y - a) / (b - a) * (px[j] - px[i])
                k += 1
        s = np.sort(xs[:k])
        for m in range(0, k - 1, 2):
            for x in range(max(0, int(np.ceil(s[m]))), min(nx - 1, int(np.floor(s[m + 1]))) + 1):
                o = own[y, x]
                if o == 0:
                    own[y, x] = nid
                elif o != nid:
                    own[y, x] = BLOCKED


@njit(cache=True)
def heap_push(hk, hv, n, k, v):
    i = n
    while i > 0:
        p = (i - 1) >> 1
        if hk[p] <= k:
            break
        hk[i], hv[i] = hk[p], hv[p]
        i = p
    hk[i], hv[i] = k, v
    return n + 1


@njit(cache=True)
def heap_pop(hk, hv, n):
    k0, v0 = hk[0], hv[0]
    n -= 1
    k, v = hk[n], hv[n]
    i = 0
    while True:
        c = 2 * i + 1
        if c >= n:
            break
        if c + 1 < n and hk[c + 1] < hk[c]:
            c += 1
        if hk[c] >= k:
            break
        hk[i], hv[i] = hk[c], hv[c]
        i = c
    hk[i], hv[i] = k, v
    return k0, v0, n


DX = np.array([1, 1, 0, -1, -1, -1, 0, 1], np.int64)
DY = np.array([0, 1, 1, 1, 0, -1, -1, -1], np.int64)


@njit(cache=True)
def search(own_t, own_v, use_t, use_v, his_t, his_v, nid, pres, src, dst, box, via_cost, dir_cost, g, seen, par, tick, hk, hv):
    """Cheapest path from any cell in `src` to any cell flagged in `dst`; empty if there is none."""
    nl, ny, nx = own_t.shape
    area = ny * nx
    n = 0

    def est(x, y):
        dx = max(box[0] - x, 0, x - box[1])
        dy = max(box[2] - y, 0, y - box[3])
        return max(dx, dy) + 0.41421 * min(dx, dy)

    for s in src:
        g[s], seen[s], par[s] = 0.0, tick, -1
        n = heap_push(hk, hv, n, est((s % area) % nx, (s % area) // nx), s)
    while n > 0:
        f, u, n = heap_pop(hk, hv, n)
        l, r = u // area, u % area
        y, x = r // nx, r % nx
        gu = g[u]
        if f > gu + est(x, y) + 1e-3:
            continue
        if dst[u]:
            out = [u]
            while par[u] >= 0:
                u = par[u]
                out.append(u)
            return np.array(out[::-1])
        for d in range(8):
            xx, yy = x + DX[d], y + DY[d]
            if xx < 0 or yy < 0 or xx >= nx or yy >= ny:
                continue
            o = own_t[l, yy, xx]
            if o != 0 and o != nid:
                continue
            v = l * area + yy * nx + xx
            c = gu + dir_cost[l, d] * (1.0 + his_t[l, yy, xx]) * (1.0 + pres * use_t[l, yy, xx])
            if seen[v] != tick or c < g[v] - 1e-6:
                g[v], seen[v], par[v] = c, tick, u
                n = heap_push(hk, hv, n, c + est(xx, yy), v)
        o = own_v[y, x]
        if o == 0 or o == nid:
            c0 = gu + via_cost * (1.0 + his_v[y, x]) * (1.0 + pres * use_v[y, x])
            for m in range(nl):
                if m == l:
                    continue
                o = own_t[m, y, x]
                if o != 0 and o != nid:
                    continue
                v = m * area + r
                if seen[v] != tick or c0 < g[v] - 1e-6:
                    g[v], seen[v], par[v] = c0, tick, u
                    n = heap_push(hk, hv, n, c0 + est(x, y), v)
    return np.empty(0, np.int64)


def disc(r):
    k = int(math.floor(r + 1e-9))
    return np.array([(dy, dx) for dy in range(-k, k + 1) for dx in range(-k, k + 1) if dx * dx + dy * dy < r * r - 1e-9], np.int64)


@njit(cache=True)
def halo(cells, off, ny, nx, mark, tick):
    """Union of `off` around the flat (y, x) cells, as flat indices without repeats."""
    out = []
    for c in cells:
        y, x = c // nx, c % nx
        for k in range(len(off)):
            yy, xx = y + off[k, 0], x + off[k, 1]
            if 0 <= yy < ny and 0 <= xx < nx:
                i = yy * nx + xx
                if mark[i] != tick:
                    mark[i] = tick
                    out.append(i)
    return np.array(out, np.int64) if len(out) else np.empty(0, np.int64)


class Router:
    def __init__(self, prob):
        self.p = prob
        self.g = prob["grid"]
        self.nx, self.ny, self.nl = prob["nx"], prob["ny"], len(prob["layers"])
        self.cls = prob["classes"]
        nc = len(self.cls)
        shape = (self.nl, self.ny, self.nx)
        self.own_t = np.zeros((nc,) + shape, np.int16)
        self.own_v = np.zeros((self.ny, self.nx), np.int16)
        for c in range(nc):
            for l, items in enumerate(prob["track_blocks"][c]):
                for nid, poly in items:
                    self.poly(self.own_t[c, l], poly, nid)
        for nid, poly in prob["via_blocks"]:
            self.poly(self.own_v, poly, nid)
        for c in range(nc):
            inside = np.zeros((self.ny, self.nx), np.int16)
            self.poly(inside, prob["track_area"][c], 1)
            self.own_t[c][:, inside == 0] = BLOCKED
        inside = np.zeros((self.ny, self.nx), np.int16)
        self.poly(inside, prob["via_area"], 1)
        self.own_v[inside == 0] = BLOCKED
        self.use_t = np.zeros((nc,) + shape, np.float32)
        self.use_v = np.zeros((self.ny, self.nx), np.float32)
        self.his_t = np.zeros(shape, np.float32)
        self.his_v = np.zeros((self.ny, self.nx), np.float32)
        size = self.nl * self.ny * self.nx
        self.cost, self.seen, self.par = np.zeros(size, np.float64), np.zeros(size, np.int64), np.zeros(size, np.int64)
        self.hk, self.hv = np.zeros(size * 9), np.zeros(size * 9, np.int64)
        self.mark = np.zeros(self.ny * self.nx, np.int64)
        self.tick = 0
        clr, vr = prob["clearance"], prob["via"] / 2
        eps = 0.004
        self.tt = [[disc((a["width"] / 2 + b["width"] / 2 + clr + eps) / self.g) for b in self.cls] for a in self.cls]
        self.tv = [disc((a["width"] / 2 + vr + clr + eps) / self.g) for a in self.cls]
        self.vv = disc((2 * vr + clr + eps) / self.g)
        # Inner layer prefers left-right, bottom prefers up-down; keeps the two from fighting.
        diag = math.sqrt(2)
        base = np.array([1, diag, 1, diag, 1, diag, 1, diag], np.float64)
        pref = [np.ones(8), np.array([1, 1.1, 1.35, 1.1, 1, 1.1, 1.35, 1.1]), np.array([1.35, 1.1, 1, 1.1, 1.35, 1.1, 1, 1.1])]
        self.dir_cost = np.array([base * pref[i] for i in range(self.nl)])
        self.via_cost = prob.get("via_cost", 1.2) / self.g
        self.names = {n["id"]: k for k, n in prob["nets"].items()}
        self.nets = {n["id"]: n for n in prob["nets"].values()}
        self.paths, self.stamps = {}, {}
        self.term, self.snap = {}, {}
        for nid, n in self.nets.items():
            groups = []
            for isl in n["islands"]:
                cells = set()
                for l, poly, mid in isl:
                    if mid:                               # one cell only, drawn at the exact centre
                        x, y = int(round(mid[0] / self.g)), int(round(mid[1] / self.g))
                        if self.own_t[n["cls"], l, y, x] in (0, nid):
                            u = l * self.ny * self.nx + y * self.nx + x
                            cells.add(u)
                            self.snap[u] = (round(mid[0], 4), round(mid[1], 4))
                            continue
                    m = np.zeros((self.ny, self.nx), np.int16)
                    self.poly(m, poly, 1)
                    ok = self.own_t[n["cls"], l]
                    ys, xs = np.nonzero((m == 1) & ((ok == 0) | (ok == nid)))
                    cells.update((l * self.ny * self.nx + ys * self.nx + xs).tolist())
                if not cells:
                    raise SystemExit(f"{self.names[nid]}: a pad has no free grid cell")
                groups.append(np.array(sorted(cells), np.int64))
            self.term[nid] = groups

    def poly(self, grid, pts, nid):
        a = np.array(pts, np.float64) / self.g
        fill_poly(grid, a[:, 0], a[:, 1], nid)

    # -- occupancy ---------------------------------------------------------------------------------
    def split(self, nid):
        """Track cells per layer and via cells for the net's current paths."""
        area = self.ny * self.nx
        tracks = [set() for _ in range(self.nl)]
        vias = set()
        for path in self.paths[nid]:
            for i, u in enumerate(path):
                tracks[u // area].add(u % area)
                if i and path[i - 1] // area != u // area:
                    vias.add(u % area)
        return [np.array(sorted(t), np.int64) for t in tracks], np.array(sorted(vias), np.int64)

    def halo(self, cells, off):
        self.tick += 1
        return halo(cells, off, self.ny, self.nx, self.mark, self.tick) if len(cells) else np.empty(0, np.int64)

    def put(self, nid):
        c = self.nets[nid]["cls"]
        tracks, vias = self.split(nid)
        st = {"t": {}, "v": None}
        via_t = [self.halo(vias, self.tv[k]) for k in range(len(self.cls))]
        for k in range(len(self.cls)):
            for l in range(self.nl):
                st["t"][(k, l)] = np.union1d(self.halo(tracks[l], self.tt[c][k]), via_t[k])
        v = self.halo(vias, self.vv)
        for l in range(self.nl):
            v = np.union1d(v, self.halo(tracks[l], self.tv[c]))
        st["v"] = v
        self.stamps[nid] = st
        self.apply(st, 1)

    def apply(self, st, sign):
        for (k, l), idx in st["t"].items():
            self.use_t[k, l].reshape(-1)[idx] += sign
        self.use_v.reshape(-1)[st["v"]] += sign

    def lift(self, nid):
        if nid in self.stamps:
            self.apply(self.stamps.pop(nid), -1)

    # -- routing -----------------------------------------------------------------------------------
    def route(self, nid, pres):
        c = self.nets[nid]["cls"]
        groups = sorted(self.term[nid], key=len, reverse=True)
        tree, todo = [groups[0]], list(groups[1:])
        paths = []
        area = self.ny * self.nx
        while todo:
            dst = np.zeros(self.nl * area, np.uint8)
            for t in todo:
                dst[t] = 1
            al = np.concatenate(todo) % area
            box = np.array([(al % self.nx).min(), (al % self.nx).max(), (al // self.nx).min(), (al // self.nx).max()], np.float64)
            self.tick += 1
            path = search(self.own_t[c], self.own_v, self.use_t[c], self.use_v, self.his_t, self.his_v, nid, pres, np.concatenate(tree), dst, box,
                          self.via_cost, self.dir_cost, self.cost, self.seen, self.par, self.tick, self.hk, self.hv)
            if len(path) == 0:
                return None
            paths.append(path)
            tree.append(path)
            hit = next(i for i, t in enumerate(todo) if path[-1] in t)
            tree.append(todo.pop(hit))
        return paths

    def clashes(self, nid):
        """Cells where this net sits too close to another one (its own stamps must be lifted first)."""
        c = self.nets[nid]["cls"]
        tracks, vias = self.split(nid)
        bad_t = [t[self.use_t[c, l].reshape(-1)[t] > 0.5] if len(t) else t for l, t in enumerate(tracks)]
        bad_v = vias[self.use_v.reshape(-1)[vias] > 0.5] if len(vias) else vias
        return bad_t, bad_v

    def solve(self, rounds=80, budget=600.0, log=print):
        t0 = time.time()
        order = sorted(self.nets, key=lambda n: (-self.nets[n]["cls"], self.span(n), self.names[n]))
        pres, todo = 0.0, order
        for r in range(rounds):
            for nid in todo:
                self.lift(nid)
                paths = self.route(nid, pres)
                if paths is None:
                    raise SystemExit(f"no legal path at all for {self.names[nid]}")
                self.paths[nid] = paths
                self.put(nid)
            bad, count = [], 0
            for nid in order:
                self.lift(nid)
                bt, bv = self.clashes(nid)
                self.put(nid)
                k = sum(len(b) for b in bt) + len(bv)
                if k:
                    bad.append(nid)
                    count += k
                    for l, b in enumerate(bt):
                        self.his_t[l].reshape(-1)[b] += 0.35
                    self.his_v.reshape(-1)[bv] += 0.35
            log(f"round {r + 1}: {len(bad)} nets in conflict, {count} cells, {time.time() - t0:.0f}s")
            if not bad:
                return True
            if time.time() - t0 > budget:            # a safety net only: results must not depend on machine speed
                break
            pres = 0.5 if pres == 0 else min(pres * 1.35, 60.0)
            todo = bad
        log("still in conflict: " + " ".join(self.names[n] for n in bad))
        return False

    def span(self, nid):
        xs = np.concatenate(self.term[nid]) % (self.ny * self.nx)
        return float((xs % self.nx).max() - (xs % self.nx).min() + (xs // self.nx).max() - (xs // self.nx).min())

    # -- straightening ------------------------------------------------------------------------------
    def free(self, c, l, nid, a, b):
        """Cells of the straight or 45 degree segment a-b if all of them are legal, else None."""
        n = max(abs(b[0] - a[0]), abs(b[1] - a[1]))
        if n == 0:
            return [a]
        sx, sy = (b[0] - a[0]) / n, (b[1] - a[1]) / n
        out = []
        for i in range(n + 1):
            x, y = a[0] + int(round(sx * i)), a[1] + int(round(sy * i))
            o = self.own_t[c, l, y, x]
            if (o != 0 and o != nid) or self.use_t[c, l, y, x] > 0.5:
                return None
            out.append((x, y))
        return out

    def straighten(self, nid):
        c, area = self.nets[nid]["cls"], self.ny * self.nx
        joints = {int(e) for p in self.paths[nid] for e in (p[0], p[-1])}
        new = []
        for path in self.paths[nid]:
            runs, cur = [], [int(path[0])]
            for u in path[1:]:
                u = int(u)
                if u // area != cur[-1] // area or cur[-1] in joints and len(cur) > 1:
                    runs.append(cur)
                    cur = [cur[-1]] if u // area == cur[-1] // area else []
                cur.append(u)
            runs.append(cur)
            out = []
            for run in runs:
                l = run[0] // area
                pts = [((u % area) % self.nx, (u % area) // self.nx) for u in run]
                i, best = 0, [pts[0]]
                while i < len(pts) - 1:
                    j = len(pts) - 1
                    while j > i + 1:
                        seg = self.elbow(c, l, nid, pts[i], pts[j])
                        if seg:
                            break
                        j -= 1
                    else:
                        seg = [pts[i], pts[i + 1]]
                    best += seg[1:]
                    i = j
                out += [l * area + y * self.nx + x for x, y in best]
            dedup = [out[0]]
            for u in out[1:]:
                if u != dedup[-1]:
                    dedup.append(u)
            new.append(np.array(dedup, np.int64))
        return new

    def elbow(self, c, l, nid, a, b):
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = min(abs(dx), abs(dy))
        sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
        for m in ((a[0] + sx * d, a[1] + sy * d), (b[0] - sx * d, b[1] - sy * d)):
            p = self.free(c, l, nid, a, m)
            q = self.free(c, l, nid, m, b) if p else None
            if p and q:
                return p + q[1:]
        return None

    def result(self):
        for _ in range(3):
            for nid in self.nets:
                self.lift(nid)
                self.paths[nid] = self.straighten(nid)
                self.put(nid)
        area, tracks, vias = self.ny * self.nx, [], []
        for nid, paths in self.paths.items():
            name, w = self.names[nid], self.cls[self.nets[nid]["cls"]]["width"]
            done = set()
            for path in paths:
                pts = [(int(u) // area, (int(u) % area) % self.nx, (int(u) % area) // self.nx) for u in path]
                i = 0
                while i < len(pts) - 1:
                    a, b = pts[i], pts[i + 1]
                    if a[0] != b[0]:
                        if (b[1], b[2]) not in done:
                            done.add((b[1], b[2]))
                            vias.append([name, round(b[1] * self.g, 4), round(b[2] * self.g, 4)])
                        i += 1
                        continue
                    d = (b[1] - a[1], b[2] - a[2])
                    j = i + 1
                    while j < len(pts) - 1 and pts[j + 1][0] == a[0] and (pts[j + 1][1] - pts[j][1], pts[j + 1][2] - pts[j][2]) == d:
                        j += 1
                    xy = [(round(p[1] * self.g, 4), round(p[2] * self.g, 4)) for p in (a, pts[j])]
                    if i == 0:
                        xy[0] = self.snap.get(int(path[0]), xy[0])
                    if j == len(pts) - 1:
                        xy[1] = self.snap.get(int(path[-1]), xy[1])
                    tracks.append([name, a[0], *xy[0], *xy[1], w])
                    i = j
        return {"tracks": tracks, "vias": vias}


def main():
    prob = json.load(open(sys.argv[1], encoding="utf-8"))
    r = Router(prob)
    ok = r.solve()
    out = r.result()
    out["complete"] = ok
    json.dump(out, open(sys.argv[2], "w", encoding="utf-8"))
    print(f"{len(out['tracks'])} track pieces, {len(out['vias'])} vias, complete={ok}")
    raise SystemExit(0 if ok else 2)


if __name__ == "__main__":
    main()
