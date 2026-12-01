"""First person: Octo's own view, looking the way he faces (E, or the VIEW button, turns it on and off).

What it draws, back to front:
- the sky (clouds, and the sun in the north-west) or, in the sea, the bright water far above,
- the ground, with texture: the map's own floor laid flat and seen in perspective, a screen row at a
  time (class Ground), with soft shade along the foot of every wall and under kelp and trees,
- the land itself: a raycaster over the tile map, one column at a time. Each tile's floor tints the
  ground's texture with its own colour, and where the next tile is higher (rock, a wall, a step, a
  door) its face is a column of that tile's picture, lit on the sides facing the sun and shaded on
  the others. Natural rock rises and falls from place to place, with a rough, uneven top,
- things standing up (kelp, trees, statues, creatures, folk, treasure, buildings) as pictures that
  always face Octo, creatures with soft shadows under them,
- in the sea, sunlight: rays slanting down through the water, light rippling over the sea floor, and
  little specks drifting in the water (in the deep and the dungeons too),
- Octo's own tentacles, reaching up from the bottom of the view.
Everything fades into the haze (the water, the sky's blue, or the dark) far away.

Only the drawing changes: everything still happens on the map as before. Left and right turn, up and
down swim forwards and back (game.fp_controls), and attacks aim where Octo looks."""
import math
import random
import pygame
import gfx
import world
import blocks3d
import props3d
import terrain
from settings import TILE, PLAY_W, PLAY_H, HI

FOV = 1.15                          # radians across the view (about 66 degrees)
HALF_TAN = math.tan(FOV / 2)
FOCAL = (PLAY_W / 2) / HALF_TAN     # pixels across for one tile, one tile away
HORIZON = int(PLAY_H * 0.42)        # (above the middle: from up high, Octo looks a little down)
EYE = 1.6                           # how high the view is, in tiles (well up, to see far)
WALL_H = 2.5                        # how tall a wall stands, in tiles
ROCK_VARY = 0.5                     # natural rock rises and falls this much from place to place,
ROUGH = 0.3                         # and its top edge is this rough
STEP_H = 0.5                        # one step of the pyramid, in tiles
SNOW_H = 1.75 + terrain.SNOW        # rock this high has snow on top
DECOR = set('CKS')                  # tiles that stand up as pictures (kelp, coral, trees, statues)
WALLS = set(world.SOLID_ALL) - DECOR | {'X', 'G'}
FOG_LEVELS = 16
FOGK = [(i / FOG_LEVELS) ** 1.6 for i in range(FOG_LEVELS + 1)]    # the haze at each step out: clear near
TURN = 0.055                        # radians a frame, turning at full stick
COLW = 2 if HI >= 3 else 4          # pixels per column (the browser draws fewer, wider ones)
NEUTRAL = 224                       # the ground texture's middle grey (lighter is lit, darker in shade)
BOOST = 255 / NEUTRAL               # (a floor colour, made this much brighter, times middle grey is itself)
FLOOR, DECO, STEP, WALL, ROCK = range(5)                # what a tile is, for the drawing
CITY_THEMES = {c['theme'] for c in world.CITIES.values()}
SUN = math.atan2(-1, -1) % math.tau                     # the sun is in the north-west (the map's top left)
HMAX = WALL_H + ROCK_VARY + ROUGH + 0.05                # nothing off the Surface stands taller
MULT, ADD = pygame.BLEND_RGB_MULT, pygame.BLEND_RGB_ADD


def _shade(c):
    return (c[0] * 7 // 8, c[1] * 7 // 8, c[2] * 7 // 8)


def _mix(a, b, k):
    return (int(a[0] + (b[0] - a[0]) * k), int(a[1] + (b[1] - a[1]) * k), int(a[2] + (b[2] - a[2]) * k))


def _hash01(x, y, salt=0):
    n = (x * 374761393 + y * 668265263 + salt * 2246822519) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffff) / 65535.0


def _vnoise(x, y, size, salt=0):
    """Smooth noise from -1 to 1 over the map, changing over about `size` tiles."""
    fx, fy = x / size, y / size
    ix, iy = math.floor(fx), math.floor(fy)
    ax, ay = fx - ix, fy - iy
    ax, ay = ax * ax * (3 - 2 * ax), ay * ay * (3 - 2 * ay)
    a = _hash01(ix, iy, salt) + (_hash01(ix + 1, iy, salt) - _hash01(ix, iy, salt)) * ax
    b = _hash01(ix, iy + 1, salt) + (_hash01(ix + 1, iy + 1, salt) - _hash01(ix, iy + 1, salt)) * ax
    return (a + (b - a) * ay) * 2 - 1


def _rough_table():
    rnd = random.Random(7)
    v = [rnd.uniform(-1, 1) for _ in range(256)]
    for _ in range(2):                                  # (smoothed: bumps, not spikes)
        v = [(v[i - 1] + 2 * v[i] + v[(i + 1) % 256]) / 4 for i in range(256)]
    top = max(abs(x) for x in v)
    return [x / top for x in v]


ROUGH_NOISE = _rough_table()


# each world's look: water or sky above (at the top, at the horizon), the haze, how far you see, and the
# light on rock faces facing west, east, north and south (the sun is in the north-west)
LOOKS = {
    'sea': ((96, 186, 226), (26, 72, 124), (22, 64, 112), 22.0, (1.0, 0.8, 0.92, 0.74)),
    'under': ((40, 24, 70), (18, 12, 36), (14, 10, 30), 16.0, (0.95, 0.78, 0.9, 0.72)),
    'land': ((96, 164, 240), (196, 226, 250), (176, 208, 236), 34.0, (1.0, 0.62, 0.86, 0.56)),
    'sky': ((84, 150, 236), (214, 234, 255), (200, 224, 250), 34.0, (1.0, 0.66, 0.88, 0.6)),
    'dark': ((6, 8, 14), (6, 8, 14), (4, 6, 10), 5.0, (0.95, 0.75, 0.88, 0.7)),
    'dungeon': ((30, 34, 54), (16, 18, 30), (12, 14, 24), 16.0, (0.96, 0.74, 0.88, 0.68)),
}
SPECKS = {'sea': (206, 232, 246), 'under': (180, 164, 236), 'dungeon': (132, 126, 116)}
if HI < 3:              # (the browser: on the hills, a little less far, to stay smooth; still twice as far as before)
    LOOKS['land'] = LOOKS['land'][:3] + (26.0,) + LOOKS['land'][4:]
    LOOKS['sky'] = LOOKS['sky'][:3] + (26.0,) + LOOKS['sky'][4:]
DECOR_MAX = 64 if HI >= 3 else 44   # how many kelp, trees and the like stand up in view (the nearest)


def _rock_face(col, seed=0):
    """Natural rock for first person: lumpy, cracked stone in a rock's own colour, lit from the top left
    (32 pixels a side; it tiles both ways, so a face can repeat it)."""
    n = 32
    rnd = random.Random(seed * 7919 + col[0] * 65536 + col[1] * 256 + col[2])
    grids = [(4, [[rnd.random() for _ in range(4)] for _ in range(4)], 0.5),
             (8, [[rnd.random() for _ in range(8)] for _ in range(8)], 0.32),
             (16, [[rnd.random() for _ in range(16)] for _ in range(16)], 0.18)]

    def at(x, y):
        v = 0.0
        for cells, g, w in grids:
            fx, fy = x * cells / n, y * cells / n
            ix, iy = int(math.floor(fx)), int(math.floor(fy))
            ax, ay = fx - ix, fy - iy
            ax, ay = ax * ax * (3 - 2 * ax), ay * ay * (3 - 2 * ay)
            a0, a1 = g[iy % cells][ix % cells], g[iy % cells][(ix + 1) % cells]
            b0, b1 = g[(iy + 1) % cells][ix % cells], g[(iy + 1) % cells][(ix + 1) % cells]
            v += w * ((a0 + (a1 - a0) * ax) + ((b0 + (b1 - b0) * ax) - (a0 + (a1 - a0) * ax)) * ay)
        return v
    hgt = [[at(x, y) for x in range(n)] for y in range(n)]
    t = pygame.Surface((n, n))
    for y in range(n):
        for x in range(n):
            v = hgt[y][x]
            slope = v - hgt[(y - 1) % n][(x - 1) % n]        # (lumps: lit on their top-left sides)
            k = 0.6 + 0.55 * v + 1.6 * slope + 0.05 * math.sin(y * 0.8 + v * 6)
            k *= 0.94 + 0.12 * rnd.random()
            t.set_at((x, y), tuple(max(0, min(255, int(c * k))) for c in col))
    for _ in range(3):                                      # a few dark cracks
        x, y = rnd.uniform(0, n), rnd.uniform(0, n)
        a = rnd.uniform(0.9, 2.2)
        dark = tuple(int(c * 0.45) for c in col)
        for _ in range(rnd.randint(6, 14)):
            t.set_at((int(x) % n, int(y) % n), dark)
            a += rnd.uniform(-0.5, 0.5)
            x += math.cos(a)
            y += math.sin(a)
    return t


