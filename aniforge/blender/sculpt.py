"""Shape tools for detailed characters: solids described by distance, skins around them, cut cloth and swinging strands.

Plain numpy, no Blender in here. Lengths are metres. X is the character's left, -Y is forwards, Z is up.
"""

import math

import numpy as np


# --- curves through a few measured points ---

def bend(xs, rows, at):
    """A smooth curve through measured points that never overshoots them. rows: one row of numbers for each x."""
    xs, rows, at = np.asarray(xs, float), np.asarray(rows, float), np.asarray(at, float)
    flat = rows.ndim == 1
    rows = rows[:, None] if flat else rows
    step = np.diff(xs)[:, None]
    slope = np.diff(rows, axis=0) / step
    inner = np.zeros_like(rows)
    a, b = slope[:-1], slope[1:]
    same = a * b > 0
    before, after = 2 * step[1:] + step[:-1], step[1:] + 2 * step[:-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        inner[1:-1] = np.where(same, (before + after) / (before / a + after / b), 0)
    inner[0], inner[-1] = slope[0], slope[-1]
    place = np.clip(at, xs[0], xs[-1])
    n = np.clip(np.searchsorted(xs, place, side="right") - 1, 0, len(xs) - 2)
    h = (xs[n + 1] - xs[n])[..., None]
    t = ((place - xs[n])[..., None]) / h
    out = (rows[n] * (1 + 2 * t) * (1 - t) ** 2 + inner[n] * h * t * (1 - t) ** 2
           + rows[n + 1] * t * t * (3 - 2 * t) + inner[n + 1] * h * t * t * (t - 1))
    return out[..., 0] if flat else out


class Table:
    """Measurements at several heights, read quickly and smoothly at any height."""

    def __init__(self, *rows, fine=400):
        rows = np.array(sorted(rows), float)
        self.low, self.high = rows[0, 0], rows[-1, 0]
        self.at = np.linspace(self.low, self.high, fine)
        self.values = bend(rows[:, 0], rows[:, 1:], self.at)

    def __call__(self, z):
        return [np.interp(z, self.at, column) for column in self.values.T]


def step(value, start, end):
    """0 before start, 1 after end, soft between them."""
    t = np.clip((value - start) / (end - start), 0, 1)
    return t * t * (3 - 2 * t)


# --- solids: how far a point is from the surface, negative inside ---

def oval(x, y, a, b):
    k = np.sqrt((x / a) ** 2 + (y / b) ** 2)
    steep = np.sqrt((x / (a * a)) ** 2 + (y / (b * b)) ** 2)
    return np.where(k < 1e-3, -np.minimum(a, b), k * (k - 1) / np.maximum(steep, 1e-9))


def column(points, table):
    """A solid from cuts at several heights: middle x, middle y, half width, depth in front, depth behind."""
    x, y, z = points
    cx, cy, wide, front, back = table(np.clip(z, table.low, table.high))
    side = y - cy
    inside = oval(x - cx, side, wide, np.where(side < 0, front, back))
    past = np.maximum(np.maximum(table.low - z, z - table.high), 0)
    return np.where(past > 0, np.hypot(np.maximum(inside, 0), past) + np.minimum(inside, 0) * .0, inside)


def ball(points, centre, size):
    x, y, z = (p - c for p, c in zip(points, centre))
    a, b, c = size
    k = np.sqrt((x / a) ** 2 + (y / b) ** 2 + (z / c) ** 2)
    steep = np.sqrt((x / a ** 2) ** 2 + (y / b ** 2) ** 2 + (z / c ** 2) ** 2)
    return np.where(k < 1e-3, -min(size), k * (k - 1) / np.maximum(steep, 1e-9))


def rod(points, a, b, thick, end=None):
    """A round rod that may get thinner."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    way = b - a
    away = [p - c for p, c in zip(points, a)]
    t = np.clip(sum(d * w for d, w in zip(away, way)) / (way @ way), 0, 1)
    return np.sqrt(sum((d - t * w) ** 2 for d, w in zip(away, way))) - (thick + ((thick if end is None else end) - thick) * t)


def melt(a, b, soft):
    """Both solids as one, with a soft crease."""
    near = np.maximum(0, soft - np.abs(a - b)) / soft
    return np.minimum(a, b) - near * near * soft * .25


def split(points):
    return np.asarray(points, float).T


def slope(solid, points, h=6e-4):
    """The direction away from the surface, not yet of length one."""
    points = np.asarray(points, float)
    out = np.empty_like(points)
    for axis in range(3):
        shift = np.zeros(3)
        shift[axis] = h
        out[:, axis] = solid(split(points + shift)) - solid(split(points - shift))
    return out / (2 * h)


def skin(solid, low, high, cell, even=False, settle=2):
    """Four-sided faces around a solid. `even`: left and right are the same, so only one half is worked out."""
    low, high = np.asarray(low, float), np.asarray(high, float)
    if even:
        half = int(math.ceil(high[0] / cell))
        axes = [np.arange(half + 1) * cell]
    else:
        axes = [np.arange(low[0], high[0] + cell, cell)]
    axes += [np.arange(low[i], high[i] + cell, cell) for i in (1, 2)]
    layers = []
    for start in range(0, len(axes[0]), 24):
        grid = np.meshgrid(axes[0][start:start + 24], axes[1], axes[2], indexing="ij")
        layers.append(solid(grid).astype(np.float32))
    field = np.concatenate(layers)
    if even:
        field = np.concatenate([field[:0:-1], field])
        axes[0] = np.concatenate([-axes[0][:0:-1], axes[0]])
    inside = field < 0
    shape = tuple(n - 1 for n in field.shape)
    count, total, summed = np.zeros(shape, np.int8), np.zeros(shape, np.int8), np.zeros((*shape, 3), np.float32)
    corner = lambda array, i, j, k: array[i:i + shape[0], j:j + shape[1], k:k + shape[2]]
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                count += corner(inside, i, j, k)
    live = (count > 0) & (count < 8)
    for axis in range(3):
        for u in (0, 1):
            for v in (0, 1):
                begin = [u, v]
                begin.insert(axis, 0)
                end = list(begin)
                end[axis] = 1
                a, b = corner(field, *begin)[live], corner(field, *end)[live]
                cross = (a < 0) != (b < 0)
                f = np.where(cross, a / np.where(cross, a - b, 1), 0)
                spot = np.tile(np.array(begin, np.float32), (len(f), 1))
                spot[:, axis] = f
                summed[live] += spot * cross[:, None]
                total[live] += cross
    cells = np.argwhere(live)
    points = np.stack([axes[i][cells[:, i]] for i in range(3)], 1) + summed[live] / total[live][:, None] * cell
    index = np.full(shape, -1, np.int64)
    index[live] = np.arange(len(points))
    faces = []
    for axis in range(3):
        one, two = [slice(None)] * 3, [slice(None)] * 3
        one[axis], two[axis] = slice(None, -1), slice(1, None)
        a, b = inside[tuple(one)], inside[tuple(two)]
        u, v = [n for n in range(3) if n != axis]
        for flip, crossing in ((False, a & ~b), (True, ~a & b)):
            at = np.argwhere(crossing)
            keep = (at[:, u] > 0) & (at[:, v] > 0) & (at[:, u] < shape[u]) & (at[:, v] < shape[v])
            at = at[keep]
            around = []
            for du, dv in ((1, 1), (0, 1), (0, 0), (1, 0)):
                spot = at.copy()
                spot[:, u] -= du
                spot[:, v] -= dv
                around.append(index[spot[:, 0], spot[:, 1], spot[:, 2]])
            quad = np.stack(around, 1)
            faces.append(quad[:, ::-1] if flip != (axis == 1) else quad)
    faces = np.concatenate(faces)
    faces = faces[(faces >= 0).all(1)]
    for _ in range(settle):
        way = slope(solid, points)
        push = way * (solid(split(points)) / np.maximum((way ** 2).sum(1), 1e-6))[:, None]
        far = np.linalg.norm(push, axis=1)
        points = points - push * np.minimum(1, cell * .6 / np.maximum(far, 1e-9))[:, None]
    return points, faces


# --- cloth cut from a skin ---

def triangles(faces):
    faces = np.asarray(faces)
    return faces if faces.shape[1] == 3 else np.concatenate([faces[:, [0, 1, 2]], faces[:, [0, 2, 3]]])


def cut(points, faces, value, *more):
    """Keeps the part where value is above 0, with a clean edge. `more` are numbers for each point, cut in the same way."""
    faces, value = triangles(faces), np.asarray(value, float)
    data = np.column_stack([points, *more]) if more else np.asarray(points, float)
    good = value[faces] > 0
    count = good.sum(1)
    whole, parts, extra, made = faces[count == 3], [], [], {}

    def between(a, b):
        key = (a, b) if a < b else (b, a)
        if key not in made:
            f = value[a] / (value[a] - value[b])
            made[key] = len(data) + len(extra)
            extra.append(data[a] + (data[b] - data[a]) * f)
        return made[key]

    for face, keep, n in zip(faces[(count == 1) | (count == 2)], good[(count == 1) | (count == 2)], count[(count == 1) | (count == 2)]):
        turn = int(np.argmax(keep)) if n == 1 else (int(np.argmin(keep)) + 1) % 3
        a, b, c = (int(face[(turn + i) % 3]) for i in range(3))
        if n == 1:
            parts.append((a, between(a, b), between(a, c)))
        else:
            ac, bc = between(a, c), between(b, c)
            parts += [(a, b, bc), (a, bc, ac)]
    faces = np.concatenate([whole, np.array(parts, int).reshape(-1, 3)])
    data = np.concatenate([data, np.array(extra).reshape(-1, data.shape[1])])
    used, back = np.unique(faces, return_inverse=True)
    data = data[used]
    out = [data[:, :3], back.reshape(-1, 3)]
    spot = 3
    for one in more:
        wide = 1 if np.ndim(one) == 1 else np.shape(one)[1]
        out.append(data[:, spot] if np.ndim(one) == 1 else data[:, spot:spot + wide])
        spot += wide
    return out


def facing(points, faces):
    """The direction of every point of a mesh."""
    faces = np.asarray(faces)
    a, b, c = points[faces[:, 0]], points[faces[:, 1]], points[faces[:, 2]]
    way = np.cross(b - a, c - a)
    out = np.zeros_like(points)
    for n in range(faces.shape[1]):
        np.add.at(out, faces[:, n], way)
    return out / np.maximum(np.linalg.norm(out, axis=1), 1e-12)[:, None]


def border(faces):
    """The edges that only one face uses, in the direction of that face."""
    faces = np.asarray(faces)
    edges = np.concatenate([faces[:, [n, (n + 1) % faces.shape[1]]] for n in range(faces.shape[1])])
    big = int(faces.max()) + 1
    key, back = edges[:, 0] * big + edges[:, 1], edges[:, 1] * big + edges[:, 0]
    return edges[~np.isin(key, back)]


def thicken(points, faces, thick):
    """A sheet with two sides and closed edges. Returns points, faces, and for each face 0 outside, 1 inside, 2 edge."""
    faces, n = triangles(faces), len(points)
    inner = points - facing(points, faces) * thick
    edge = border(faces)
    rim = np.concatenate([np.stack([edge[:, 1], edge[:, 0], edge[:, 0] + n], 1), np.stack([edge[:, 1], edge[:, 0] + n, edge[:, 1] + n], 1)])
    side = np.concatenate([np.zeros(len(faces), int), np.ones(len(faces), int), np.full(len(rim), 2)])
    return np.concatenate([points, inner]), np.concatenate([faces, faces[:, ::-1] + n, rim]), side


# --- bands that follow a path ---

def lock(path, wide, thick, out, across=9, sharp=1.5):
    """A strand of hair or a strap: a band with a lens-shaped cut. `out` points away from the body.

    path: ... x rows x 3. wide, thick: half sizes for every row. Returns ... x rows x across x 3. The first column is
    one edge, then come the outer side, the other edge and the inner side.
    """
    path = np.asarray(path, float)
    way = unit(np.gradient(path, axis=-2))
    out = np.broadcast_to(np.asarray(out, float), path.shape)
    out = unit(out - way * (out * way).sum(-1, keepdims=True))
    side = np.cross(way, out)
    angle = np.linspace(0, 2 * np.pi, across, endpoint=False)
    x, y = np.cos(angle), np.sin(angle)
    y = np.sign(y) * np.abs(y) ** sharp  # 1: a round cut
    wide, thick = np.asarray(wide, float)[..., None, None], np.asarray(thick, float)[..., None, None]
    return path[..., None, :] + side[..., None, :] * (x[:, None] * wide) + out[..., None, :] * (y[:, None] * thick)


def unit(way):
    return way / np.maximum(np.linalg.norm(way, axis=-1, keepdims=True), 1e-9)


def lock_faces(locks, rows, across):
    """The faces of several bands that are stored one after the other."""
    r, i = np.meshgrid(np.arange(rows - 1), np.arange(across), indexing="ij")
    j = (i + 1) % across
    one = np.stack([r * across + j, r * across + i, (r + 1) * across + i, (r + 1) * across + j], -1).reshape(-1, 4)
    faces = (one[None] + np.arange(locks)[:, None, None] * rows * across).reshape(-1, 4)
    ends = [tuple(n * rows * across + k for k in ring) for n in range(locks)
            for ring in (range(across), reversed(range((rows - 1) * across, rows * across)))]
    return [tuple(f) for f in faces.tolist()] + ends


def between(few, many):
    """A table that turns a few points of a chain into many points on a smooth curve through them."""
    at = np.linspace(0, few - 1, many)
    n = np.minimum(at.astype(int), few - 2)
    t = at - n
    table = np.zeros((many, few))
    for shift, weight in ((-1, -.5 * t + t * t - .5 * t ** 3), (0, 1 - 2.5 * t * t + 1.5 * t ** 3),
                          (1, .5 * t + 2 * t * t - 1.5 * t ** 3), (2, -.5 * t * t + .5 * t ** 3)):
        spot = n + shift
        low, high = spot < 0, spot > few - 1  # beyond an end the chain goes on straight
        rows = np.arange(many)
        table[rows[~low & ~high], spot[~low & ~high]] += weight[~low & ~high]
        for past, end, inner in ((low, 0, 1), (high, few - 1, few - 2)):
            table[rows[past], end] += 2 * weight[past]
            table[rows[past], inner] -= weight[past]
    return table


# --- hair and cloth that arrive late ---

class Strands:
    """Chains of points that hang on the body, swing behind it and never enter it.

    rest: chains x points x 3 in the space of the bone that carries them. firm: how strongly each point keeps its shape.
    beside: pairs of chains that are sewn together, as in a coat.
    """

    RATE = 120

    def __init__(self, rest, firm, heavy=.25, beside=(), slow=.10):
        self.rest, self.firm, self.heavy, self.slow = np.asarray(rest, float), np.asarray(firm, float), heavy, slow
        self.length = np.linalg.norm(np.diff(self.rest, axis=1), axis=2)
        self.beside = np.asarray(beside, int).reshape(-1, 2)
        self.wide = np.linalg.norm(self.rest[self.beside[:, 0]] - self.rest[self.beside[:, 1]], axis=2) if len(self.beside) else None
        self.restart()

    def restart(self):
        self.now = self.old = None
        self.time = None

    def move(self, turn, place, scale, t, wind, solids):
        """turn, place, scale: where the carrying bone is. solids: (a, b, thick a, thick b) rods in the world. Returns world points."""
        goal = place + (self.rest * scale) @ turn.T
        if self.now is None or t < self.time or t - self.time > .5:
            self.now, self.old, self.time, self.goal, self.solids = goal.copy(), goal.copy(), t, goal, solids
            steps, h = 45, 1 / 60
        else:
            steps = max(1, int(round((t - self.time) * self.RATE)))
            h = (t - self.time) / steps if t > self.time else 0
        if not h:
            return self.now
        before, after = self.goal, goal
        settle = self.time == t
        for n in range(steps):
            f = 1 if settle else (n + 1) / steps
            aim = before + (after - before) * f
            clock = t if settle else self.time + h * (n + 1)
            # The body moves in small steps too. A fast leg would otherwise jump past the cloth and come out on its other side.
            here = [(a + (c - a) * f, b + (d - b) * f, *thick) for (a, b, *_), (c, d, *thick) in zip(self.solids, solids)]
            self._step(aim, h, clock, wind, scale, here, calm=settle)
        self.goal, self.time, self.solids = goal, t, solids
        return self.now

    def _step(self, aim, h, clock, wind, scale, solids, calm):
        now, chains = self.now, len(self.now)
        speed = (now - self.old) * (1 - self.slow) * (.8 if calm else 1)
        phase = np.arange(chains)[:, None] * .7 - np.arange(now.shape[1])[None] * .5
        breeze = np.stack([np.sin(clock * 3.1 + phase), np.cos(clock * 2.3 + phase * .8) + .5, np.zeros_like(phase)], 2) * wind
        loose = 1 - self.firm[..., None]
        ahead = now + speed + loose * (np.array((0, 0, -9.81 * self.heavy)) + breeze) * h * h
        pull = 1 - (1 - self.firm[..., None]) ** (h * 60)
        ahead += (aim - ahead) * pull
        ahead[:, 0] = aim[:, 0]
        for _ in range(3):
            if self.wide is not None:
                a, b = self.beside[:, 0], self.beside[:, 1]
                way = ahead[b] - ahead[a]
                far = np.maximum(np.linalg.norm(way, axis=2), 1e-9)
                fix = way * ((far - self.wide * scale) / far * .25)[..., None]
                np.add.at(ahead, a, fix)
                np.add.at(ahead, b, -fix)
            for a, b, thick, thin in solids:
                line = b - a
                f = np.clip(((ahead - a) @ line) / max(line @ line, 1e-9), 0, 1)
                away = ahead - a - f[..., None] * line
                far = np.maximum(np.linalg.norm(away, axis=2), 1e-9)
                deep = thick + (thin - thick) * f - far
                ahead += away / far[..., None] * np.maximum(deep, 0)[..., None]
            ahead[..., 2] = np.maximum(ahead[..., 2], .008)
            ahead[:, 0] = aim[:, 0]
            for r in range(1, ahead.shape[1]):
                way = ahead[:, r] - ahead[:, r - 1]
                far = np.maximum(np.linalg.norm(way, axis=1), 1e-9)
                ahead[:, r] = ahead[:, r - 1] + way / far[:, None] * (self.length[:, r - 1] * scale)[:, None]
        self.old, self.now = now, ahead
