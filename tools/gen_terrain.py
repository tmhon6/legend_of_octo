"""Land forms for the Surface: hills, valleys, cliffs (round mesas with a ramp up) and mountains.

    python3 tools/gen_terrain.py

Writes octo/terrain_data.py: a height for every tile of the Surface (in quarter tiles), and the tiles
that become rock (new mountains) or lava (a volcano's crater). Everything comes from fixed seeds, so
running it again gives the same land.

The rules the game plays by (octo/terrain.py): nothing that walks can cross between two tiles whose
heights differ by more than half a tile. Hills and valleys are built from quarter-tile steps, so they
can be walked all over; a mesa stands well above the ground round it (cliffs), with one ramp up.
Every place Octo could reach before must still be reachable: each mesa and mountain is checked, and
left out if it would cut anything off."""
import math
import os
import random
import sys
from collections import deque

os.environ['SDL_VIDEODRIVER'] = 'dummy'
os.environ['OCTO_NO_TERRAIN'] = '1'          # (world.py: the map as it was, without the land forms)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'octo'))
import world                                  # noqa: E402
import folk                                   # noqa: E402

STEP = 0.25
MAX_STEP = 0.5
X0, Y0, X1, Y1 = world.WORLD_RECTS['land']
W, H = X1 - X0 + 1, Y1 - Y0 + 1
LEVEL = [list(r) for r in world.LEVEL]
GROUND_NOT = set('#W')                        # rock and walls get mountain heights instead
rnd = random.Random(20261129)


# ------------------------------------------------------------------ noise
def _hash(ix, iy, seed):
    n = (ix * 374761393 + iy * 668265263 + seed * 982451653) & 0xffffffff
    n = ((n ^ (n >> 13)) * 1274126177) & 0xffffffff
    return ((n ^ (n >> 16)) & 0xffffff) / 16777216.0


def value(x, y, scale, seed):
    gx, gy = x / scale, y / scale
    ix, iy = math.floor(gx), math.floor(gy)
    fx, fy = gx - ix, gy - iy
    sx, sy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = _hash(ix, iy, seed), _hash(ix + 1, iy, seed)
    c, d = _hash(ix, iy + 1, seed), _hash(ix + 1, iy + 1, seed)
    return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy


def fbm(x, y, seed):
    return 0.55 * value(x, y, 13, seed) + 0.3 * value(x, y, 6.5, seed + 1) + 0.15 * value(x, y, 3.2, seed + 2)


# ------------------------------------------------------------------ where things are
def region_of(x, y):
    for name, *rects in world.REGIONS:
        for r in rects:
            if r[0] <= x <= r[2] and r[1] <= y <= r[3] and Y0 <= r[1] <= Y1:
                return name
    return None


def in_land(x, y):
    return X0 <= x <= X1 and Y0 <= y <= Y1


def is_ground(x, y):
    return LEVEL[y][x] not in GROUND_NOT


# the targets world.validate() checks are reachable, and the walk rules it uses
WALK = world.FLOOR_CHARS | set('KLXRIGlYEBUAD')
LINKS = {}
for a, b in world.GEYSERS:
    LINKS.setdefault(a, []).append(b)
    LINKS.setdefault(b, []).append(a)
for a, b, _k in world.PASSAGES:
    LINKS.setdefault(a, []).append(b)
    LINKS.setdefault(b, []).append(a)
for c in world.CITIES.values():
    inside = (int(c['entry'][0]), int(c['entry'][1]))
    LINKS.setdefault(c['door'], []).append(inside)
    LINKS.setdefault(inside, []).append(c['door'])
for t in world.TEMPLES.values():
    inside = (int(t['entry'][0]), int(t['entry'][1]))
    LINKS.setdefault(t['door'], []).append(inside)
    LINKS.setdefault(inside, []).append(t['door'])
TARGETS = [(int(x), int(y)) for _k, x, y in world.ENEMIES + world.ITEMS]
TARGETS += [(int(a['reward'][1]), int(a['reward'][2])) for a in world.ARENAS.values()]
TARGETS += [(x, y) for spots in folk.QUEST_SPOTS.values() for x, y in spots]
TARGETS += [(int(x), int(y)) for c in world.CITIES.values() for (x, y) in c['spots'].values()]
for t in world.TRIALS.values():
    px, py = t['portal']
    TARGETS += [(px, py), (px, py + 1)]
TARGETS += [(x, y) for _b, x, y in world.MINIBOSSES]
KEEP = [p for p in TARGETS if in_land(*p)] + [p for a, b, _k in world.PASSAGES for p in (a, b) if in_land(*p)] + \
       [c['door'] for c in world.CITIES.values() if in_land(*c['door'])]


