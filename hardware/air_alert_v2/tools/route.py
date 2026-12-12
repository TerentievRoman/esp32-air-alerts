"""Простий трасувальник для плат v2: алгоритм Лі (Дейкстра/A*) на сітці, два шари, перехідні отвори.

Запуск: python3 -m tools.route gsm  →  пише tools/boards/gsm_routes.py (TRACKS, VIAS).
Без pcbnew: геометрію pad-ів бере з .kicad_mod бібліотеки KiCad і з опису плати. Остаточна перевірка —
DRC KiCad (make drc / tools.test_pcb). GND не трасується: його з'єднують заливки на обох шарах.
"""
import heapq
import math
import os
import sys

from tools import boards, sexp
from tools.boards import common
from tools.kicad_format import footprint_path

CLEARANCE = 0.2
SAFETY = 0.04          # запас на дискретизацію сітки
EDGE_CLEARANCE = 0.3
HOLE_CLEARANCE = 0.25
VIA_D, VIA_DRILL = 0.6, 0.3
VIA_COST = 12.0
TURN_COST = 0.6
LAYERS = ('F.Cu', 'B.Cu')
DIRS = [(1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1)]

# Ширина доріжок за мережею; решта 0,25 мм.
WIDTHS = {'VMODEM': 1.0, '+5V_IN': 1.0, '+5V': 0.5, 'SPK1': 0.5, 'SPK2': 0.5}


def rotate(dx, dy, rot):
    a = math.radians(rot)
    return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)


class Pad:
    """Мідь pad-а: прямокутник (cx, cy, hw, hh, rot) або коло (hw = hh = r, kind='circle')."""

    def __init__(self, ref, num, net, cx, cy, w, h, rot, kind, layers, hole=None):
        self.ref, self.num, self.net = ref, num, net
        self.cx, self.cy, self.hw, self.hh, self.rot, self.kind = cx, cy, w / 2, h / 2, rot, kind
        self.layers = layers
        self.hole = hole          # діаметр отвору (для NPTH мідь відсутня, лише отвір)

    def dist(self, x, y):
        """Відстань від точки до краю міді (0 всередині)."""
        dx, dy = rotate(x - self.cx, y - self.cy, -self.rot)
        if self.kind == 'circle':
            return max(0.0, math.hypot(dx, dy) - self.hw)
        if self.kind == 'oval':
            r = min(self.hw, self.hh)
            ex, ey = max(0.0, self.hw - r), max(0.0, self.hh - r)
            qx, qy = max(abs(dx) - ex, 0.0), max(abs(dy) - ey, 0.0)
            return max(0.0, math.hypot(qx, qy) - r)
        qx, qy = max(abs(dx) - self.hw, 0.0), max(abs(dy) - self.hh, 0.0)
        return math.hypot(qx, qy)

    def extent(self):
        return math.hypot(self.hw, self.hh)

    def inner(self):
        return min(self.hw, self.hh)


def _library_pads(part, b):
    path = footprint_path(part.footprint)
    with open(path) as f:
        tree = sexp.parse(f.read())
    out = []
    for n in tree:
        if not (isinstance(n, list) and n and n[0] == 'pad'):
            continue
        num, ptype, shape = str(n[1]), str(n[2]), str(n[3])
        get = lambda k: next((x[1:] for x in n if isinstance(x, list) and x[0] == k), None)
        at = [float(v) for v in get('at')]
        size = [float(v) for v in get('size')]
        prot = at[2] if len(at) > 2 else 0.0
        drill = get('drill')
        dx, dy = rotate(at[0], at[1], part.rot)
        x, y = part.at[0] + dx, part.at[1] + dy
        layers = {'F.Cu', 'B.Cu'} if ptype in ('thru_hole', 'np_thru_hole') else {'F.Cu'}
        kind = {'circle': 'circle', 'oval': 'oval'}.get(shape, 'rect')
        if shape == 'custom':   # фігурний pad: габарит з примітивів (кола, полігони)
            xs, ys = [size[0] / 2], [size[1] / 2]
            for prim in next((x for x in n if isinstance(x, list) and x[0] == 'primitives'), [])[1:]:
                pw = float(next((x[1] for x in prim if isinstance(x, list) and x[0] == 'width'), 0)) / 2
                if prim[0] == 'gr_circle':
                    c = next(x for x in prim if isinstance(x, list) and x[0] == 'center')
                    e = next(x for x in prim if isinstance(x, list) and x[0] == 'end')
                    rr = math.hypot(float(e[1]) - float(c[1]), float(e[2]) - float(c[2])) + pw
                    xs.append(abs(float(c[1])) + rr)
                    ys.append(abs(float(c[2])) + rr)
                for q in (x for x in sexp_walk(prim) if isinstance(x, list) and x and x[0] == 'xy'):
                    xs.append(abs(float(q[1])) + pw)
                    ys.append(abs(float(q[2])) + pw)
            size = [2 * max(xs), 2 * max(ys)]
        if ptype == 'np_thru_hole':
            d = float(drill[0])
            out.append(Pad(part.ref, '', None, x, y, d, d, 0.0, 'circle', layers, hole=d))
            continue
        net = common.pin_net(b.NETS, part.ref, num) if num else None
        out.append(Pad(part.ref, num, net, x, y, size[0], size[1], prot + part.rot, kind, layers))
    return out


