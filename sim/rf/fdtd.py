# /// script
# requires-python = ">=3.12,<3.14"
# dependencies = ["numba", "numpy"]
# ///
"""Small 3-D electromagnetic solver (finite differences in time, Yee cells, absorbing walls). Lengths in mm.

A known current is forced along a wire path and the power leaving through a closed box around it is added up. That gives
the radiation resistance of the same antenna loop in different surroundings. `uv run sim/rf/fdtd.py` checks it against
two textbook cases, a short wire and a small square loop, in about 20 seconds.
"""
from __future__ import annotations

import time
from typing import Dict, List, Sequence, Tuple

import numba as nb
import numpy as np

C0 = 2.99792458e8
MU0 = 4e-7 * np.pi
EPS0 = 1 / (MU0 * C0 * C0)
ETA0 = MU0 * C0
F = np.float32


def axis(inside: Sequence[float], margin: float = 88.0, grow: float = 1.35, widest: float = 6.0) -> np.ndarray:
    """Adds steadily growing cells on both sides of the given grid lines."""
    x = list(inside)
    for side in (0, -1):
        step = abs(x[1] - x[0]) if side == 0 else abs(x[-1] - x[-2])
        end = x[side] + (margin if side else -margin)
        while (x[0] > end) if side == 0 else (x[-1] < end):
            step = min(step * grow, widest)
            x.insert(0, x[0] - step) if side == 0 else x.append(x[-1] + step)
    return np.array(x)


@nb.njit(parallel=True, fastmath=True, cache=True)
def _step_h(ex, ey, ez, hx, hy, hz, ix, iy, iz, ch, p, bx, cx, by, cy, bz, cz):
    nx, ny, nz = ex.shape[0], ey.shape[1], ez.shape[2]
    for i in nb.prange(nx + 1):
        for j in range(ny + 1):
            for k in range(nz + 1):
                if j < ny and k < nz:
                    a = (ez[i, j + 1, k] - ez[i, j, k]) * iy[j]
                    b = (ey[i, j, k + 1] - ey[i, j, k]) * iz[k]
                    p[0, i, j, k] = by[j] * p[0, i, j, k] + cy[j] * a
                    p[1, i, j, k] = bz[k] * p[1, i, j, k] + cz[k] * b
                    hx[i, j, k] -= ch * (a + p[0, i, j, k] - b - p[1, i, j, k])
                if i < nx and k < nz:
                    a = (ex[i, j, k + 1] - ex[i, j, k]) * iz[k]
                    b = (ez[i + 1, j, k] - ez[i, j, k]) * ix[i]
                    p[2, i, j, k] = bz[k] * p[2, i, j, k] + cz[k] * a
                    p[3, i, j, k] = bx[i] * p[3, i, j, k] + cx[i] * b
                    hy[i, j, k] -= ch * (a + p[2, i, j, k] - b - p[3, i, j, k])
                if i < nx and j < ny:
                    a = (ey[i + 1, j, k] - ey[i, j, k]) * ix[i]
                    b = (ex[i, j + 1, k] - ex[i, j, k]) * iy[j]
                    p[4, i, j, k] = bx[i] * p[4, i, j, k] + cx[i] * a
                    p[5, i, j, k] = by[j] * p[5, i, j, k] + cy[j] * b
                    hz[i, j, k] -= ch * (a + p[4, i, j, k] - b - p[5, i, j, k])


@nb.njit(parallel=True, fastmath=True, cache=True)
def _step_e(ex, ey, ez, hx, hy, hz, jx, jy, jz, ax, dx, ay, dy, az, dz, q, bx, cx, by, cy, bz, cz):
    nx, ny, nz = ex.shape[0], ey.shape[1], ez.shape[2]
    for i in nb.prange(nx + 1):
        for j in range(ny + 1):
            for k in range(nz + 1):
                if i < nx and 0 < j < ny and 0 < k < nz:
                    a = (hz[i, j, k] - hz[i, j - 1, k]) * jy[j]
                    b = (hy[i, j, k] - hy[i, j, k - 1]) * jz[k]
                    q[0, i, j, k] = by[j] * q[0, i, j, k] + cy[j] * a
                    q[1, i, j, k] = bz[k] * q[1, i, j, k] + cz[k] * b
                    ex[i, j, k] = ax[i, j, k] * ex[i, j, k] + dx[i, j, k] * (a + q[0, i, j, k] - b - q[1, i, j, k])
                if j < ny and 0 < i < nx and 0 < k < nz:
                    a = (hx[i, j, k] - hx[i, j, k - 1]) * jz[k]
                    b = (hz[i, j, k] - hz[i - 1, j, k]) * jx[i]
                    q[2, i, j, k] = bz[k] * q[2, i, j, k] + cz[k] * a
                    q[3, i, j, k] = bx[i] * q[3, i, j, k] + cx[i] * b
                    ey[i, j, k] = ay[i, j, k] * ey[i, j, k] + dy[i, j, k] * (a + q[2, i, j, k] - b - q[3, i, j, k])
                if k < nz and 0 < i < nx and 0 < j < ny:
                    a = (hy[i, j, k] - hy[i - 1, j, k]) * jx[i]
                    b = (hx[i, j, k] - hx[i, j - 1, k]) * jy[j]
                    q[4, i, j, k] = bx[i] * q[4, i, j, k] + cx[i] * a
                    q[5, i, j, k] = by[j] * q[5, i, j, k] + cy[j] * b
                    ez[i, j, k] = az[i, j, k] * ez[i, j, k] + dz[i, j, k] * (a + q[4, i, j, k] - b - q[5, i, j, k])