def reachable(hgt):
    """Every tile Octo can reach from the start (world.validate's rules, plus: no stepping more than
    half a tile up or down)."""
    def hh(x, y):
        return hgt[y - Y0][x - X0] if in_land(x, y) else 0.0
    seen = {(int(world.START[0]), int(world.START[1]))}
    q = deque(seen)
    while q:
        x, y = q.popleft()
        here = hh(x, y)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) not in seen and 0 <= nx < world.LEVEL_W and 0 <= ny < world.LEVEL_H \
                    and LEVEL[ny][nx] in WALK and abs(hh(nx, ny) - here) <= MAX_STEP:
                seen.add((nx, ny))
                q.append((nx, ny))
        for nx, ny in LINKS.get((x, y), ()):
            if (nx, ny) not in seen and LEVEL[ny][nx] in WALK:
                seen.add((nx, ny))
                q.append((nx, ny))
    return seen


# ------------------------------------------------------------------ 1. rolling ground
PROFILE = {'TIDE MEADOWS': ('hills', 1.9, 11), 'PALM JUNGLE': ('hills', 1.5, 21), 'DUNE DESERT': ('dunes', 1.6, 31),
           'VOLCANO RIDGE': ('hills', 1.1, 41), 'SUNNY BEACH': ('beach', 0.9, 51)}
hgt = [[0.0] * W for _ in range(H)]
for y in range(Y0, Y1 + 1):
    for x in range(X0, X1 + 1):
        if not is_ground(x, y):
            continue
        reg = region_of(x, y)
        kind, amp, seed = PROFILE.get(reg, ('hills', 0.6, 61))
        if kind == 'hills':
            v = amp * (fbm(x, y, seed) - 0.42) * 2.2
        elif kind == 'dunes':                       # long sand ridges, leaning one way
            r = 1 - abs(2 * value(x * 0.9 + y * 0.45, y * 0.35, 6.5, seed) - 1)
            v = amp * (r ** 1.6 - 0.25) + 0.4 * (fbm(x, y, seed + 5) - 0.5)
        else:                                       # the beach: dunes behind it, flat down by the water
            shore = max(0.0, min(1.0, (Y1 - 3 - y) / 8))
            v = amp * (fbm(x, y, seed) - 0.3) * 1.6 * shore
        hgt[y - Y0][x - X0] = v

# valleys: the ground sinks round each pond (the ponds sit in the bottoms)
ponds = []
seen_v = set()
for y in range(Y0, Y1 + 1):
    for x in range(X0, X1 + 1):
        if LEVEL[y][x] == 'v' and (x, y) not in seen_v:
            group, q = [], deque([(x, y)])
            seen_v.add((x, y))
            while q:
                cx, cy = q.popleft()
                group.append((cx, cy))
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if in_land(nx, ny) and LEVEL[ny][nx] == 'v' and (nx, ny) not in seen_v:
                        seen_v.add((nx, ny))
                        q.append((nx, ny))
            if len(group) >= 4:
                ponds.append(group)
for group in ponds:
    gx = sum(p[0] for p in group) / len(group)
    gy = sum(p[1] for p in group) / len(group)
    rad = 3 + math.sqrt(len(group))
    for y in range(max(Y0, int(gy - rad - 6)), min(Y1, int(gy + rad + 6)) + 1):
        for x in range(max(X0, int(gx - rad - 6)), min(X1, int(gx + rad + 6)) + 1):
            d = math.hypot(x - gx, y - gy)
            if d < rad + 6 and is_ground(x, y):
                hgt[y - Y0][x - X0] -= 1.6 * max(0.0, 1 - d / (rad + 6)) ** 1.3


def soften(grid):
    """Walkable everywhere: no tile more than a quarter tile above a neighbour (peaks are worn down)."""
    changed = True
    while changed:
        changed = False
        for y in range(Y0, Y1 + 1):
            row = grid[y - Y0]
            for x in range(X0, X1 + 1):
                if not is_ground(x, y):
                    continue
                v = row[x - X0]
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if in_land(nx, ny) and is_ground(nx, ny):
                        lim = grid[ny - Y0][nx - X0] + STEP
                        if v > lim + 1e-9:
                            v = lim
                if v < row[x - X0] - 1e-9:
                    row[x - X0] = v
                    changed = True


soften(hgt)
for y in range(H):
    for x in range(W):
        hgt[y][x] = round(hgt[y][x] / STEP) * STEP