def sexp_walk(node):
    yield node
    for x in node:
        if isinstance(x, list):
            yield from sexp_walk(x)


def board_pads(b):
    pads = []
    for part in b.PARTS:
        m = getattr(b, 'MODULES', {}).get(part.ref)
        if m is not None:
            first = m.get('first', '1')
            for num, (x, y) in common.module_pad_xy(part).items():
                kind = 'rect' if num == first else 'circle'
                pads.append(Pad(part.ref, num, common.pin_net(b.NETS, part.ref, num), x, y, 1.7, 1.7, 0.0, kind,
                                {'F.Cu', 'B.Cu'}))
            size = m.get('pad_size', 1.7)
            for num, (x, y) in m.get('pads', {}).items():
                kind = 'rect' if num == first else 'circle'
                pads.append(Pad(part.ref, num, common.pin_net(b.NETS, part.ref, num), x, y, size, size, 0.0, kind,
                                {'F.Cu', 'B.Cu'}))
        elif part.pins or part.footprint.startswith('MountingHole'):
            pads += _library_pads(part, b)
    return pads


def seg_dist(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    L = vx * vx + vy * vy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / L))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


class Router:
    def __init__(self, b, step):
        self.b = b
        self.step = step
        self.nx = int(b.BOARD.width / step) + 1
        self.ny = int(b.BOARD.height / step) + 1
        self.pads = board_pads(b)
        self.tracks = [(t.net, t.layer, t.width, list(t.points)) for t in b.TRACKS_FIXED] if hasattr(b, 'TRACKS_FIXED') else []
        self.vias = []

    def xy(self, i, j):
        return round(i * self.step, 4), round(j * self.step, 4)

    def _mark(self, grid, x0, y0, x1, y1, fn, limit):
        s = self.step
        i0, i1 = max(0, int((x0 - limit) / s)), min(self.nx - 1, int((x1 + limit) / s) + 1)
        j0, j1 = max(0, int((y0 - limit) / s)), min(self.ny - 1, int((y1 + limit) / s) + 1)
        for j in range(j0, j1 + 1):
            row = j * self.nx
            y = j * s
            for i in range(i0, i1 + 1):
                if not grid[row + i] and fn(i * s, y) < limit:
                    grid[row + i] = 1

    def blocked(self, net, half):
        """Сітки зайнятості для центру доріжки шириною 2*half (по шару) і для via."""
        n = self.nx * self.ny
        grids = {L: bytearray(n) for L in LAYERS}
        vgrid = bytearray(n)
        W, H, r = self.b.BOARD.width, self.b.BOARD.height, self.b.BOARD.corner_radius
        s = self.step
        for kind, rad in (('t', half), ('v', VIA_D / 2)):
            lim = EDGE_CLEARANCE + rad + SAFETY
            for j in range(self.ny):
                for i in range(self.nx):
                    x, y = i * s, j * s
                    d = min(x, y, W - x, H - y)
                    for cx, cy in ((r, r), (W - r, r), (r, H - r), (W - r, H - r)):
                        if abs(x - cx) <= r and abs(y - cy) <= r and (x - cx) * (cx - W / 2) > 0 and (y - cy) * (cy - H / 2) > 0:
                            d = min(d, r - math.hypot(x - cx, y - cy))
                    if d < lim:
                        if kind == 't':
                            for L in LAYERS:
                                grids[L][j * self.nx + i] = 1
                        else:
                            vgrid[j * self.nx + i] = 1
        for name, (x0, y0, x1, y1) in self.b.BOARD.keepouts.items():
            f = lambda x, y, x0=x0, y0=y0, x1=x1, y1=y1: math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1))
            for L in LAYERS:
                self._mark(grids[L], x0, y0, x1, y1, f, half + SAFETY)
            self._mark(vgrid, x0, y0, x1, y1, f, VIA_D / 2 + SAFETY)
        for p in self.pads:
            if p.net == net and net is not None:
                continue
            cl = HOLE_CLEARANCE if p.hole else CLEARANCE
            e = p.extent()
            for L in p.layers:
                self._mark(grids[L], p.cx - e, p.cy - e, p.cx + e, p.cy + e, p.dist, cl + half + SAFETY)
            self._mark(vgrid, p.cx - e, p.cy - e, p.cx + e, p.cy + e, p.dist, max(cl, HOLE_CLEARANCE) + VIA_D / 2 + SAFETY)
        for tnet, layer, w, pts in self.tracks:
            if tnet == net:
                continue
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                f = lambda x, y, ax=ax, ay=ay, bx=bx, by=by, w=w: max(0.0, seg_dist(x, y, ax, ay, bx, by) - w / 2)
                box = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
                self._mark(grids[layer], *box, f, CLEARANCE + half + SAFETY)
                self._mark(vgrid, *box, f, CLEARANCE + VIA_D / 2 + SAFETY)
        for vnet, (vx, vy) in self.vias:
            if vnet == net:
                continue
            f = lambda x, y, vx=vx, vy=vy: max(0.0, math.hypot(x - vx, y - vy) - VIA_D / 2)
            box = (vx, vy, vx, vy)
            for L in LAYERS:
                self._mark(grids[L], *box, f, CLEARANCE + half + SAFETY)
            self._mark(vgrid, *box, f, max(CLEARANCE, HOLE_CLEARANCE) + VIA_D / 2 + SAFETY)
        return grids, vgrid

    def pad_cells(self, p, half, grids):
        """Клітинки, з яких доріжка торкається pad-а (центр доріжки всередині міді)."""
        s = self.step
        out = set()
        e = p.extent()
        for j in range(max(0, int((p.cy - e) / s)), min(self.ny - 1, int((p.cy + e) / s) + 1) + 1):
            for i in range(max(0, int((p.cx - e) / s)), min(self.nx - 1, int((p.cx + e) / s) + 1) + 1):
                x, y = i * s, j * s
                if p.dist(x, y) == 0.0 and math.hypot(x - p.cx, y - p.cy) <= max(p.inner() - 0.05, 0.1):
                    for L in p.layers:
                        out.add((LAYERS.index(L), i, j))
        if not out:   # pad менший за крок сітки: найближча клітинка
            i, j = round(p.cx / s), round(p.cy / s)
            for L in p.layers:
                out.add((LAYERS.index(L), i, j))
        for (l, i, j) in out:   # власний pad не заважає
            grids[LAYERS[l]][j * self.nx + i] = 0
        return out

    def search(self, sources, targets, grids, vgrid, goal):
        nx = self.nx
        gl = [grids[LAYERS[0]], grids[LAYERS[1]]]
        gx, gy = goal
        dist = {}
        heap = []
        for (l, i, j) in sources:
            st = (l, i, j, -1)
            dist[st] = 0.0
            heapq.heappush(heap, (math.hypot(i - gx, j - gy), 0.0, st, None))
        prev = {}
        while heap:
            f, d, st, parent = heapq.heappop(heap)
            if st in prev:
                continue
            prev[st] = parent
            l, i, j, dr = st
            if (l, i, j) in targets:
                path = [st]
                while prev[path[-1]] is not None:
                    path.append(prev[path[-1]])
                return [(q[0], q[1], q[2]) for q in reversed(path)]
            for k, (di, dj) in enumerate(DIRS):
                ni, nj = i + di, j + dj
                if not (0 <= ni < self.nx and 0 <= nj < self.ny) or gl[l][nj * nx + ni]:
                    continue
                if di and dj and (gl[l][j * nx + ni] and gl[l][nj * nx + i]):
                    continue
                c = d + (1.4142 if di and dj else 1.0) + (TURN_COST if dr not in (-1, k) else 0.0)
                ns = (l, ni, nj, k)
                if ns not in prev and c < dist.get(ns, 1e18):
                    dist[ns] = c
                    heapq.heappush(heap, (c + math.hypot(ni - gx, nj - gy), c, ns, st))
            if not vgrid[j * nx + i]:
                ol = 1 - l
                if not gl[ol][j * nx + i]:
                    ns = (ol, i, j, -1)
                    c = d + VIA_COST
                    if ns not in prev and c < dist.get(ns, 1e18):
                        dist[ns] = c
                        heapq.heappush(heap, (c + math.hypot(i - gx, j - gy), c, ns, st))
        return None

    def route_net(self, net):
        w = WIDTHS.get(net, 0.25)
        half = w / 2
        pads = [p for p in self.pads if p.net == net]
        grids, vgrid = self.blocked(net, half)
        cells = {id(p): self.pad_cells(p, half, grids) for p in pads}
        tree = set(cells[id(pads[0])])
        todo = pads[1:]
        new_tracks, new_vias = [], []
        while todo:
            cx = sum(i for _, i, _ in tree) / len(tree)
            cy = sum(j for _, _, j in tree) / len(tree)
            todo.sort(key=lambda p: math.hypot(p.cx / self.step - cx, p.cy / self.step - cy))
            p = todo.pop(0)
            path = self.search(tree, cells[id(p)], grids, vgrid, (p.cx / self.step, p.cy / self.step))
            if path is None:
                raise RuntimeError(f'cannot route {net} to {p.ref}.{p.num}')
            tree |= set(path) | cells[id(p)]
            # шлях -> сегменти по шарах і via
            run = [path[0]]
            for q in path[1:]:
                if q[0] != run[-1][0]:
                    new_tracks.append((net, LAYERS[run[-1][0]], w, self._simplify(run)))
                    new_vias.append((net, self.xy(q[1], q[2])))
                    run = [q]
                else:
                    run.append(q)
            new_tracks.append((net, LAYERS[run[-1][0]], w, self._simplify(run)))
        for t in new_tracks:
            if len(t[3]) >= 2:
                self.tracks.append(t)
        self.vias += new_vias

    def _simplify(self, run):
        pts = [self.xy(i, j) for _, i, j in run]
        if len(pts) == 1:
            return pts
        out = [pts[0]]
        for k in range(1, len(pts) - 1):
            ax, ay = out[-1]
            bx, by = pts[k]
            cx, cy = pts[k + 1]
            if abs((bx - ax) * (cy - by) - (by - ay) * (cx - bx)) > 1e-9:
                out.append(pts[k])
        out.append(pts[-1])
        return out


def main(name, order):
    b = boards.load(name)
    r = Router(b, getattr(b, 'GRID', 0.254))
    for net in order:
        print('route', net, flush=True)
        r.route_net(net)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'boards', f'{name}_routes.py')
    with open(out, 'w') as f:
        f.write(f'"""Згенеровано tools/route.py для плати {name}. Не правити руками."""\n')
        f.write('from tools.boards.common import Track, Via\n\nTRACKS = [\n')
        for net, layer, w, pts in r.tracks:
            f.write(f'    Track({net!r}, {layer!r}, {w}, {[(round(x, 3), round(y, 3)) for x, y in pts]!r}),\n')
        f.write(']\nVIAS = [\n')
        for net, (x, y) in r.vias:
            f.write(f'    Via({net!r}, ({round(x, 3)}, {round(y, 3)})),\n')
        f.write(']\n')
    print('wrote', out, len(r.tracks), 'tracks', len(r.vias), 'vias')


if __name__ == '__main__':
    board = sys.argv[1]
    main(board, boards.load(board).ROUTE_ORDER)
