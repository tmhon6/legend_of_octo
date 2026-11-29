"""Land forms on the Surface: hills, valleys, cliffs and mountains (made by tools/gen_terrain.py).

Every tile of the Surface has a height (in tiles; 0 is the old flat ground):
  * hills and valleys rise and fall a quarter tile at a time, so they can be walked all over;
  * mesas stand well above the ground round them, with cliffs all round and one ramp up;
  * the rock rises into mountains: ridges between the regions, ranges round the edge of the world,
    two new snowy peaks, and a volcano with lava in its crater.

The rule: nothing that walks can cross between two tiles whose heights differ by more than half a
tile (world.Level.blocked asks steep()). Flying things and shots pass over.

The flat map shows the land with hill shading (lit from the top left), contour lines, rock cliff
faces and snow (paint(), baked into the map's cached pieces); first person shows the real heights."""
import os
import pygame
from settings import TILE

try:
    import terrain_data as _T
except ImportError:                     # (no land forms made yet)
    _T = None

MAX_STEP = 0.5                          # the biggest step between neighbouring tiles anything can walk
SNOW = 2.6                              # rock this high has snow on it
OFF = bool(os.environ.get('OCTO_NO_TERRAIN'))     # (tools/gen_terrain.py builds from the flat map)

if _T is not None and not OFF:
    X0, Y0 = _T.X0, _T.Y0
    _H = [[(ord(c) - 48 - _T.ZERO) * _T.STEP for c in row] for row in _T.ROWS]
    W, H = len(_H[0]), len(_H)
else:
    X0 = Y0 = 0
    _H = []
    W = H = 0
X1, Y1 = X0 + W - 1, Y0 + H - 1


def height(tx, ty):
    """The ground's height at a tile, in tiles (0 off the Surface)."""
    if X0 <= tx <= X1 and Y0 <= ty <= Y1:
        return _H[ty - Y0][tx - X0]
    return 0.0


def apply(level_rows):
    """Turn the new mountains to rock and the volcano's crater to lava (level_rows: the map's rows,
    as strings; changed in place)."""
    if _T is None or OFF:
        return
    for (x, y), ch in [(p, '#') for p in _T.ROCK] + [(p, 'l') for p in _T.LAVA]:
        row = level_rows[y]
        level_rows[y] = row[:x] + ch + row[x + 1:]


def steep(rect):
    """Does this rectangle straddle a cliff (tiles under it more than half a tile apart)?"""
    if not _H:
        return False
    x0, x1 = rect.left // TILE, (rect.right - 1) // TILE
    y0, y1 = rect.top // TILE, (rect.bottom - 1) // TILE
    if x1 < X0 or x0 > X1 or y1 < Y0 or y0 > Y1 or (x0 == x1 and y0 == y1):
        return False
    lo = hi = None
    for ty in range(max(y0, Y0), min(y1, Y1) + 1):
        row = _H[ty - Y0]
        for tx in range(max(x0, X0), min(x1, X1) + 1):
            v = row[tx - X0]
            if lo is None:
                lo = hi = v
            elif v < lo:
                lo = v
            elif v > hi:
                hi = v
    return lo is not None and hi - lo > MAX_STEP


# ---------------------------------------------------------------------------------------- drawing
CLIFF = {'desert': ((226, 172, 104), (176, 118, 64)), 'beach': ((226, 196, 140), (182, 148, 96)),
         'volcano': ((112, 92, 92), (66, 52, 56)), 'magma': ((112, 92, 92), (66, 52, 56))}
EARTH = ((162, 122, 80), (112, 80, 52))            # meadows and the jungle: earth under the grass
_lit = _dark = None


def warm(rows):
    """Make the Surface's light and shade now (while the game loads), not the first time it's seen.
    rows: the map's rows."""
    if _H and _lit is None:
        _shade_maps(lambda x, y: rows[y][x] in '#W')