base_seen = reachable(hgt)
must = [p for p in TARGETS if p in base_seen]
print(f"rolling ground done: {len(must)} of {len(TARGETS)} targets reachable")


def still_ok(grid):
    s = reachable(grid)
    return all(p in s for p in must)


def clear_of_keep(cx, cy, r):
    return all(math.hypot(kx - cx, ky - cy) > r for kx, ky in KEEP)


# ------------------------------------------------------------------ 2. mesas: cliffs all round, a ramp up
MESAS = {'TIDE MEADOWS': 3, 'PALM JUNGLE': 2, 'DUNE DESERT': 3, 'VOLCANO RIDGE': 1, 'SUNNY BEACH': 0}
placed = []


def blob(cx, cy, r, seed):
    """The tiles of a rounded, lumpy patch."""
    out = []
    for y in range(int(cy - r - 2), int(cy + r + 3)):
        for x in range(int(cx - r - 2), int(cx + r + 3)):
            a = math.atan2(y - cy, x - cx)
            rr = r * (0.82 + 0.3 * value(math.cos(a) * 3 + 10, math.sin(a) * 3 + 10, 1.6, seed))
            if math.hypot(x - cx, y - cy) <= rr:
                out.append((x, y))
    return out


for reg, count in MESAS.items():
    rect = next(r for n, *rs in world.REGIONS for r in rs if n == reg and Y0 <= r[1] <= Y1)
    cands = []
    for cy in range(rect[1] + 6, rect[3] - 5, 2):
        for cx in range(rect[0] + 6, rect[2] - 5, 2):
            cands.append((cx, cy))
    rnd.shuffle(cands)
    made = 0
    for cx, cy in cands:
        if made >= count:
            break
        r = 3.0 + rnd.random() * 2.5
        if not clear_of_keep(cx, cy, r + 2) or any(math.hypot(cx - px, cy - py) < pr + r + 5 for px, py, pr in placed):
            continue
        tiles = blob(cx, cy, r, len(placed) + 7)
        if not all(in_land(x, y) and LEVEL[y][x] in '.,CK' for x, y in tiles):     # (trees and bushes stay on top)
            continue
        top = max(hgt[y - Y0][x - X0] for x, y in tiles) + (1.5 if reg != 'DUNE DESERT' else 2.0)
        trial = [row[:] for row in hgt]
        for x, y in tiles:
            trial[y - Y0][x - X0] = top
        # the ramp: two tiles wide, out from the side facing the region's middle, a quarter tile a step
        mx, my = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
        a0 = math.atan2(my - cy, mx - cx)
        ok_ramp = False
        for da in (0, 0.8, -0.8, 1.6, -1.6, 2.4, -2.4, math.pi):
            a = a0 + da
            dx, dy = math.cos(a), math.sin(a)
            if abs(dx) > abs(dy):
                dx, dy, px, py = (1 if dx > 0 else -1), 0, 0, 1
            else:
                dx, dy, px, py = 0, (1 if dy > 0 else -1), 1, 0
            # start at the blob's edge along that line
            sx, sy = cx, cy
            while (round(sx), round(sy)) in set(tiles):
                sx, sy = sx + dx, sy + dy
            sx, sy = round(sx), round(sy)
            ramp = []
            level = top
            good = True
            for i in range(40):
                level -= STEP
                cells = [(sx + dx * i + px * k, sy + dy * i + py * k) for k in (0, 1)]
                if not all(in_land(x, y) and LEVEL[y][x] in '.,' for x, y in cells):
                    good = False
                    break
                ground = max(trial[y - Y0][x - X0] for x, y in cells)
                if level <= ground + STEP:
                    break
                ramp += [(x, y, level) for x, y in cells]
            else:
                good = False
            if good and ramp:
                for x, y, lv in ramp:
                    trial[y - Y0][x - X0] = lv
                ok_ramp = True
                break
        if not ok_ramp or not still_ok(trial):
            continue
        hgt = trial
        placed.append((cx, cy, r))
        made += 1
        print(f"mesa in {reg} at {(cx, cy)}, radius {r:.1f}, top {top:.2f}")