class Sim:
    def __init__(self, x: np.ndarray, y: np.ndarray, z: np.ndarray, walls: int = 9, f0: float = 2.45e9):
        self.mm = [np.asarray(v, float) for v in (x, y, z)]
        self.n = [len(v) - 1 for v in self.mm]
        self.walls, self.f0 = walls, f0
        self.eps, self.sigma, self.metal = np.ones(self.n), np.zeros(self.n), np.zeros(self.n, bool)
        self.wires: List[Tuple[int, tuple, int]] = []

    def cells(self, x0, x1, y0, y1, z0, z1):
        return np.ix_(*[((v[1:] + v[:-1]) / 2 > a) & ((v[1:] + v[:-1]) / 2 < b) for v, a, b in zip(self.mm, (x0, y0, z0), (x1, y1, z1))])

    def insulator(self, where, eps: float, loss: float) -> None:
        self.eps[where], self.sigma[where], self.metal[where] = eps, 2 * np.pi * self.f0 * EPS0 * eps * loss, False

    def wire(self, *points: Tuple[float, float, float]) -> None:
        """A unit current along straight pieces, each parallel to an axis."""
        for p, q in zip(points[:-1], points[1:]):
            a, b = ([int(np.argmin(abs(v - r))) for v, r in zip(self.mm, s)] for s in (p, q))
            ax = [i for i in range(3) if a[i] != b[i]]
            assert len(ax) == 1, (p, q)
            for m in range(min(a[ax[0]], b[ax[0]]), max(a[ax[0]], b[ax[0]])):
                t = list(a)
                t[ax[0]] = m
                self.wires.append((ax[0], tuple(t), 1 if b[ax[0]] > a[ax[0]] else -1))

    def _wall(self, d: np.ndarray, middle: bool, dt: float) -> Tuple[np.ndarray, np.ndarray]:
        m, edge = self.walls, np.concatenate([[0], np.cumsum(d)])
        pos = (edge[1:] + edge[:-1]) / 2 if middle else edge
        lo, hi = d[:m].sum(), d[-m:].sum()
        deep = np.maximum(0, np.maximum((lo - pos) / lo, (pos - edge[-1] + hi) / hi))
        s = 3.2 / (ETA0 * np.mean(np.r_[d[:m], d[-m:]])) * deep ** 3
        a = 0.05 * (1 - deep) * (deep > 0)
        b = np.exp(-(s + a) * dt / EPS0)
        c = np.where(deep > 0, s * (b - 1) / np.maximum(s + a, 1e-30), 0)
        return F(np.where(deep > 0, b, 0)), F(c)

    def _on_edges(self, cell: np.ndarray, d: List[np.ndarray], ax: int, largest: bool = False) -> np.ndarray:
        o = [i for i in range(3) if i != ax]
        big = np.pad(cell.astype(float), [(0, 0) if i == ax else (1, 1) for i in range(3)], mode="edge")
        w = [np.concatenate([[d[i][0]], d[i], [d[i][-1]]]) for i in o]
        top, weight = 0.0, 0.0
        for s in (slice(0, -1), slice(1, None)):
            for t in (slice(0, -1), slice(1, None)):
                cut, sh0, sh1 = [slice(None)] * 3, [1, 1, 1], [1, 1, 1]
                cut[o[0]], cut[o[1]], sh0[o[0]], sh1[o[1]] = s, t, -1, -1
                area = w[0][s].reshape(sh0) * w[1][t].reshape(sh1)
                top = np.maximum(top, big[tuple(cut)]) if largest else top + big[tuple(cut)] * area
                weight = weight + area
        return top if largest else top / weight

    def run(self, seconds: float = 7e-9, freqs: Sequence[float] = (2.40e9, 2.44e9, 2.48e9), band: float = 0.8e9) -> Dict[str, np.ndarray]:
        n, d = self.n, [np.diff(v) * 1e-3 for v in self.mm]
        dm = [np.concatenate([[v[0]], (v[1:] + v[:-1]) / 2, [v[-1]]]) for v in d]
        dt = 0.98 / (C0 * np.sqrt(sum(1 / v.min() ** 2 for v in d)))
        E = [np.zeros([n[i] + (i != a) for i in range(3)], F) for a in range(3)]
        H = [np.zeros([n[i] + (i == a) for i in range(3)], F) for a in range(3)]
        P, Q = np.zeros((6, n[0] + 1, n[1] + 1, n[2] + 1), F), np.zeros((6, n[0] + 1, n[1] + 1, n[2] + 1), F)
        coef = []
        for a in range(3):
            e, s = self._on_edges(self.eps, d, a) * EPS0, self._on_edges(self.sigma, d, a)
            solid = self._on_edges(self.metal, d, a, True) > 0
            keep, gain = (1 - s * dt / 2 / e) / (1 + s * dt / 2 / e), dt / e / (1 + s * dt / 2 / e)
            keep[solid] = gain[solid] = 0
            coef.append((F(keep), F(gain)))
        wh, we = [self._wall(v, True, dt) for v in d], [self._wall(v, False, dt) for v in d]
        inv, invm = [F(1 / v) for v in d], [F(1 / v) for v in dm]
        w0, tau = 2 * np.pi * self.f0, np.sqrt(2) / (np.pi * band)
        w = 2 * np.pi * np.array(freqs)
        current, volt = np.zeros(len(w), complex), np.zeros(len(w), complex)
        source = []
        for a, t, sg in self.wires:
            o = [i for i in range(3) if i != a]
            source.append((a, t, sg, float(coef[a][1][t]) / (dm[o[0]][t[o[0]]] * dm[o[1]][t[o[1]]]), d[a][t[a]]))
        lo, hi = [self.walls + 2] * 3, [v - self.walls - 2 for v in n]
        faces = [(a, s, i) for a in range(3) for s, i in ((-1, lo[a]), (1, hi[a]))]
        seen: Dict[tuple, list] = {}
        every = max(1, int(1 / (max(freqs) * dt) / 16))
        mean = lambda A, p: (np.take(A, range(1, A.shape[p]), p) + np.take(A, range(A.shape[p] - 1), p)) / 2

        def fields(a: int, i: int):
            u, v = ((1, 2), (2, 0), (0, 1))[a]
            rest = [q for q in range(3) if q != a]
            at = lambda A, q: np.take(A, q, a)
            return (mean(at(E[u], i), rest.index(v)), mean(at(E[v], i), rest.index(u)), mean((at(H[u], i) + at(H[u], i - 1)) / 2, rest.index(u)), mean((at(H[v], i) + at(H[v], i - 1)) / 2, rest.index(v)))

        for step in range(int(seconds / dt)):
            _step_h(*E, *H, *inv, F(dt / MU0), P, *[v for q in wh for v in q])
            _step_e(*E, *H, *invm, *coef[0], *coef[1], *coef[2], Q, *[v for q in we for v in q])
            t = (step + 0.5) * dt
            amps = np.exp(-((t - 4.2 * tau) / tau) ** 2) * np.sin(w0 * (t - 4.2 * tau))
            current += amps * np.exp(-1j * w * t) * dt
            v = 0.0
            for a, at, sg, k, length in source:
                E[a][at] -= sg * k * amps
                v -= sg * float(E[a][at]) * length
            volt += v * np.exp(-1j * w * (step + 1) * dt) * dt
            if step % every == 0:
                pe, ph = np.exp(-1j * w * (step + 1) * dt) * dt * every, np.exp(-1j * w * (step + 0.5) * dt) * dt * every
                for a, s, i in faces:
                    f = fields(a, i)
                    if (a, s) not in seen:
                        seen[(a, s)] = [np.zeros((len(w),) + A.shape, np.complex64) for A in f]
                    for m, A in enumerate(f):
                        for q in range(len(w)):
                            seen[(a, s)][m][q] += A * np.complex64((pe if m < 2 else ph)[q])
        power = np.zeros(len(w))
        for a, s, i in faces:
            r = [q for q in range(3) if q != a]
            area = np.outer(d[r[0]], d[r[1]])
            inside = np.zeros_like(area)
            inside[lo[r[0]]:hi[r[0]], lo[r[1]]:hi[r[1]]] = 1
            eu, ev, hu, hv = seen[(a, s)]
            for q in range(len(w)):
                power[q] += s * 0.5 * np.real(np.sum((eu[q] * np.conj(hv[q]) - ev[q] * np.conj(hu[q])) * area * inside))
        return {"radiation": 2 * power / abs(current) ** 2, "input": volt / current, "cells": np.prod(n)}


def self_test() -> None:
    line = axis(np.arange(-6.0, 6.01, 1.0), 70)
    f = np.array([2.40e9, 2.44e9, 2.48e9])
    k = 2 * np.pi * f / C0
    for name, wire, theory in (("short wire, 4 mm", [(0, 0, -2), (0, 0, 2)], ETA0 * (k * 4e-3) ** 2 / (6 * np.pi)),
                               ("square loop, 8 x 8 mm", [(-4, -4, 0), (4, -4, 0), (4, 4, 0), (-4, 4, 0), (-4, -4, 0)], ETA0 * k ** 4 * 64e-6 ** 2 / (6 * np.pi))):
        s = Sim(line, line, line)
        s.wire(*wire)
        r = s.run(4e-9, f)["radiation"][1]
        print(f"{name}: {r:.4f} ohm, textbook {theory[1]:.4f} ohm, {100 * (r / theory[1] - 1):+.1f} %")
        if abs(r / theory[1] - 1) > 0.05:
            raise SystemExit("solver is more than 5 % off the textbook value")


if __name__ == "__main__":
    t0 = time.time()
    self_test()
    print(f"{time.time() - t0:.0f} s")