def _shade_maps(solid):
    """Two little pictures of the whole Surface, a pixel a tile: the light on the slopes facing the top
    left (to add) and the shade on the others and down in the valleys (to multiply)."""
    global _lit, _dark
    lit = bytearray(W * H * 3)
    dark = bytearray(b'\xff' * (W * H * 3))
    rocky = [[solid(x + X0, y + Y0) for x in range(W)] for y in range(H)]
    for y in range(H):
        row, rrow = _H[y], rocky[y]
        yu, yd = max(0, y - 1), min(H - 1, y + 1)
        up, down, rup, rdown = _H[yu], _H[yd], rocky[yu], rocky[yd]
        for x in range(W):
            v = row[x]
            rock = rrow[x]
            xl, xr = max(0, x - 1), min(W - 1, x + 1)
            e = row[xr] if rrow[xr] == rock else v                  # (only the same kind of ground counts)
            w_ = row[xl] if rrow[xl] == rock else v
            s_ = down[x] if rdown[x] == rock else v
            n = up[x] if rup[x] == rock else v
            s = (e - w_) * 1.15 + (s_ - n) * 1.5 + (0.04 if rock else 0.07) * v
            s = max(-1.0, min(1.0, s))
            i = (y * W + x) * 3
            if s > 0:
                k = int(52 * s)
                lit[i:i + 3] = bytes((k, k, max(0, k - 6)))
            else:
                k = 255 + int(96 * s)
                dark[i:i + 3] = bytes((k, k, min(255, k + 10)))
    _lit = pygame.image.frombuffer(bytes(lit), (W, H), 'RGB').copy()
    _dark = pygame.image.frombuffer(bytes(dark), (W, H), 'RGB').copy()