# ------------------------------------------------------------------ 3. mountains: the rock rises
ROCK, LAVA, PEAKS = [], [], []
MOUNTAINS = [('VOLCANO RIDGE', 3.8, True), ('TIDE MEADOWS', 4.5, False), ('PALM JUNGLE', 4.0, False)]
peaks = {}                                    # new rock tile -> its height
for reg, r, volcano in MOUNTAINS:
    rect = next(rr for n, *rs in world.REGIONS for rr in rs if n == reg and Y0 <= rr[1] <= Y1)
    cands = [(cx, cy) for cy in range(rect[1] + 7, rect[3] - 6, 2) for cx in range(rect[0] + 7, rect[2] - 6, 2)]
    rnd.shuffle(cands)
    for cx, cy in cands:
        if not clear_of_keep(cx, cy, r + (2 if volcano else 3)) or \
                any(math.hypot(cx - px, cy - py) < pr + r + 4 for px, py, pr in placed):
            continue
        tiles = blob(cx, cy, r, 99 + len(ROCK))
        if not all(in_land(x, y) and LEVEL[y][x] in ('.,CKl#' if volcano else '.,CK') for x, y in tiles):
            continue
        old = {(x, y): LEVEL[y][x] for x, y in tiles}
        for x, y in tiles:
            LEVEL[y][x] = '#'
        if not still_ok(hgt):
            for (x, y), ch in old.items():
                LEVEL[y][x] = ch
            continue
        for x, y in tiles:
            d = math.hypot(x - cx, y - cy) / r
            peaks[(x, y)] = 1.25 + 4.0 * max(0.0, 1 - d) ** 0.8
            ROCK.append((x, y))
            if volcano and d < 0.36:
                LAVA.append((x, y))
                peaks[(x, y)] -= 0.75
        placed.append((cx, cy, r))
        PEAKS.append((cx, cy, r, 5.25 if not volcano else 4.5, volcano, sorted(tiles)))
        print(f"{'volcano' if volcano else 'mountain'} in {reg} at {(cx, cy)}, radius {r}")
        break

# the rock everywhere on the Surface: higher the further into the rock, with jagged ridges
dist = {}
q = deque()
for y in range(Y0, Y1 + 1):
    for x in range(X0, X1 + 1):
        if LEVEL[y][x] == '#':
            if any(in_land(nx, ny) and LEVEL[ny][nx] != '#'
                   for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))):
                dist[(x, y)] = 1
                q.append((x, y))
while q:
    x, y = q.popleft()
    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
        if in_land(nx, ny) and LEVEL[ny][nx] == '#' and (nx, ny) not in dist:
            dist[(nx, ny)] = dist[(x, y)] + 1
            q.append((nx, ny))
for y in range(Y0, Y1 + 1):
    for x in range(X0, X1 + 1):
        if LEVEL[y][x] != '#':
            continue
        if (x, y) in peaks:
            v = peaks[(x, y)]
        else:
            edge = x in (X0, X1) or y in (Y0, Y1)
            ridge = 1 - abs(2 * value(x, y, 5.5, 71) - 1)
            v = (1.4 if edge else 0.6) + (2.6 if edge else 1.6) * ridge ** 1.4 + 0.25 * dist.get((x, y), 1)
        hgt[y - Y0][x - X0] = v

# ------------------------------------------------------------------ write it
ZERO = 8                                      # '8' is flat ground (height 0); each char up is a quarter tile


def enc(v):
    return chr(48 + max(0, min(70, ZERO + round(v / STEP))))


rows = [''.join(enc(v) for v in row) for row in hgt]
LAVA_SET = set(LAVA)
with open(os.path.join(ROOT, 'octo', 'terrain_data.py'), 'w') as f:
    f.write('"""Land forms on the Surface (generated by tools/gen_terrain.py; run it again to change them).\n\n')
    f.write("ROWS: one character per tile, its height in quarter tiles: '8' is the old flat ground, each\n")
    f.write("character up a quarter tile higher, each down a quarter lower. ROCK: tiles that became rock (the new\n")
    f.write('mountains); LAVA: the crater on top of the volcano."""\n')
    f.write(f'X0, Y0 = {X0}, {Y0}\nSTEP = {STEP}\nZERO = {ZERO}\n')
    f.write('ROWS = [\n')
    for r in rows:
        f.write(f'    {r!r},\n')
    f.write(']\n')
    f.write(f'ROCK = {sorted(set(ROCK) - LAVA_SET)!r}\n')
    f.write(f'LAVA = {sorted(LAVA_SET)!r}\n')
    f.write('# the mountains: (middle tile x, y, radius, height, a volcano?, its tiles)\n')
    f.write(f'PEAKS = {PEAKS!r}\n')
hs = [v for row in hgt for v in row]
print(f"wrote octo/terrain_data.py: heights {min(hs):.2f} .. {max(hs):.2f}, {len(ROCK)} new rock, {len(LAVA)} lava")