def _earth_face(top, bot, lip):
    """Where the ground drops away: a ragged lip of grass (or sand) over earth in soft layers, with
    pebbles and roots (32 pixels a side; it tiles across)."""
    n = 32
    rnd = random.Random(top[0] * 65536 + top[1] * 256 + top[2] + bot[0])
    lump = [rnd.random() for _ in range(8)]
    t = pygame.Surface((n, n))
    for y in range(n):
        f = y / (n - 1)
        for x in range(n):
            a = x * 8 / n
            i = int(a)
            k = a - i
            k = k * k * (3 - 2 * k)
            v = lump[i % 8] + (lump[(i + 1) % 8] - lump[i % 8]) * k
            base = _mix(top, bot, min(1.0, f * 1.1 + (v - 0.5) * 0.25))
            g = 0.86 + 0.2 * rnd.random() + 0.06 * math.sin(y * 1.3 + v * 5)
            t.set_at((x, y), tuple(max(0, min(255, int(c * g))) for c in base))
    pebble = _mix(bot, (190, 186, 176), 0.5)
    for _ in range(7):
        x, y = rnd.randrange(n), rnd.randrange(6, n)
        pygame.draw.circle(t, pebble, (x, y), 1)
        t.set_at((x, max(0, y - 1)), _mix(pebble, (255, 255, 255), 0.4))
    for _ in range(3):                                     # roots hanging from the lip
        x = rnd.randrange(n)
        for y in range(4, 4 + rnd.randint(4, 10)):
            x += rnd.choice((-1, 0, 0, 1))
            t.set_at((x % n, y), _mix(bot, (40, 28, 18), 0.6))
    for x in range(n):                                     # the lip: ragged, lit, with a dark edge below
        a = x * 8 / n
        i = int(a)
        depth = 3 + int(3 * lump[(i + 3) % 8]) + rnd.randint(0, 1)
        for y in range(depth):
            t.set_at((x, y), tuple(max(0, min(255, int(c * (1.08 - 0.05 * y)))) for c in lip))
        t.set_at((x, depth), tuple(int(c * 0.55) for c in lip))
    return t


def _lum_tile(img, S):
    """A tile's picture as light and shade only: grey, its average made the middle grey (a little softer)."""
    src = img if img.get_size() == (16, 16) else pygame.transform.smoothscale(img, (16, 16))
    g = pygame.transform.grayscale(src)
    a = max(8, pygame.transform.average_color(g)[0])
    m = 0.8 * NEUTRAL / a                       # (out = 20% middle grey + 80% the picture's own shading)
    out = g.copy()
    while m > 1.0:                              # (a dark picture: brighten it first, doubling)
        out.blit(out.copy(), (0, 0), special_flags=ADD)
        m /= 2
    out.fill((int(255 * m),) * 3, special_flags=MULT)
    out.fill((int(NEUTRAL * 0.2),) * 3, special_flags=ADD)
    return pygame.transform.smoothscale(out, (S, S)) if S != 16 else out


def _caustic_frame(P, f, frames):
    """One frame of the bright web sunlight makes through ripples (it tiles, P pixels a side, and the
    frames loop)."""
    n = 24
    tau = f / frames * math.tau
    t = pygame.Surface((n, n))
    sin = math.sin
    for y in range(n):
        v = y / n * math.tau
        for x in range(n):
            u = x / n * math.tau
            a = (sin(2 * u + 1.3 * sin(3 * v + tau)) + sin(2 * v + 1.3 * sin(3 * u + 1.7 - tau))
                 + sin(u + v + 0.9 * sin(u - v + tau)))
            k = 1.0 - abs(a) * 1.5
            c = int(k * k * 255) if k > 0 else 0
            t.set_at((x, y), (c, c, c))
    return pygame.transform.smoothscale(t, (P, P))