def paint(level, surf, tx0, ty0, tx1, ty1, off):
    """Draw the land forms over the map's tiles tx0..tx1, ty0..ty1 (already drawn on surf, whose top
    left is at world pixel off): hill shading, contours, cliff faces and snow."""
    if not _H:
        return
    ax0, ay0, ax1, ay1 = max(tx0, X0), max(ty0, Y0), min(tx1, X1), min(ty1, Y1)
    if ax0 > ax1 or ay0 > ay1:
        return
    tiles = level.tiles

    def solid(x, y):
        return tiles[y][x] in '#W'
    if _lit is None:
        _shade_maps(solid)
    # 1) the light and shade of the hills, smooth from tile to tile
    sx0, sy0 = max(0, ax0 - X0 - 1), max(0, ay0 - Y0 - 1)
    sx1, sy1 = min(W - 1, ax1 - X0 + 1), min(H - 1, ay1 - Y0 + 1)
    size = (sx1 - sx0 + 1, sy1 - sy0 + 1)
    big = (size[0] * TILE, size[1] * TILE)
    dest = ((sx0 + X0) * TILE - off[0], (sy0 + Y0) * TILE - off[1])
    clip = surf.get_clip()
    surf.set_clip(pygame.Rect(ax0 * TILE - off[0], ay0 * TILE - off[1], (ax1 - ax0 + 1) * TILE, (ay1 - ay0 + 1) * TILE))
    half = (big[0] // 2, big[1] // 2)                      # (smoothed at half size, then doubled: cheaper)
    for src, flag in ((_dark, pygame.BLEND_RGB_MULT), (_lit, pygame.BLEND_RGB_ADD)):
        sm = pygame.transform.smoothscale(src.subsurface((sx0, sy0) + size), half)
        surf.blit(pygame.transform.scale(sm, big), dest, special_flags=flag)
    surf.set_clip(clip)
    # 2) contours, cliff faces and snow, tile by tile (what goes where is worked out once per piece)
    key = (ax0, ay0, ax1, ay1)
    ops = _ops.get(key)
    if ops is None:
        ops = _ops[key] = _work_out(level, ax0, ay0, ax1, ay1, solid)
    for op, tx, ty, a in ops:
        px, py = tx * TILE - off[0], ty * TILE - off[1]
        if op == 0:                                         # a cliff face (the higher ground is north)
            surf.blit(_face(level.themes[ty][tx] if level.themes else None, a, (tx * 5 + ty * 3) % 3), (px, py))
        elif op == 1:                                       # the top edge of higher ground
            surf.fill((60, 60, 60), (px, py, TILE, 1), special_flags=pygame.BLEND_RGB_ADD)
        elif op == 2:                                       # a contour line along the top
            surf.fill((26, 26, 18), (px, py, TILE, 1), special_flags=pygame.BLEND_RGB_SUB)
        elif op == 3:                                       # a cliff to the side: a strip of shadow
            surf.fill((70, 70, 60), (px + a, py, 2, TILE), special_flags=pygame.BLEND_RGB_SUB)
        elif op == 4:                                       # a contour line down the side
            surf.fill((26, 26, 18), (px, py, 1, TILE), special_flags=pygame.BLEND_RGB_SUB)
        else:                                               # snow on top of the high rock
            n = a
            surf.fill((140, 140, 150), (px + 3, py + 1 + n, TILE - 6, 4), special_flags=pygame.BLEND_RGB_ADD)
            surf.fill((110, 110, 120), (px + 5, py + n, TILE - 10, 2), special_flags=pygame.BLEND_RGB_ADD)


_ops = {}
_faces = {}


def _work_out(level, ax0, ay0, ax1, ay1, solid):
    ops = []
    for ty in range(ay0, ay1 + 1):
        row = _H[ty - Y0]
        for tx in range(ax0, ax1 + 1):
            v = row[tx - X0]
            if solid(tx, ty):
                if v >= SNOW and (tx, ty) not in UNDER_PEAKS:
                    ops.append((5, tx, ty, (tx * 7 + ty * 13) % 3))
                continue
            band = int(v + 8)                               # (whole-tile bands)
            if ty > Y0 and not solid(tx, ty - 1):
                vn = _H[ty - Y0 - 1][tx - X0]
                if vn - v > MAX_STEP:
                    ops.append((0, tx, ty, min(TILE - 2, int((vn - v) * 6) + 3)))
                elif vn - v < -MAX_STEP:
                    ops.append((1, tx, ty, 0))
                elif int(vn + 8) != band:
                    ops.append((2, tx, ty, 0))
            if tx > X0 and not solid(tx - 1, ty):
                vw = row[tx - X0 - 1]
                if abs(vw - v) > MAX_STEP:
                    ops.append((3, tx, ty, 0 if vw > v else -2))
                elif int(vw + 8) != band:
                    ops.append((4, tx, ty, 0))
    return ops


def _face(theme, hgt, variant):
    """A cliff face hgt pixels tall (with its shadow under it), as a picture (made once)."""
    key = (theme, hgt, variant)
    img = _faces.get(key)
    if img is None:
        top, bot = CLIFF.get(theme, EARTH)
        img = pygame.Surface((TILE, hgt + 2), pygame.SRCALPHA)
        for i in range(hgt):
            f = i / max(1, hgt - 1)
            img.fill(tuple(int(top[k] + (bot[k] - top[k]) * f) for k in range(3)) + (255,), (0, i, TILE, 1))
        for k in range(3):                                  # cracks down the face
            x = 2 + ((variant * 5 + k * 6) % 12)
            img.fill(tuple(max(0, int(c * 0.72)) for c in bot) + (255,), (x, 2, 1, max(1, hgt - 4)))
        img.fill(tuple(min(255, c + 40) for c in top) + (255,), (0, 0, TILE, 1))     # the lip
        img.fill((0, 0, 0, 70), (0, hgt, TILE, 2))                                   # its shadow
        _faces[key] = img
    return img


# ---------------------------------------------------------------------------------------- mountains
PEAKS = list(getattr(_T, 'PEAKS', [])) if (_T is not None and not OFF) else []
UNDER_PEAKS = {tuple(t) for p in PEAKS for t in p[5]}      # (the mountains' pictures stand over these)
ROCKS = {'volcano': ((118, 108, 112), (58, 52, 58)), 'magma': ((118, 108, 112), (58, 52, 58)),
         'jungle': ((150, 156, 136), (96, 104, 86)), 'desert': ((210, 166, 116), (156, 112, 72))}
STONE = ((178, 174, 166), (122, 120, 114))
FOOT = {'meadow': (120, 166, 86), 'jungle': (74, 128, 62), 'volcano': (92, 70, 66), 'magma': (92, 70, 66),
        'desert': (214, 178, 120), 'beach': (220, 196, 140)}      # the ground at a mountain's foot


def rock_face(theme):
    """A rock face for first person: layers of stone, lit at the top (for the Surface's rock)."""
    top, bot = ROCKS.get(theme, STONE)
    t = pygame.Surface((16, 16))
    for y in range(16):
        f = y / 15
        c = tuple(int(top[k] + (bot[k] - top[k]) * f) for k in range(3))
        pygame.draw.line(t, c, (0, y), (15, y))
    for y in (4, 9, 13):                                     # the layers
        pygame.draw.line(t, tuple(max(0, int(v * 0.78)) for v in top), (0, y), (15, y))
    for x, y0, y1 in ((3, 0, 4), (11, 4, 9), (6, 9, 13), (13, 13, 16)):
        pygame.draw.line(t, tuple(max(0, int(v * 0.7)) for v in bot), (x, y0), (x, y1 - 1))
    return t


class _MountainModel:
    """A big rocky mountain, seen from the south and a little above like everything else in 3D: ridged
    sides lit from the top left, snow on the top or (a volcano) a crater full of glowing lava."""

    def __init__(self, peak, theme):
        self.peak, self.theme = peak, theme

    def render(self):
        import math
        from settings import HI
        import props3d
        cx, cy, r, hgt, volcano, tiles = self.peak
        KX, KZ = props3d.KX, props3d.KZ
        S = HI
        R, Hp = r * TILE * 0.95, hgt * TILE * 0.78                # (its foot stays on its own rock)
        xs, ys = [t[0] for t in tiles], [t[1] for t in tiles]
        fx, fy = min(xs) * TILE, min(ys) * TILE                  # the footprint's top left (the anchor)
        mx, my = (cx + 0.5) * TILE, (cy + 0.5) * TILE
        pad = int(R * 0.45) + 12                                 # (the lumpy sides reach past the rock)
        w = int((max(xs) + 1 - min(xs)) * TILE + 2 * pad) * S
        h = int((max(ys) + 1 - min(ys)) * TILE + KZ * Hp + 2 * pad) * S
        ax, ay = pad * S, int(KZ * Hp + pad) * S
        img = pygame.Surface((w, h), pygame.SRCALPHA)

        def at(x, y, z):
            return ((x - fx - KX * z) * S + ax, (y - fy - KZ * z) * S + ay)
        top, bot = ROCKS.get(self.theme, STONE)
        foot = FOOT.get(self.theme, (120, 166, 86))
        rnd = __import__('random').Random(cx * 131 + cy)
        n = 30
        jit = [0.86 + 0.24 * rnd.random() for _ in range(n)]
        rings = [(0.0, 1.0), (0.42, 0.6), (0.76, 0.27), (0.93, 0.1)] if not volcano else \
            [(0.0, 1.0), (0.45, 0.62), (0.82, 0.34)]
        pts = []
        for z, rr in rings:
            ring = []
            for i in range(n):
                a = i / n * math.tau
                j_ = 1 + (jit[i] - 1) * (0.35 if z == 0 else 1.0)    # (a smoother foot, craggier ridges)
                k = rr * j_ * (1 + 0.12 * math.sin(a * 3 + cx))
                ring.append((mx + math.cos(a) * R * k, my + math.sin(a) * R * k * 0.92, z * Hp))
            pts.append(ring)
        apex = (mx - 2, my - 1, Hp)
        # a soft shadow on the ground, down and to the right
        sh = pygame.Surface((w, h), pygame.SRCALPHA)
        bx, by = at(mx + R * 0.25, my + R * 0.2, 0)
        pygame.draw.ellipse(sh, (0, 0, 0, 70), (bx - R * 1.05 * S, by - R * 0.75 * S, 2.1 * R * S, 1.5 * R * S))
        img.blit(sh, (0, 0))
        L = (-0.45, -0.55, 0.7)
        V = (KX, KZ, 1.0)
        facets = []

        def add(poly3, snowy):
            (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = poly3[0], poly3[1], poly3[-1]
            ux, uy, uz = x1 - x0, y1 - y0, z1 - z0
            vx, vy, vz = x2 - x0, y2 - y0, z2 - z0
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1
            nx, ny, nz = nx / ln, ny / ln, nz / ln
            if nz < 0:
                nx, ny, nz = -nx, -ny, -nz
            if nx * V[0] + ny * V[1] + nz * V[2] <= 0:
                return
            dot = nx * L[0] + ny * L[1] + nz * L[2]
            lum = 0.66 + 0.5 * max(0.0, dot) - 0.12 * max(0.0, -dot) + rnd.uniform(-0.05, 0.05)
            zc = sum(p[2] for p in poly3) / len(poly3)
            f = min(1.0, zc / Hp)
            if snowy:
                base = (238, 244, 252)
            elif f < 0.3:                                          # grass (or ash) at its foot, into rock
                g = foot
                base = tuple(int(g[k] + (bot[k] - g[k]) * (f / 0.3)) for k in range(3))
            else:
                base = tuple(int(bot[k] + (top[k] - bot[k]) * ((f - 0.3) / 0.7)) for k in range(3))
            col = tuple(max(0, min(255, int(c * lum))) for c in base)
            depth = sum(p[0] * V[0] + p[1] * V[1] + p[2] * V[2] for p in poly3) / len(poly3)
            facets.append((depth, [at(*p) for p in poly3], col))
        for j in range(len(rings) - 1):
            for i in range(n):
                a, b = pts[j][i], pts[j][(i + 1) % n]
                c, d = pts[j + 1][(i + 1) % n], pts[j + 1][i]
                add([a, b, c, d], (not volcano) and rings[j][0] >= 0.4 and (j > 1 or rnd.random() < 0.35))
        if volcano:                                             # the crater rim, and lava in it
            rim = pts[-1]
            for i in range(n):
                add([rim[i], rim[(i + 1) % n], (mx, my, Hp * 0.86)], False)
        else:
            for i in range(n):
                add([pts[-1][i], pts[-1][(i + 1) % n], apex], True)
        for _d, poly, col in sorted(facets, key=lambda f: f[0]):
            pygame.draw.polygon(img, col, poly)
            pygame.draw.polygon(img, tuple(int(c * 0.86) for c in col), poly, 1)
        if volcano:                                             # lava running down from the crater
            for i in range(0, n, 5):
                a = i / n * math.tau + 0.3
                if math.sin(a) < -0.2:
                    continue                                    # (the ones on the far side are hidden)
                pts_l = []
                for k in range(9):
                    f = k / 8
                    rr = R * (0.34 + 0.55 * f)
                    wob = math.sin(f * 7 + i) * 0.08
                    pts_l.append(at(mx + math.cos(a + wob) * rr, my + math.sin(a + wob) * rr * 0.92, Hp * (0.82 - 0.7 * f)))
                pygame.draw.lines(img, (190, 60, 20), False, pts_l, max(2, 2 * S))
                pygame.draw.lines(img, (255, 150, 50), False, pts_l[:6], max(1, S))
            ex, ey = at(mx, my, Hp * 0.84)
            rw, rh = R * 0.34 * S, R * 0.34 * 0.92 * S * 0.8
            glow = pygame.Surface((w, h), pygame.SRCALPHA)
            pygame.draw.ellipse(glow, (255, 120, 40, 90), (ex - rw * 1.5, ey - rh * 1.6, rw * 3, rh * 3))
            img.blit(glow, (0, 0))
            pygame.draw.ellipse(img, (120, 30, 10), (ex - rw, ey - rh, rw * 2, rh * 2))
            pygame.draw.ellipse(img, (255, 110, 30), (ex - rw * 0.82, ey - rh * 0.78, rw * 1.64, rh * 1.56))
            pygame.draw.ellipse(img, (255, 220, 90), (ex - rw * 0.4, ey - rh * 0.4, rw * 0.8, rh * 0.8))
        return img, (ax, ay)


def add_props(props3d, theme_of):
    """The mountains' pictures go in the 3D layer, standing over plain ground (props3d.FLAT)."""
    for i, peak in enumerate(PEAKS):
        tiles = peak[5]
        xs, ys = [t[0] for t in tiles], [t[1] for t in tiles]
        theme = theme_of(peak[0], peak[1])
        key = f'mountain{i}'
        prop = props3d.Prop(key, min(xs) * TILE, min(ys) * TILE, (max(xs) + 1 - min(xs)) * TILE,
                            (max(ys) + 1 - min(ys)) * TILE, builder=lambda pk=peak, th=theme: _MountainModel(pk, th))
        prop.base = (peak[1] + 0.5) * TILE      # (sorted by its middle: whoever stands south of it is in front)
        props3d.PROPS.append(prop)
        for t in tiles:
            props3d.FLAT.add(tuple(t))