class Ground:
    """The ground in first person, with texture. A top-down picture of the floor around Octo is turned
    so that he looks straight up it, then cut into screen rows, each stretched across the view (the way
    old racing games drew their roads).

    Two ways: on flat ground (the seas, the dungeons, the towns) the picture is the floor itself, in
    colour, out to the haze (finer near Octo, coarser far away), and the rays only add what stands up
    or drops away. On the Surface's hills the picture is light and shade only (around a middle grey),
    near Octo, and the rays' floor colours multiply it, so every hillside gets its colour and some
    detail too."""
    S = 16 if HI >= 3 else 8        # texture pixels per tile (the browser uses fewer)
    NEAR = 12.0                     # on the hills, textured out to here (farther, detail is too small)
    LODS = ((1, 12.0), (2, 24.0), (4, 999.0))       # the flat ground: (coarser by, out to how far)
    CH = 16                         # tiles per side of a cached piece of the ground

    def __init__(self):
        self.chunks = {}            # (cx, cy) -> a piece of the ground's texture, most recently used last
        self.lums = {}              # id(tile picture) -> (picture, its light and shade at S)
        self.fades = {}
        self.seen = {}              # changed tiles (a door opened, kelp cut) -> what's painted there now
        self.marks = self._marks()
        self.view = None            # the last view: the turned picture and where Octo is in it
        self.caustic = None
        self.level = None

    def _marks(self):
        """The soft shade at the foot of a wall (one per side and corner) and under kelp and trees."""
        S = self.S
        edges = []
        for side in range(4):           # the wall is to the west, east, north, south
            g = pygame.Surface((S, S))
            g.fill((255, 255, 255))
            for i in range(S):
                f = (i + 0.5) / S
                v = int(255 * (0.56 + 0.44 * (f / 0.5) ** 0.85)) if f < 0.5 else 255
                a, b = ((i, 0), (i, S - 1)) if side == 0 else ((S - 1 - i, 0), (S - 1 - i, S - 1)) if side == 1 \
                    else ((0, i), (S - 1, i)) if side == 2 else ((0, S - 1 - i), (S - 1, S - 1 - i))
                pygame.draw.line(g, (v, v, v), a, b)
            edges.append(g)
        corners = []
        for cx, cy in ((0, 0), (S, 0), (0, S), (S, S)):
            g = pygame.Surface((S, S))
            for y in range(S):
                for x in range(S):
                    f = math.hypot(x + 0.5 - cx, y + 0.5 - cy) / S
                    v = int(255 * (0.62 + 0.38 * (f / 0.5) ** 0.85)) if f < 0.5 else 255
                    g.set_at((x, y), (v, v, v))
            corners.append(g)
        blob = pygame.Surface((S, S))
        for y in range(S):
            for x in range(S):
                f = math.hypot(x + 0.5 - S / 2, y + 0.5 - S / 2) / (S / 2)
                v = int(255 * (0.66 + 0.34 * f ** 1.3)) if f < 1 else 255
                blob.set_at((x, y), (v, v, v))
        return edges, corners, blob

    def lum(self, img):
        e = self.lums.get(id(img))
        if e is None or e[0] is not img:
            if len(self.lums) > 1200:
                self.lums.clear()
            e = self.lums[id(img)] = (img, _lum_tile(img, self.S))
        return e[1]

    def small(self, img, size):
        """A tile's picture at `size` pixels a side (for the flat ground)."""
        key = (id(img), size)
        e = self.lums.get(key)
        if e is None or e[0] is not img:
            if len(self.lums) > 1200:
                self.lums.clear()
            src = img
            if img.get_alpha() is not None:                 # (see-through bits: on the tile's own colour)
                src = pygame.Surface(img.get_size())
                src.fill(pygame.transform.average_color(img)[:3])
                src.blit(img, (0, 0))
            e = self.lums[key] = (img, src if img.get_size() == (size, size) else pygame.transform.smoothscale(src, (size, size)))
        return e[1]

    # ---- the texture, in pieces ------------------------------------------------------------
    def chunk(self, fpv, lv, kx, ky, kind='lum', div=1):
        """A piece of the ground's picture: 'lum' (light and shade) or 'col' (colour, `div` times coarser)."""
        key = (kind, div, kx, ky)
        c = self.chunks.pop(key, None)
        if c is None:
            S = max(1, self.S // div)
            c = pygame.Surface((self.CH * S, self.CH * S))
            c.fill((NEUTRAL,) * 3)
            x0, y0 = kx * self.CH, ky * self.CH
            for ty in range(y0, min(lv.h, y0 + self.CH)):
                for tx in range(x0, min(lv.w, x0 + self.CH)):
                    self._paint(fpv, lv, c, tx, ty, x0, y0, kind, div)
        self.chunks[key] = c
        if len(self.chunks) > 40:
            del self.chunks[next(iter(self.chunks))]
        return c

    def _paint(self, fpv, lv, surf, tx, ty, x0, y0, kind='lum', div=1):
        S = max(1, self.S // div)
        cl = fpv.cell(lv, tx, ty)
        r = pygame.Rect((tx - x0) * S, (ty - y0) * S, S, S)
        img = cl[7]
        if kind == 'col':
            if img is None or div >= 4:
                surf.fill(cl[2], r)                         # (far away, or under a wall: its colour)
                return
            surf.blit(self.small(img, S), r)
            if div > 1:
                return
        elif img is None:
            surf.fill((NEUTRAL,) * 3, r)
            return
        else:
            surf.blit(self.lum(img), r)
            j = ((tx * 73856093) ^ (ty * 19349663)) % 9 - 4         # (each tile a shade lighter or darker)
            if j:
                surf.fill((abs(j) * 3,) * 3, r, ADD if j > 0 else pygame.BLEND_RGB_SUB)
        edges, corners, blob = self.marks
        h = cl[1]
        w, hh = lv.w, lv.h

        def tall(x, y):
            return 0 <= x < w and 0 <= y < hh and fpv.cell(lv, x, y)[1] - h >= 0.45
        west, east, north, south = tall(tx - 1, ty), tall(tx + 1, ty), tall(tx, ty - 1), tall(tx, ty + 1)
        for i, s in enumerate((west, east, north, south)):
            if s:
                surf.blit(edges[i], r, special_flags=MULT)
        for i, (nx, ny, a, b) in enumerate(((tx - 1, ty - 1, west, north), (tx + 1, ty - 1, east, north),
                                            (tx - 1, ty + 1, west, south), (tx + 1, ty + 1, east, south))):
            if not a and not b and tall(nx, ny):
                surf.blit(corners[i], r, special_flags=MULT)
        if cl[4] == DECO:
            surf.blit(blob, r, special_flags=MULT)

    def repaint(self, fpv, lv):
        """Tiles that changed (a door, cut kelp): paint them (and the shade around them) again."""
        CH = self.CH
        for (tx, ty) in list(lv.dirty_tiles):
            ch = lv.tiles[ty][tx]
            if self.seen.get((tx, ty)) == ch:
                continue
            self.seen[(tx, ty)] = ch
            for (kind, div, kx, ky), c in self.chunks.items():
                for y in range(ty - 1, ty + 2):
                    for x in range(tx - 1, tx + 2):
                        if x // CH == kx and y // CH == ky and 0 <= x < lv.w and 0 <= y < lv.h:
                            self._paint(fpv, lv, c, x, y, kx * CH, ky * CH, kind, div)

    def forget(self):
        self.chunks.clear()
        self.seen.clear()

    # ---- drawing ------------------------------------------------------------------------------
    def first_row(self):
        return int(math.ceil(HORIZON - 0.5 + EYE * FOCAL / self.NEAR))

    def draw(self, fpv, surf, lv, cx, cy, yaw, dx, dy, plx, ply):
        """Draw the texture on the screen rows near enough to show it. Returns the first such row."""
        S, CH, F, hz = self.S, self.CH, FOCAL, HORIZON
        y_first = self.first_row()
        if self.level is not lv:
            self.forget()
            self.level = lv
        self.repaint(fpv, lv)
        dn = EYE * F / (PLAY_H - 0.5 - hz)
        xs, ys = [], []
        for d in (dn, self.NEAR + 1):
            for s in (-1.08, 1.08):
                xs.append(cx + d * (dx + s * plx))
                ys.append(cy + d * (dy + s * ply))
        x0, x1 = int(math.floor(min(xs))) - 1, int(math.floor(max(xs))) + 2
        y0, y1 = int(math.floor(min(ys))) - 1, int(math.floor(max(ys))) + 2
        w, h = (x1 - x0) * S, (y1 - y0) * S
        local = pygame.Surface((w, h))
        local.fill((NEUTRAL,) * 3)
        for ky in range(max(0, y0) // CH, (min(lv.h, y1) - 1) // CH + 1):
            for kx in range(max(0, x0) // CH, (min(lv.w, x1) - 1) // CH + 1):
                local.blit(self.chunk(fpv, lv, kx, ky, 'lum'), ((kx * CH - x0) * S, (ky * CH - y0) * S))
        ang = yaw + math.pi / 2                          # (turned so that Octo looks up the picture)
        rot = pygame.transform.rotate(local, math.degrees(ang))
        rw, rh = rot.get_size()
        lx, ly = (cx - x0) * S - w / 2, (cy - y0) * S - h / 2
        ca, sa = math.cos(ang), math.sin(ang)
        ox, oy = lx * ca + ly * sa + rw / 2, -lx * sa + ly * ca + rh / 2
        self.view = (x0, y0, w, h, ang, ox, oy)
        self._octo_local = ((cx - x0) * S, (cy - y0) * S)
        self._rows(surf, rot, ox, oy, S, y_first, 1, 0)
        mul, add = self.fade(y_first)
        surf.blit(mul, (0, y_first), special_flags=MULT)
        surf.blit(add, (0, y_first), special_flags=ADD)
        return y_first

    def draw_colour(self, fpv, surf, lv, cx, cy, yaw, dx, dy, plx, ply, reach, fog):
        """The flat ground in colour, out to the haze. Returns the first screen row drawn."""
        F, hz, CH = FOCAL, HORIZON, self.CH
        if self.level is not lv:
            self.forget()
            self.level = lv
        self.repaint(fpv, lv)
        y_first = max(hz + 1, int(math.ceil(hz - 0.5 + EYE * F / reach)))
        ang = yaw + math.pi / 2
        ca, sa = math.cos(ang), math.sin(ang)
        d_lo = EYE * F / (PLAY_H - 0.5 - hz)
        self.view = None
        for div, d_hi in self.LODS:
            if d_lo >= reach:
                break
            d_hi = min(d_hi, reach)
            S = max(1, self.S // div)
            xs, ys = [], []
            for d in (max(0.0, d_lo - 1), d_hi + 1):
                for s in (-1.08, 1.08):
                    xs.append(cx + d * (dx + s * plx))
                    ys.append(cy + d * (dy + s * ply))
            x0, x1 = int(math.floor(min(xs))) - 1, int(math.floor(max(xs))) + 2
            y0, y1 = int(math.floor(min(ys))) - 1, int(math.floor(max(ys))) + 2
            w, h = (x1 - x0) * S, (y1 - y0) * S
            local = pygame.Surface((w, h))
            local.fill(fog)
            for ky in range(max(0, y0) // CH, (min(lv.h, y1) - 1) // CH + 1):
                for kx in range(max(0, x0) // CH, (min(lv.w, x1) - 1) // CH + 1):
                    local.blit(self.chunk(fpv, lv, kx, ky, 'col', div), ((kx * CH - x0) * S, (ky * CH - y0) * S))
            rot = pygame.transform.rotate(local, math.degrees(ang))
            rw, rh = rot.get_size()
            lx, ly = (cx - x0) * S - w / 2, (cy - y0) * S - h / 2
            ox, oy = lx * ca + ly * sa + rw / 2, -lx * sa + ly * ca + rh / 2
            if div == 1:
                self.view = (x0, y0, w, h, ang, ox, oy)
                self._octo_local = ((cx - x0) * S, (cy - y0) * S)
            ya = max(y_first, int(math.floor(hz - 0.5 + EYE * F / d_hi)) + 1)
            yb = min(PLAY_H, int(math.floor(hz - 0.5 + EYE * F / d_lo)) + 1)
            self._rows(surf, rot, ox, oy, S, ya, 1, 0, None, yb)
            d_lo = d_hi
        mul, add = self.haze(fog, reach, y_first)
        surf.blit(mul, (0, y_first), special_flags=MULT)
        surf.blit(add, (0, y_first), special_flags=ADD)
        return y_first

    def haze(self, fog, reach, y_first):
        """Two pictures that fade the flat ground into the haze, row by row (each row is one distance)."""
        key = (fog, reach, y_first)
        f = self.fades.get(key)
        if f is None:
            if len(self.fades) > 16:
                self.fades.clear()
            hgt = PLAY_H - y_first
            mul, add = pygame.Surface((PLAY_W, hgt)), pygame.Surface((PLAY_W, hgt))
            for i in range(hgt):
                d = EYE * FOCAL / (y_first + i + 0.5 - HORIZON)
                k = min(1.0, d / reach) ** 1.6
                pygame.draw.line(mul, (int(255 * (1 - k)),) * 3, (0, i), (PLAY_W, i))
                pygame.draw.line(add, (int(fog[0] * k), int(fog[1] * k), int(fog[2] * k)), (0, i), (PLAY_W, i))
            f = self.fades[key] = (mul, add)
        return f

    def _rows(self, surf, rot, ox, oy, S, y_first, step, flags, dim=None, y_end=PLAY_H):
        rw, rh = rot.get_size()
        F, hz = FOCAL, HORIZON
        scale, blit, sub = pygame.transform.scale, surf.blit, rot.subsurface
        for y in range(y_first, y_end, step):
            d = EYE * F / (y + step * 0.5 - hz)
            r = int(oy - d * S)
            if r < 0 or r >= rh:
                continue
            hw = d * HALF_TAN * S
            left = ox - hw
            xi = int(math.floor(left))
            wi = int(2 * hw) + 2
            if xi < 0:
                wi += xi
                xi = 0
            if xi + wi > rw:
                wi = rw - xi
            if wi <= 0:
                continue
            px = PLAY_W / (2 * hw)                       # screen pixels per texture pixel on this row
            line = scale(sub((xi, r, wi, 1)), (max(1, int(wi * px + 0.5)), step))
            if dim is not None:
                line.fill(dim(d), special_flags=MULT)
            blit(line, (int((xi - left) * px), y), special_flags=flags)

    def fade(self, y_first):
        """Two pictures to fade the texture to plain middle grey toward NEAR (the detail gets too small)."""
        f = self.fades.get(y_first)
        if f is None:
            hgt = PLAY_H - y_first
            mul, add = pygame.Surface((PLAY_W, hgt)), pygame.Surface((PLAY_W, hgt))
            for i in range(hgt):
                d = EYE * FOCAL / (y_first + i + 0.5 - HORIZON)
                k = min(1.0, max(0.0, (d - self.NEAR * 0.45) / (self.NEAR * 0.55)))
                k = k * k * (3 - 2 * k)
                pygame.draw.line(mul, (int(255 * (1 - k)),) * 3, (0, i), (PLAY_W, i))
                pygame.draw.line(add, (int(NEUTRAL * k),) * 3, (0, i), (PLAY_W, i))
            f = self.fades[y_first] = (mul, add)
        return f

    FRAMES = 8

    def ripples(self, surf, t, y_first):
        """Sunlight rippling over the sea floor: a web of light that shimmers and drifts, laid on the
        ground like its texture (on the near floor only)."""
        if self.view is None:
            return
        Sc = max(2, self.S // 2)                     # (soft light: half the texture's detail is plenty)
        P = 4 * Sc                                   # (the pattern repeats every 4 tiles)
        if self.caustic is None:
            self.caustic = []
        frames = self.caustic
        if len(frames) < self.FRAMES:                # (made one a frame, the first time)
            one = _caustic_frame(P, len(frames), self.FRAMES)
            big = pygame.Surface((P * 4, P * 4))     # (four by four, so it takes few pieces to cover)
            for yy in range(0, P * 4, P):
                for xx in range(0, P * 4, P):
                    big.blit(one, (xx, yy))
            big.fill((96, 140, 150), special_flags=MULT)         # (sea-blue light, not too bright)
            frames.append(big)
        x0, y0, w, h, ang, ox, oy = self.view
        k = Sc / self.S
        w2, h2 = max(1, int(w * k)), max(1, int(h * k))
        local = pygame.Surface((w2, h2))
        pos = t / 5.0
        i = int(pos) % len(frames)
        mix = int((pos - int(pos)) * 255)
        Q = P * 4
        sx = int(x0 * Sc + t * 0.02) % P
        sy = int(y0 * Sc + t * 0.008) % P
        for pic, alpha in ((frames[i], None), (frames[(i + 1) % len(frames)], mix)):
            if alpha is not None:
                if len(frames) < 2 or alpha < 8:
                    break
                pic.set_alpha(alpha)
            for yy in range(-sy, h2, Q):
                for xx in range(-sx, w2, Q):
                    local.blit(pic, (xx, yy))
            pic.set_alpha(None)
        dim = self._dim(Sc)                          # (brightest by Octo, fading out by NEAR)
        local.blit(dim, (int(self._octo_local[0] * k - dim.get_width() / 2),
                         int(self._octo_local[1] * k - dim.get_height() / 2)), special_flags=MULT)
        rot = pygame.transform.rotate(local, math.degrees(ang))
        self._rows(surf, rot, ox * k, oy * k, Sc, max(y_first, self.first_row()), 2 if HI >= 3 else 3, ADD)

    def _dim(self, Sc):
        """A round picture, white in the middle fading to black at NEAR tiles out (to dim the light)."""
        d = getattr(self, '_dims', {}).get(Sc)
        if d is None:
            r = int((self.NEAR + 2) * Sc)           # (out past where the light is drawn: black)
            d = pygame.Surface((2 * r, 2 * r))
            for i in range(28, 0, -1):
                rr = r * i / 28
                v = int(255 * max(0.0, 1 - rr / (self.NEAR * Sc)) ** 0.7)
                pygame.draw.circle(d, (v, v, v), (r, r), int(rr))
            self._dims = getattr(self, '_dims', {})
            self._dims[Sc] = d
        return d


class FirstPerson:
    def __init__(self):
        self.grid = None            # every tile's (char, height, colour, face picture, kind, ...), as last seen
        self.grid_of = None
        self.colours = {}
        self.texs = {}              # the Surface's cliff and rock faces
        self.lit_texs = {}          # (picture, light) -> the picture lit for one side
        self.tex_cols = {}          # (picture, light, haze, level) -> its one-pixel-wide columns
        self.fogged = {}            # (colour, haze, level) -> colour
        self.fog_lists = {}         # (colour, haze) -> its colours at every level, plain and to multiply
        self.pairs = {}             # (so equal colours are one: a run of floor carries on over them)
        self.backs = {}             # look -> the background (sky or water above, haze below)
        self.panos = {}             # look -> the sky all the way round (clouds, the sun)
        self.sprites = {}           # (image id, haze, level) -> hazed image
        self.ncol = (PLAY_W + COLW - 1) // COLW
        self.zbuf = [0.0] * self.ncol
        self.ground = Ground()
        self.specks = None
        self.beams = None
        self.shadow = None
        self.last_t = None
        self.tent_cache = {}

    # ---- what each tile is -----------------------------------------------------------
    def cell(self, lv, tx, ty):
        """[tile char, height, floor colour, face picture, kind, haze, haze colours, ground picture] for
        a tile; kept until the tile changes."""
        ch = lv.tiles[ty][tx]
        if self.grid_of is not lv:
            self.grid, self.grid_of = [None] * (lv.w * lv.h), lv
        i = ty * lv.w + tx
        c = self.grid[i]
        if c is not None and c[0] == ch:
            return c
        tex = lv.tile_image(gfx.TILES, tx, ty)
        land = terrain.height(tx, ty)                   # (hills, valleys and mountains: terrain.py)
        kind = FLOOR
        if ch in 'PQ':
            h = lv._height(tx, ty) * STEP_H             # the pyramid's steps (solid, but low)
            kind = STEP
        elif ch in WALLS:
            if ch == '#' and world.area_at(tx, ty) == 'overworld' and world.world_at(tx, ty) not in CITY_THEMES:
                kind = ROCK                             # natural rock: higher here, lower there
                base = WALL_H + ROCK_VARY * (0.7 * _vnoise(tx, ty, 4.0) + 0.3 * _vnoise(tx, ty, 1.7, 5))
            else:
                kind, base = WALL, WALL_H
            h = max(base, land + 0.75) if land else base        # (the Surface's rock rises into mountains)
        elif ch == 'v':
            h = land - 1.0                              # a pit or a trench: a drop
        elif ch == 'l':
            h = land - 0.12                             # lava, a little below the floor
        else:
            h = land + lv._height(tx, ty) * STEP_H      # (the pyramid's steps; flat ground is 0)
        ground = tex
        if ch in DECOR:
            kind = DECO
            ground = self._floor_image(lv, tx, ty)
        if ch in DECOR or (ch in 'PQH' and h > 0):
            col = tuple(pygame.transform.average_color(self._floor_image(lv, tx, ty)))[:3]
        else:
            col = tuple(pygame.transform.average_color(tex))[:3]
        if ch in 'PQH' or (ch == '=' and h > 0):
            tex = gfx.pyramid_tile('T' if ch == '=' else ch, (True, True, True, True), (False, False))
            col = tuple(pygame.transform.average_color(tex))[:3]
            ground = tex
        if kind in (WALL, ROCK):
            ground = None                               # (never seen from above: walls are taller than Octo)
        if kind == ROCK:
            tex = self._rock_tex(col)                          # natural rock: lumpy, cracked stone
        if terrain.X0 <= tx <= terrain.X1 and terrain.Y0 <= ty <= terrain.Y1:      # (the Surface)
            if ch in WALLS:
                tex = self._rock_tex(terrain.ROCKS.get(lv.themes[ty][tx], terrain.STONE)[0])   # mountains
            else:
                tex = self._cliff_tex(lv.themes[ty][tx], tex)  # (its face, where it stands above its neighbours)
            lit, dark = terrain._lit, terrain._dark            # the light and shade on the hills' slopes
            if lit is not None and dark is not None:
                lc, dc = lit.get_at((tx - terrain.X0, ty - terrain.Y0)), dark.get_at((tx - terrain.X0, ty - terrain.Y0))
                lit_col = [col[k] * dc[k] / 255 + lc[k] for k in range(3)]
                f = (sum(lit_col) + 1) / (sum(col) + 1)        # (how much lighter or darker: in steps,
                f = round(f / 0.07) * 0.07                       #  so neighbours share their colours)
                col = tuple(min(255, int(col[k] * f)) for k in range(3))
        col = self.colours.setdefault(col, col)        # (one shared colour: quick to compare)
        c = self.grid[i] = [ch, h, col, tex, kind, None, None, ground]
        return c

    def _floor_image(self, lv, tx, ty):
        area = 'dungeon' if world.area_at(tx, ty) in ('dungeon', 'trial') else 'overworld'
        themed = gfx.TILES['themes'].get(lv.themes[ty][tx], {}) if area == 'overworld' else {}
        floor = themed.get('.') or gfx.TILES[area].get(world.floor_for(tx, ty)) or gfx.TILES['overworld']['.']
        return floor[0]

    def _floor_colour(self, lv, tx, ty):
        return tuple(pygame.transform.average_color(self._floor_image(lv, tx, ty)))[:3]

    def _cliff_tex(self, theme, floor):
        """The face of the ground where it drops away: grass (or sand) on the lip, earth or rock below."""
        lip = tuple(pygame.transform.average_color(floor)[:3])
        key = ('cliff', theme, lip)
        t = self.texs.get(key)
        if t is None:
            top, bot = terrain.CLIFF.get(theme, terrain.EARTH)
            t = self.texs[key] = _earth_face(top, bot, lip)
        return t

    def _rock_tex(self, col):
        key = ('rock', col[0] // 8, col[1] // 8, col[2] // 8)
        t = self.texs.get(key)
        if t is None:
            t = self.texs[key] = _rock_face(tuple(min(255, int(c * 1.12)) for c in col))
        return t

    def fog_col(self, col, fog, level):
        key = (col, fog, level)
        c = self.fogged.get(key)
        if c is None:
            if len(self.fogged) > 6000:
                self.fogged.clear()
            c = self.fogged[key] = _mix(col, fog, FOGK[level])
        return c

    def fog_list(self, c, fog):
        """A tile's floor colour at every step out into the haze: (plain, to multiply the texture by),
        and the same for its shaded side (a hillside). Kept in the tile's own entry."""
        col = c[2]
        key = (col, fog)
        fl = self.fog_lists.get(key)
        if fl is None:
            if len(self.fog_lists) > 4000:
                self.fog_lists.clear()
                self.pairs.clear()
            out = []
            pairs = self.pairs
            for base in (col, _shade(col)):
                lst = []
                for lv_ in range(FOG_LEVELS + 1):
                    p = _mix(base, fog, FOGK[lv_])
                    if lv_ >= FOG_LEVELS // 2:          # (far off, colours this close are one: fewer, longer runs)
                        q = 6 if lv_ < FOG_LEVELS * 3 // 4 else 10
                        p = (p[0] // q * q, p[1] // q * q, p[2] // q * q)
                    pair = (p, (min(255, int(p[0] * BOOST)), min(255, int(p[1] * BOOST)), min(255, int(p[2] * BOOST))))
                    lst.append(pairs.setdefault(pair, pair))
                out.append(lst)
            fl = self.fog_lists[key] = out
        c[5], c[6] = fog, fl
        return fl

    def columns(self, tex, light, fog, level, reps=1):
        """A face's picture (repeated `reps` times, one above another, for a tall face) cut into
        one-pixel columns: lit for its side and a little darker toward its foot, and faded into the
        haze for its distance."""
        key = (id(tex), light, fog, level, reps)
        cols = self.tex_cols.get(key)
        if cols is None:
            if len(self.tex_cols) > 4000:
                self.tex_cols.clear()
            t = self._lit_tex(tex, light, reps).copy()
            k = FOGK[level]
            s = int(255 * (1 - k))
            t.fill((s, s, s), special_flags=MULT)
            t.fill((int(fog[0] * k), int(fog[1] * k), int(fog[2] * k)), special_flags=ADD)
            w, h = t.get_size()
            cols = self.tex_cols[key] = [t.subsurface((x, 0, 1, h)).copy() for x in range(w)]
        return cols

    def _lit_tex(self, tex, light, reps):
        key = (id(tex), light, reps)
        e = self.lit_texs.get(key)
        if e is None or e[0] is not tex:
            if len(self.lit_texs) > 600:
                self.lit_texs.clear()
            w, h0 = tex.get_size()
            h = h0 * reps
            t = pygame.Surface((w, h))
            for r in range(reps):
                t.blit(tex, (0, r * h0))
            for y in range(h):
                v = int(255 * light * (1.0 - 0.24 * (y / max(1, h - 1)) ** 1.5))
                t.fill((v, v, v), (0, y, w, 1), MULT)
            e = self.lit_texs[key] = (tex, t)
        return e[1]

    # ---- the look of where Octo is ---------------------------------------------------
    def look(self, game):
        """(kind, top colour, horizon colour, haze, how far, light on faces) for where Octo is."""
        area = game.area
        p = game.player
        tx, ty = p.rect.centerx // TILE, p.rect.centery // TILE
        dark = (game.region in world.DARK_REGIONS and area == 'overworld' and not game.trial) or \
            (game.trial and world.TRIALS[game.trial['name']].get('dark'))
        if dark:
            top, hor, fog, reach, faces = LOOKS['dark']
            return ('dark', top, hor, fog, reach + p.stat('light', 0) / TILE * 0.5, faces)
        if area in ('dungeon', 'trial', 'temple') or world.area_at(tx, ty) in ('dungeon', 'trial'):
            return ('dungeon',) + LOOKS['dungeon']
        w = world.world_at(tx, ty)
        if w == 'land' or world.theme_at(tx, ty) in world.DRY_WORLDS:
            return ('land',) + LOOKS['land']
        if w == 'sky':
            return ('sky',) + LOOKS['sky']
        if w == 'under':
            return ('under',) + LOOKS['under']
        return ('sea',) + LOOKS['sea']

    def background(self, top, hor, fog, floor):
        key = (top, hor, fog, floor)
        bg = self.backs.get(key)
        if bg is None:
            if len(self.backs) > 24:
                self.backs.clear()
            bg = self.backs[key] = pygame.Surface((PLAY_W, PLAY_H))
            for y in range(PLAY_H):
                if y < HORIZON:
                    c = _mix(top, hor, (y / HORIZON) ** 1.6)
                else:
                    c = _mix(fog, floor, min(1.0, ((y - HORIZON) / (PLAY_H - HORIZON)) ** 0.9))
                pygame.draw.line(bg, c, (0, y), (PLAY_W, y))
        return bg

    PANO_W = int(round(math.tau / FOV * PLAY_W))       # the sky all the way round, in screen pixels

    def panorama(self, kind, top, hor):
        """The sky all the way round, above the horizon: clouds and the sun on land and in the sky, the
        bright rippled surface of the water (and the sun's glow through it) in the sea."""
        if kind not in ('land', 'sky', 'sea'):
            return None
        pano = self.panos.get(kind)
        if pano is not None:
            return pano
        W, H = self.PANO_W, HORIZON
        sky = pygame.Surface((W + PLAY_W, H))
        for y in range(H):
            pygame.draw.line(sky, _mix(top, hor, (y / H) ** 1.6), (0, y), (W + PLAY_W, y))
        rnd = random.Random(11)
        sunx = int(SUN / math.tau * W)
        glow = pygame.Surface((W + PLAY_W, H))
        if kind == 'sea':
            # the surface far above, lit: long bright ripples, brightest toward the sun
            for i in range(90):
                y = int(H * rnd.random() ** 2.2 * 0.55)
                x = rnd.randrange(W)
                ln = rnd.randint(30, 120) * (1 - y / H)
                a = math.cos((x - sunx) / W * math.tau) * 0.5 + 0.5
                v = int((18 + 26 * a) * (1 - y / (H * 0.6)))
                if v > 0:
                    pygame.draw.ellipse(glow, (v // 2, v, v), (x, y, int(ln), max(2, int(5 * (1 - y / H)))))
            self._sun_glow(glow, sunx, int(H * 0.05), 70, (60, 90, 80))
        else:
            # clouds: soft puffs, smaller and flatter toward the horizon
            clouds = pygame.Surface((W + PLAY_W, H), pygame.SRCALPHA)
            for i in range(34):
                f = rnd.random() ** 1.4                       # (0: high up, 1: down by the horizon)
                y = int(H * (0.12 + 0.72 * f))
                x = rnd.randrange(W)
                size = (1.15 - f * 0.75) * rnd.uniform(16, 34)
                for k in range(rnd.randint(4, 8)):
                    w = size * rnd.uniform(0.8, 1.6)
                    hgt = w * rnd.uniform(0.35, 0.55) * (1 - f * 0.4)
                    px = x + rnd.uniform(-size, size) * 1.2
                    py = y + rnd.uniform(-hgt, hgt) * 0.35
                    a = int(rnd.uniform(90, 170) * (1 - f * 0.4))
                    for dx in (0, W):                        # (and again, past the end, to wrap round)
                        pygame.draw.ellipse(clouds, (255, 255, 255, a), (px + dx - w / 2, py - hgt / 2, w, hgt))
                    pygame.draw.ellipse(clouds, (255, 255, 255, a), (px - W - w / 2, py - hgt / 2, w, hgt))
            small = pygame.transform.smoothscale(clouds, ((W + PLAY_W) // 3, max(1, H // 3)))
            clouds = pygame.transform.smoothscale(small, (W + PLAY_W, H))
            self._sun_glow(glow, sunx, int(H * 0.3), 46, (80, 70, 40))
            sky.blit(clouds, (0, 0))
        sky.blit(glow, (0, 0), special_flags=ADD)
        if kind != 'sea':
            for dx in (0, W):
                pygame.draw.circle(sky, (255, 252, 226), (sunx + dx, int(H * 0.3)), 6)
        sky.blit(sky.subsurface((0, 0, PLAY_W, H)).copy(), (W, 0))   # (the start again at the end, to wrap round)
        self.panos[kind] = sky
        return sky

    def _sun_glow(self, surf, x, y, r, col):
        for dx in (0, self.PANO_W):
            for i in range(12, 0, -1):
                k = (1 - i / 12) ** 2
                pygame.draw.circle(surf, (int(col[0] * k), int(col[1] * k), int(col[2] * k)), (x + dx, y), int(r * i / 12))

    # ---- drawing -----------------------------------------------------------------------
    def draw(self, game, surf):
        lv, p = game.level, game.player
        yaw = game.fp_yaw
        if self.last_t is None or abs(game.t - self.last_t) > 2:
            self.ground.forget()                        # (back in first person: tiles may have changed)
        self.last_t = game.t
        cx, cy = p.rect.centerx / TILE, (p.rect.bottom - 3) / TILE
        kind, top, hor, fog, reach, faces = self.look(game)
        tx0, ty0 = int(cx), int(cy)
        here = self.cell(lv, tx0, ty0)
        floor_col = here[2] if here[1] <= 0 else self._floor_colour(lv, tx0, ty0)
        surf.blit(self.background(top, hor, fog, floor_col), (0, 0))
        pano = self.panorama(kind, top, hor)
        if pano is not None:
            drift = game.t * 0.04 if kind != 'sea' else 0
            x = int(((yaw - FOV / 2) % math.tau) / math.tau * self.PANO_W + drift) % self.PANO_W
            surf.blit(pano, (0, 0), (x, 0, PLAY_W, HORIZON))
        eye = EYE + (here[1] if here[0] not in WALLS else terrain.height(tx0, ty0))
        dx, dy = math.cos(yaw), math.sin(yaw)
        plx, ply = -dy * HALF_TAN, dx * HALF_TAN
        surface = terrain.X0 - reach <= cx <= terrain.X1 + reach and terrain.Y0 - reach <= cy <= terrain.Y1 + reach
        if surface:                                     # (the hills: light and shade, tinted by the rays)
            y_tex = self.ground.draw(self, surf, lv, cx, cy, yaw, dx, dy, plx, ply)
            ref = None
        else:                                           # (flat ground: the floor itself, in colour)
            y_tex = self.ground.draw_colour(self, surf, lv, cx, cy, yaw, dx, dy, plx, ply, reach, fog)
            ref = eye - EYE
        decor = {}
        self._cast_all(lv, surf, cx, cy, dx, dy, plx, ply, eye, faces, fog, reach, decor, y_tex,
                       99.0 if surface else HMAX, ref)
        if kind == 'sea':
            self.ground.ripples(surf, game.t, y_tex)
        things = self._gather(game, cx, cy, dx, dy, plx, ply, eye, reach, decor)
        self._draw_sprites(surf, things, fog, reach, eye)
        if kind == 'sea':
            self._rays(surf, yaw, game.t)
        if kind in SPECKS:
            self._specks(surf, game, cx, cy, dx, dy, plx, ply, eye, SPECKS[kind], fog)
        self._draw_tentacles(game, surf)

    def _cast_all(self, lv, surf, cx, cy, dx, dy, plx, ply, eye, faces, fog, reach, decor, y_tex, hmax, ref=None):
        """The rays. With `ref` (the height of the flat ground Octo is on), the floor at that height is
        already drawn (Ground.draw_colour): the rays draw only what stands up from it or drops away."""
        ncol, colw = self.ncol, COLW
        W, H = lv.w, lv.h
        F = FOCAL
        hz = HORIZON
        zbuf = self.zbuf
        cell = self.cell
        cell(lv, int(cx), int(cy))
        grid = self.grid
        for (tx, ty) in lv.dirty_tiles:                 # (tiles that changed: look at them again)
            e = grid[ty * W + tx]
            if e is not None and e[0] != lv.tiles[ty][tx]:
                grid[ty * W + tx] = None
        fill = surf.fill
        blit = surf.blit
        scale = pygame.transform.scale
        columns = self.columns
        fog_list = self.fog_list
        levels = FOG_LEVELS
        inv_reach = levels / reach
        above = hmax - eye if hmax > eye else 0.0       # (how far anything farther could rise over the eye)
        noise = ROUGH_NOISE
        floor_ = math.floor

        flat = ref is not None
        lo_ref, hi_ref = (ref - 0.15, ref + 0.15) if flat else (9e9, -9e9)

        def paint(fc, x, top, bot):                     # a run of floor: plain colour, or tinting the texture
            if flat or bot <= y_tex:
                fill(fc[0], (x, top, colw, bot - top))
            elif top >= y_tex:
                fill(fc[1], (x, top, colw, bot - top), MULT)
            else:
                fill(fc[0], (x, top, colw, y_tex - top))
                fill(fc[1], (x, y_tex, colw, bot - y_tex), MULT)

        for c in range(ncol):
            camx = 2 * (c + 0.5) / ncol - 1
            rx, ry = dx + plx * camx, dy + ply * camx
            mx, my = int(cx), int(cy)
            ddx = abs(1 / rx) if rx else 1e30
            ddy = abs(1 / ry) if ry else 1e30
            if rx < 0:
                stx, sdx = -1, (cx - mx) * ddx
            else:
                stx, sdx = 1, (mx + 1 - cx) * ddx
            if ry < 0:
                sty, sdy = -1, (cy - my) * ddy
            else:
                sty, sdy = 1, (my + 1 - cy) * ddy
            x = c * colw
            ybuf = PLAY_H
            cur = cell(lv, mx, my)
            h_cur = cur[1]
            if cur[0] in WALLS:
                h_cur = eye - EYE                   # (squeezed into a wall: look out of it)
            on_ref = lo_ref < h_cur < hi_ref and (cur[4] <= STEP or cur[0] in WALLS)
            zwall = reach
            run, run_bot = None, ybuf
            run_lvl = -1                            # the haze step the floor run was drawn at (-1: none)
            while True:
                if sdx < sdy:
                    d = sdx
                    sdx += ddx
                    mx += stx
                    side = 0
                else:
                    d = sdy
                    sdy += ddy
                    my += sty
                    side = 1
                if d < reach and 0 <= mx < W and 0 <= my < H:
                    nxt = grid[my * W + mx]
                    if nxt is None:
                        nxt = cell(lv, mx, my)
                    if on_ref and lo_ref < nxt[1] < hi_ref and nxt[4] <= STEP:
                        # the flat ground carries on (already drawn): nothing to do
                        if nxt[4] == DECO and (mx, my) not in decor:
                            decor[(mx, my)] = d
                        cur = nxt
                        continue
                    lvl = int(d * inv_reach)
                    if nxt[2] is cur[2] and nxt[1] == h_cur and (lvl == run_lvl or h_cur >= eye):
                        # the same floor carries on, in the same haze: nothing new to draw yet
                        if nxt[4] == DECO and (mx, my) not in decor:
                            decor[(mx, my)] = d
                        cur = nxt
                        continue
                    last = False
                else:
                    nxt = None
                    last = True
                    if d > reach:
                        d = reach
                    lvl = int(d * inv_reach)
                if d < 0.05:
                    d = 0.05
                fd = F / d
                # the floor of the tile we're leaving, out to here
                y = int(hz + (eye - h_cur) * fd)
                if on_ref:                          # (flat ground, already drawn: just what it hides)
                    if y < ybuf:
                        if run is not None and run_bot > ybuf:
                            paint(run, x, ybuf, run_bot)
                        run = None
                        ybuf = y if y > 0 else 0
                    run_lvl = -1
                elif y < ybuf:
                    if lvl > levels:
                        lvl = levels
                    fl = cur[6] if cur[5] is fog else fog_list(cur, fog)
                    fc = fl[0][lvl]
                    if fc is not run:
                        if run is not None and run_bot > ybuf:
                            paint(run, x, ybuf, run_bot)
                        run, run_bot = fc, ybuf
                    run_lvl = lvl
                    ybuf = y if y > 0 else 0
                else:
                    run_lvl = -1
                if last:
                    break
                h_next = nxt[1]
                kind = nxt[4]
                if kind == DECO and (mx, my) not in decor:
                    decor[(mx, my)] = d
                if h_next > h_cur:                  # a wall, or a step up: its face, from its picture
                    if lvl > levels:
                        lvl = levels
                    rise = h_next - h_cur
                    u = cy + d * ry if side == 0 else cx + d * rx
                    top_h = h_next
                    if kind == ROCK and rise > 0.6:         # (natural rock: a rough top)
                        nu = u * 5.0 + (mx * 11.3 if side == 0 else my * 7.7)
                        ni = int(floor_(nu))
                        n0 = noise[ni & 255]
                        top_h += ROUGH * (n0 + (noise[(ni + 1) & 255] - n0) * (nu - ni))
                    yt = int(hz + (eye - top_h) * fd)
                    if yt < ybuf and rise < 0.45 and kind < WALL:
                        fl = nxt[6] if nxt[5] is fog else fog_list(nxt, fog)
                        fc = fl[1][lvl]                     # (a hillside: no cliff here)
                        if fc is not run:
                            if run is not None and run_bot > ybuf:
                                paint(run, x, ybuf, run_bot)
                            run, run_bot = fc, ybuf
                        run_lvl = -1
                        ybuf = yt if yt > 0 else 0
                    elif yt < ybuf:
                        if run is not None and run_bot > ybuf:
                            paint(run, x, ybuf, run_bot)
                        run = None
                        run_lvl = -1
                        face = (0 if stx > 0 else 1) if side == 0 else (2 if sty > 0 else 3)
                        reps = int(rise / 1.2 + 0.5) or 1           # (tall faces: the picture repeats)
                        cols = columns(nxt[3], faces[face], fog, lvl, reps)
                        n = len(cols)
                        tc = cols[min(n - 1, int((u - floor_(u)) * n))]
                        th = tc.get_height()
                        yb = hz + (eye - h_cur) * fd
                        fh = yb - yt if yb - yt > 1 else 1.0
                        top = yt if yt > 0 else 0
                        bot = yb if yb < ybuf else ybuf
                        a = int((top - yt) / fh * th)
                        b = min(th, int(math.ceil((bot - yt) / fh * th)))
                        if b > a:
                            part = tc if (a == 0 and b == th) else tc.subsurface((0, a, 1, b - a))
                            sy0 = int(yt + a * fh / th)
                            hgt = int((b - a) * fh / th) + 1
                            vis = ybuf - sy0
                            if vis > 0:
                                blit(scale(part, (colw, hgt)), (x, sy0), (0, 0, colw, vis if vis < hgt else hgt))
                        if kind == ROCK and h_next >= SNOW_H:       # snow on the peaks
                            sy1 = min(ybuf, int(yt + fh * 0.3))
                            if sy1 > top:
                                fill(self.fog_col((236, 242, 250), fog, lvl), (x, top, colw, sy1 - top))
                        ybuf = top
                        if top_h > eye and zwall == reach:
                            zwall = d
                        if ybuf <= 0 or (above and ybuf <= hz - above * fd):
                            break                       # (nothing farther can show over this)
                cur = nxt
                h_cur = h_next
                on_ref = lo_ref < h_cur < hi_ref and kind <= STEP
            if run is not None and run_bot > ybuf:
                paint(run, x, ybuf, run_bot)
            if ybuf > y_tex and not flat:               # (texture nothing stood on: the haze)
                fill(fog, (x, y_tex, colw, ybuf - y_tex))
            zbuf[c] = zwall

    # ---- things standing up --------------------------------------------------------------
    def _project(self, wx, wy, cx, cy, dx, dy, plx, ply):
        """World (tile units) -> (screen x, depth), or None if behind Octo."""
        rx, ry = wx - cx, wy - cy
        inv = 1.0 / (plx * dy - dx * ply)
        tx = inv * (dy * rx - dx * ry)
        tz = inv * (-ply * rx + plx * ry)
        if tz < 0.25:
            return None
        return PLAY_W / 2 * (1 + tx / tz), tz

    def _gather(self, game, cx, cy, dx, dy, plx, ply, eye, reach, decor):
        """Everything that stands up as a picture: (depth, screen x, image, height in tiles, lift, kind,
        foot x, foot y, ground height)."""
        out = []
        proj = self._project
        lv = game.level
        # kelp, coral, trees, statues the rays passed over (the nearest few dozen)
        for (tx, ty), d in sorted(decor.items(), key=lambda kv: kv[1])[:DECOR_MAX]:
            st = blocks3d.style(lv, tx, ty, lv.tiles[ty][tx], world.area_at)
            pic = blocks3d.picture(st, game.t, tx, ty) if st and st[0] != 'geyser' else None
            if pic is None:
                img = lv.tile_image(gfx.TILES, tx, ty)
                pr = proj(tx + 0.5, ty + 0.6, cx, cy, dx, dy, plx, ply)
                if pr:
                    out.append((pr[1], pr[0], img, 1.0, 0.0, 'pic', 0.5, 1.0, 0.0))
                continue
            img, (ox, oy) = pic
            # the picture's foot (the middle of the tile's ground) in its own pixels
            pr = proj(tx + 0.5, ty + blocks3d.GROUND / TILE, cx, cy, dx, dy, plx, ply)
            if pr:
                g = terrain.height(tx, ty)
                out.append((pr[1], pr[0], img, img.get_height() / HI / TILE, g, 'pic',
                            (TILE * HI / 2 - ox) / img.get_width(), (blocks3d.GROUND * HI - oy) / img.get_height(), g))
        # creatures, folk, treasure, Pebble
        ents = [e for e in game.enemies if e.active and not e.dead]
        ents += [n for n in game.npcs if not getattr(n, 'dead', False)]
        ents += [it for it in game.pickups if not it.dead]
        sn = getattr(game, 'snail', None)
        if sn is not None:
            ents.append(sn)
        near = []
        px, py = game.player.x, game.player.y
        lim = reach * TILE + 48
        for e in ents:
            ex, ey = getattr(e, 'x', None), getattr(e, 'y', None)
            if isinstance(ex, (int, float)) and isinstance(ey, (int, float)) and \
                    (abs(ex - px) > lim or abs(ey - py) > lim):
                continue
            r = e.rect
            pr = proj(r.centerx / TILE, r.bottom / TILE, cx, cy, dx, dy, plx, ply)
            if pr and pr[1] < reach and -PLAY_W * 0.5 < pr[0] < PLAY_W * 1.5:
                near.append((pr[1], pr[0], e))
        near.sort(key=lambda n: n[0])
        for depth, sx, e in near[:40]:
            pic = self.sprite_of(e)
            if pic is None:
                continue
            img, fx, fy = pic
            k = 0.6 if hasattr(e, '_img') else 1.0          # (treasure is small)
            if k < 1 and depth < 0.9:
                continue
            g = terrain.height(e.rect.centerx // TILE, (e.rect.bottom - 1) // TILE)
            lift = (getattr(e, 'z', 0) or 0) / TILE if isinstance(getattr(e, 'z', 0), (int, float)) else 0.0
            out.append((depth, sx, img, img.get_height() / TILE * k, lift + g, 'ent', fx, fy, g))
        # the big 3D things: the shop, the Fusion Machine, buildings, statues
        for prop in props3d.PROPS:
            if prop.key == 'pyramid' or prop.kind == 'portal' or prop.key.startswith('mountain'):
                continue                                    # (the pyramid and the mountains are the ground itself)
            pj = proj((prop.x + prop.w / 2) / TILE, (prop.y + prop.h) / TILE, cx, cy, dx, dy, plx, ply)
            if not pj or pj[1] > reach or not (-PLAY_W < pj[0] < PLAY_W * 2):
                continue
            try:
                img, (ax, ay) = props3d.image(prop.key, prop.builder)
            except Exception:
                continue
            iw, ih = img.get_size()
            out.append((pj[1], pj[0], img, ih / HI / TILE, 0.0, 'pic',
                        (ax + prop.w / 2 * HI) / iw, (ay + prop.h * HI) / ih, 0.0))
        # shots and sparks: glowing blobs
        for s in game.shots:
            r = getattr(s, 'rect', None)
            if isinstance(r, pygame.Rect):
                x, y, w = r.centerx, r.centery, max(r.w, r.h)
            elif getattr(s, 'x', None) is not None and getattr(s, 'y', None) is not None:
                x, y, w = s.x, s.y, 10
            else:
                continue
            pj = proj(x / TILE, y / TILE, cx, cy, dx, dy, plx, ply)
            if pj and pj[1] < reach:
                col = getattr(s, 'col', None) or (255, 240, 200)
                if not (isinstance(col, tuple) and len(col) >= 3):
                    col = (255, 240, 200)
                out.append((pj[1], pj[0], tuple(col[:3]), max(0.25, w / TILE), 0.35, 'glow'))
        return out

    def sprite_of(self, obj):
        """(picture, x and y of its foot as fractions of the picture) for a creature, person or pickup."""
        for name in ('image', '_img'):
            f = getattr(obj, name, None)
            if f is not None:
                try:
                    img = f()
                except Exception:
                    img = None
                if img is not None:
                    return img, 0.5, 1.0
        draw = getattr(obj, 'draw', None)
        if draw is None:
            return None
        r = obj.rect
        pad = 24
        tmp = pygame.Surface((r.w + pad * 2, r.h + pad * 2), pygame.SRCALPHA)
        try:
            draw(tmp, pad - r.x, pad - r.y)
        except Exception:
            return None
        box = tmp.get_bounding_rect()
        if box.w == 0 or box.h == 0:
            return None
        foot_x, foot_y = pad + r.w / 2 - box.x, pad + r.h - box.y
        return tmp.subsurface(box), foot_x / box.w, max(0.0, min(1.0, foot_y / box.h))

    def _shadow_pic(self):
        """A soft round shadow (grey, to multiply the ground by)."""
        if self.shadow is None:
            w, h = 48, 24
            s = pygame.Surface((w, h))
            for y in range(h):
                for x in range(w):
                    f = math.hypot((x + 0.5 - w / 2) / (w / 2), (y + 0.5 - h / 2) / (h / 2))
                    v = int(255 - 105 * max(0.0, 1 - f) ** 1.2) if f < 1 else 255
                    s.set_at((x, y), (v, v, v))
            self.shadow = s
        return self.shadow

    def _draw_sprites(self, surf, things, fog, reach, eye=EYE):
        F, hz = FOCAL, HORIZON
        ncol, colw = self.ncol, COLW
        zbuf = self.zbuf
        for t in sorted(things, key=lambda t: -t[0]):
            depth, sx, img, hgt, lift, kind = t[:6]
            ph = hgt * F / depth                              # height on screen
            yb = hz + (eye - lift) * F / depth                # its foot
            if kind == 'glow':
                r = max(1, int(ph * 0.5))
                c0 = int(sx) // colw
                if 0 <= c0 < ncol and zbuf[c0] > depth:
                    lvl = min(FOG_LEVELS, int(depth / reach * FOG_LEVELS))
                    col = self.fog_col(img, fog, lvl)
                    pygame.draw.circle(surf, col, (int(sx), int(yb - ph * 0.5)), r)
                    if r > 2:
                        pygame.draw.circle(surf, (255, 255, 255), (int(sx), int(yb - ph * 0.5)), max(1, r // 2))
                continue
            if ph < 2 or depth < 0.5 or ph > PLAY_H * 2.5:
                continue
            lvl = min(FOG_LEVELS, int(depth / reach * FOG_LEVELS))
            if kind == 'ent' and lvl < FOG_LEVELS * 0.7:     # a soft shadow on the ground under it
                c0 = int(sx) // colw
                if 0 <= c0 < ncol and zbuf[c0] > depth:
                    gy = hz + (eye - t[8]) * F / depth
                    sw = min(PLAY_W * 2.0, 0.85 * F / depth)
                    sh = min(PLAY_H * 1.0, max(2.0, 0.85 * (eye - t[8]) * F / (depth * depth)))
                    if sw >= 3 and gy - sh / 2 < PLAY_H:
                        shp = pygame.transform.scale(self._shadow_pic(), (int(sw), int(sh)))
                        surf.blit(shp, (int(sx - sw / 2), int(gy - sh / 2)), special_flags=MULT)
            iw, ih = img.get_size()
            pw = max(1, int(iw * ph / ih))
            fx, fy = t[6], t[7]
            x0 = sx - fx * pw
            y0 = yb - fy * ph
            if x0 > PLAY_W or x0 + pw < 0:
                continue
            # which columns can see it (not hidden behind a wall in that column)
            c0, c1 = max(0, int(x0) // colw), min(ncol - 1, int(x0 + pw) // colw)
            runs, start = [], None
            for c in range(c0, c1 + 1):
                if zbuf[c] > depth:
                    if start is None:
                        start = c
                elif start is not None:
                    runs.append((start, c - 1))
                    start = None
            if start is not None:
                runs.append((start, c1))
            if not runs:
                continue
            pic = self._fogged(img, fog, lvl)
            big = pygame.transform.scale(pic, (pw, max(1, int(ph))))
            for a, b in runs:
                left = max(0, a * colw - int(x0))
                right = min(pw, (b + 1) * colw - int(x0))
                if right > left:
                    surf.blit(big, (int(x0) + left, int(y0)), (left, 0, right - left, big.get_height()))

    def _fogged(self, img, fog, lvl):
        if lvl <= 1:
            return img
        key = (id(img), fog, lvl)
        pic = self.sprites.get(key)
        if pic is None:
            if len(self.sprites) > 1500:
                self.sprites.clear()
            k = FOGK[lvl]
            pic = img.copy()
            s = int(255 * (1 - k))
            pic.fill((s, s, s, 255), special_flags=pygame.BLEND_RGBA_MULT)
            pic.fill((int(fog[0] * k), int(fog[1] * k), int(fog[2] * k), 0), special_flags=pygame.BLEND_RGBA_ADD)
            self.sprites[key] = pic
        return pic

    # ---- light in the water ----------------------------------------------------------------
    def _rays(self, surf, yaw, t):
        """Sunlight slanting down through the water: soft beams, fixed in their directions (so they
        swing past as Octo turns), slowly swaying and brightening and fading."""
        if self.beams is None:
            rnd = random.Random(5)
            pics = []
            for wtop, wbot in ((10, 34), (16, 52), (6, 22)):
                n = 6
                levels = []
                base = self._beam(wtop, wbot)
                for i in range(1, n + 1):
                    b = base.copy()
                    v = int(255 * i / n)
                    b.fill((v, v, v), special_flags=MULT)
                    levels.append(b)
                pics.append(levels)
            beams = []
            for i in range(14):
                a = SUN + rnd.uniform(-1.0, 1.0) * math.pi * (0.35 if i < 8 else 1.0)
                beams.append((a % math.tau, rnd.randrange(3), rnd.uniform(0, math.tau), rnd.uniform(0.5, 1.0)))
            self.beams = (pics, beams)
        pics, beams = self.beams
        half = FOV / 2 + 0.25
        for a, kind, ph, strength in beams:
            rel = (a - yaw + math.pi) % math.tau - math.pi
            if abs(rel) > half:
                continue
            sx = PLAY_W / 2 * (1 + math.tan(rel) / HALF_TAN) + math.sin(t * 0.011 + ph) * 6
            k = strength * (0.55 + 0.45 * math.sin(t * 0.017 + ph * 1.7))
            levels = pics[kind]
            img = levels[max(0, min(len(levels) - 1, int(k * len(levels))))]
            surf.blit(img, (int(sx - img.get_width() / 2), 0), special_flags=ADD)

    def _beam(self, wtop, wbot):
        """One beam of light: narrow at the top, wider and fading out lower down, leaning a little."""
        lw, lh = 24, 44
        small = pygame.Surface((lw, lh))
        lean = 0.18
        for y in range(lh):
            f = y / (lh - 1)
            half = (wtop + (wbot - wtop) * f) / (2 * (wbot + 8)) * lw
            mid = lw / 2 + (f - 0.5) * lean * lw
            fade = (1 - f) ** 1.4 * min(1.0, f * 6 + 0.25)
            for x in range(lw):
                across = abs(x + 0.5 - mid) / max(0.5, half)
                if across < 1:
                    v = fade * math.cos(across * math.pi / 2) ** 2
                    small.set_at((x, y), (int(38 * v), int(62 * v), int(66 * v)))
        return pygame.transform.smoothscale(small, (wbot + 8, int(PLAY_H * 0.9)))

    def _specks(self, surf, game, cx, cy, dx, dy, plx, ply, eye, col, fog):
        """Little specks drifting in the water (dust, in the dungeons): they stay where they are as
        Octo swims past, so they show how he moves."""
        n = 46 if HI >= 3 else 32
        rnd = random
        if self.specks is None or len(self.specks) != n:
            self.specks = [[0.0, 0.0, -9.0, 0.0, 0.0] for _ in range(n)]
        F, hz = FOCAL, HORIZON
        proj = self._project
        zbuf, colw = self.zbuf, COLW
        far = 9.0
        for s in self.specks:
            s[0] += s[3]
            s[2] -= s[4]
            pr = proj(s[0], s[1], cx, cy, dx, dy, plx, ply)
            if pr is None or pr[1] > far or not (0 <= pr[0] < PLAY_W) or s[2] < eye - 2.4:
                d = rnd.uniform(0.8, far)                 # a new one, somewhere in view
                camx = rnd.uniform(-1, 1)
                s[0] = cx + d * (dx + camx * plx)
                s[1] = cy + d * (dy + camx * ply)
                s[2] = eye + rnd.uniform(-1.8, 1.9)
                s[3] = rnd.uniform(-0.004, 0.004)
                s[4] = rnd.uniform(0.0005, 0.003)
                continue
            sx, depth = pr
            y = hz + (eye - s[2]) * F / depth
            if not 0 <= y < PLAY_H or zbuf[int(sx) // colw] <= depth:
                continue
            lvl = min(FOG_LEVELS, int(depth / far * FOG_LEVELS * 0.8))
            size = 2 if depth < 2.5 else 1
            surf.fill(self.fog_col(col, fog, lvl), (int(sx), int(y), size, size))

    # ---- Octo's own tentacles ------------------------------------------------------------
    def _draw_tentacles(self, game, surf):
        p = game.player
        t = game.t
        moving = getattr(p, 'moving', False)
        bob = math.sin(p.walk_t * 0.32) * 4 if moving else math.sin(t * 0.05) * 1.5
        if p.attack_t:
            self._tentacles(surf, p, bob, t)
            return
        key = p.mood
        pics = self.tent_cache.get(key)
        if pics is None:                                # (at rest: drawn once, then just moved about)
            if len(self.tent_cache) > 8:
                self.tent_cache.clear()
            pics = []
            for side in (-1, 1):
                img = pygame.Surface((PLAY_W, PLAY_H + 40), pygame.SRCALPHA)
                self._tentacles(img, p, 0.0, None, only=side)
                box = img.get_bounding_rect()
                pics.append((img.subsurface(box).copy(), box.topleft))
            self.tent_cache[key] = pics
        for side, (img, (x, y)) in zip((-1, 1), pics):
            sway = math.sin(t * 0.045 + side) * 3
            surf.blit(img, (int(x + sway), int(y + bob * (0.6 if side < 0 else 1.0))))

    def _tentacles(self, surf, p, bob, t, only=None):
        pal = gfx.OCTO_PAL[p.mood] if p.mood in gfx.OCTO_PAL else gfx.OCTO_PAL['blue']
        body, light, dark = pal['B'], pal['H'], pal['k']
        sucker = _mix(body, (255, 255, 255), 0.5)
        strike = p.attack_t / 10 if p.attack_t else 0.0
        mid = PLAY_W / 2
        for side in (-1, 1):
            if only is not None and side != only:
                continue
            lunge = strike if side == 1 else strike * 0.3
            sway = math.sin(t * 0.045 + side) * 3 if t is not None else 0.0
            x0, y0 = mid + side * 112, PLAY_H + 12                          # from below the corner
            x1, y1 = mid + side * 118 + sway, PLAY_H - 34 + bob * side       # bulging out
            x2, y2 = mid + side * (58 - 30 * lunge) + sway, PLAY_H - 62 - 40 * lunge + bob   # curling in
            pts = []
            for i in range(25):
                f = i / 24
                x = (1 - f) ** 2 * x0 + 2 * (1 - f) * f * x1 + f * f * x2
                y = (1 - f) ** 2 * y0 + 2 * (1 - f) * f * y1 + f * f * y2
                pts.append((int(x), int(y), 16 * (1 - f) ** 0.9 + 3))
            for x, y, r in pts:
                pygame.draw.circle(surf, dark, (x, y), int(r) + 1)
            for x, y, r in pts:
                pygame.draw.circle(surf, body, (x, y), int(r))
            for i, (x, y, r) in enumerate(pts):
                if i % 2 == 0:
                    pygame.draw.circle(surf, light, (int(x + side * r * 0.3), int(y - r * 0.45)), max(1, int(r * 0.28)))
                if i % 4 == 2 and r > 4:                   # suckers along the inside
                    pygame.draw.circle(surf, sucker, (int(x - side * r * 0.6), int(y + r * 0.2)), max(1, int(r * 0.32)))


# ======================================================================
# the game's side: the switch, steering, and aiming where Octo looks (a mixin for Game)
# ======================================================================
VIEW_KEYS = {pygame.K_e}
NOT_IN = ('portal', 'dying', 'sleep', 'cityintro', 'title', 'intro', 'gameover', 'win', 'loading', 'museum')
SEES = 0.62                         # radians either side of straight ahead that auto-aim will pick from


def _cardinal(x, y):
    if abs(x) > abs(y):
        return 'right' if x > 0 else 'left'
    return 'down' if y > 0 else 'up'


class FirstPersonGame:
    def fp_on(self):
        """Is the view first person right now? (It's from above during the trip into a portal, a
        tumble, a ride up a geyser, rolling about in the sky, and the cut-scenes.)"""
        if not self.flags.get('first_person'):
            return False
        p = self.player
        if p is None or self.state in NOT_IN or getattr(self, 'portal_anim', None) is not None or p.tumble:
            return False
        if p.in_sky and p.sphere > 0:
            return False
        return getattr(self, 'dive', None) is None

    def toggle_first_person(self):
        on = not self.flags.get('first_person')
        self.flags['first_person'] = on
        if on:
            self.fp_face_from_facing()
            self._fp_at = (self.player.x, self.player.y)
        else:
            self.player.facing = _cardinal(math.cos(self.fp_yaw), math.sin(self.fp_yaw))
        self.toast = ("FIRST PERSON - LEFT AND RIGHT TURN" if on else "VIEW FROM ABOVE", 150)
        import sound
        sound.play('pause')

    def fp_face_from_facing(self):
        x, y = {'up': (0, -1), 'down': (0, 1), 'left': (-1, 0), 'right': (1, 0)}[self.player.facing]
        self.fp_yaw = math.atan2(y, x)

    def fp_look(self):
        if getattr(self, 'fp_yaw', None) is None:
            self.fp_face_from_facing()
        return math.cos(self.fp_yaw), math.sin(self.fp_yaw)

    def fp_sync(self):
        """After a jump (through a portal or a door, or pulled into a boss's lair) look the way the game
        turned Octo."""
        p = self.player
        last = getattr(self, '_fp_at', None)
        if getattr(self, 'fp_yaw', None) is None or last is None or abs(p.x - last[0]) + abs(p.y - last[1]) > 48:
            self.fp_face_from_facing()
        self._fp_at = (p.x, p.y)

    def fp_controls(self, move_dir):
        """Left and right turn, up and down swim forwards and back (the stick: across turns, up and
        down swims). Returns (move_dir, analog) for Player.update."""
        self.fp_sync()
        held = set(self.held)
        if not held and self.touch.dir:
            held = {self.touch.dir}
        turn = ('right' in held) - ('left' in held)
        fwd = ('up' in held) - ('down' in held)
        vec = self.touch.vec if not self.held else None
        if vec:
            turn = vec[0] if abs(vec[0]) > 0.22 else 0.0
            fwd = -vec[1] if abs(vec[1]) > 0.22 else 0.0
        self.fp_yaw = (self.fp_yaw + turn * TURN) % math.tau
        if not fwd:
            return None, None
        fx, fy = math.cos(self.fp_yaw), math.sin(self.fp_yaw)
        return None, (fx * fwd, fy * fwd)

    def fp_face(self):
        """After moving: Octo faces where he looks (even swimming backwards)."""
        fx, fy = self.fp_look()
        self.player.facing = _cardinal(fx, fy)

    def fp_jet(self):
        p = self.player
        p.jet(self, None)
        if p.dash_t:
            p.dash_dir = self.fp_look()

    def fp_sees(self, e):
        """Is this enemy in front of Octo (where first-person auto-aim may pick it)?"""
        p = self.player
        ex, ey = e.rect.centerx - p.rect.centerx, e.rect.centery - p.rect.centery
        if abs(ex) + abs(ey) < 12:
            return True
        a = math.atan2(ey, ex) - self.fp_yaw
        a = (a + math.pi) % math.tau - math.pi
        return abs(a) < SEES

    def draw_first_person(self, ps):
        fpv = getattr(self, 'fpv', None)
        if fpv is None:
            fpv = self.fpv = FirstPerson()
        self.fp_sync()
        fpv.draw(self, ps)
