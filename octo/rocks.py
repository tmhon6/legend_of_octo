"""Walls from above, standing up off the floor: the rock, ice and dungeon walls (the rest of "make all
the blocks 3D"; the Surface's rock is done by terrain.py, with its hills).

The map is drawn flat, a tile at a time (world.Level._chunk); this paints over it, once for each piece
of the map, so it costs nothing while playing. The sun is in the north-west and we look from a little
to the south (as everything in 3D leans), so each wall:
- shows a face on its south side, coming down over the floor in front of it (natural rock lumpy and
  cracked, dungeon walls in courses of stone), with a soft shadow at its foot,
- is lit along the top of its north and west edges and shaded along its east one,
- and throws a soft shadow onto the floor to its east and south-east."""
import random
import pygame
from settings import TILE

WALLY = set('#RIW')                 # the tiles that stand up as walls
FACE = 9                            # how far (px) a wall's face comes down over the floor south of it
_faces = {}
_marks = {}


def _avg(img):
    return tuple(pygame.transform.average_color(img))[:3]


def _face(col, built, variant):
    """A wall's south face, TILE wide, with its shadow under it."""
    key = (col, built, variant)
    img = _faces.get(key)
    if img is None:
        rnd = random.Random(variant * 977 + col[0] * 31 + col[1] * 7 + col[2])
        img = pygame.Surface((TILE, FACE + 3), pygame.SRCALPHA)
        for y in range(FACE):
            f = y / (FACE - 1)
            k = 0.92 - 0.42 * f ** 1.2                      # lit near the top, darker toward the floor
            for x in range(TILE):
                if built:
                    joint = y % 4 == 3 or (x + (y // 4) * 5) % 8 == 7       # courses of stone
                    kk = k * (0.72 if joint else 1.0 + 0.04 * rnd.random())
                else:
                    kk = k * (0.86 + 0.24 * rnd.random())
                img.set_at((x, y), tuple(max(0, min(255, int(c * kk))) for c in col) + (255,))
        if not built:
            for _ in range(2):                              # cracks running down the rock
                x = rnd.randrange(1, TILE - 1)
                for y in range(1, FACE - 1):
                    x = max(0, min(TILE - 1, x + rnd.choice((-1, 0, 0, 1))))
                    img.set_at((x, y), tuple(int(c * 0.42) for c in col) + (255,))
        lip = tuple(min(255, int(c * 1.18) + 12) for c in col) + (255,)
        img.fill(lip, (0, 0, TILE, 1))                      # the lit edge along its top
        img.fill(tuple(int(c * 0.3) for c in col) + (255,), (0, FACE - 1, TILE, 1))    # its foot
        for i, a in enumerate((92, 52, 22)):                # the soft shadow on the floor under it
            img.fill((0, 4, 14, a), (0, FACE + i, TILE, 1))
        _faces[key] = img
    return img


def _mark(kind):
    """Light and shade laid over a tile (to add or to multiply)."""
    img = _marks.get(kind)
    if img is None:
        if kind == 'lit_top':                               # a wall's lit north edge (add)
            img = pygame.Surface((TILE, 3))
            for i, v in enumerate((46, 24, 10)):
                img.fill((v, v, v - 4), (0, i, TILE, 1))
        elif kind == 'lit_left':                            # its lit west edge (add)
            img = pygame.Surface((3, TILE))
            for i, v in enumerate((30, 14, 6)):
                img.fill((v, v, v - 3), (i, 0, 1, TILE))
        elif kind == 'dark_right':                          # its shaded east edge (multiply)
            img = pygame.Surface((3, TILE))
            for i, v in enumerate((236, 214, 186)):
                img.fill((v, v, v), (i, 0, 1, TILE))
        elif kind == 'shadow_left':                         # a wall's shadow on the floor east of it
            img = pygame.Surface((6, TILE))
            for i, v in enumerate((168, 188, 206, 222, 236, 248)):
                img.fill((v, v, min(255, v + 6)), (i, 0, 1, TILE))
        else:                                               # 'shadow_corner': from a wall to the north-west
            img = pygame.Surface((6, 6))
            img.fill((255, 255, 255))
            for y in range(6):
                for x in range(6):
                    d = (x * x + y * y) ** 0.5
                    if d < 6:
                        v = int(172 + 83 * d / 6)
                        img.set_at((x, y), (v, v, min(255, v + 6)))
        _marks[kind] = img
    return img


def foot_shadow():
    """The soft shadow under kelp, a tree or a statue standing on a tile (to multiply the floor by),
    falling a little to the south-east."""
    img = _marks.get('foot')
    if img is None:
        img = pygame.Surface((TILE, TILE))
        img.fill((255, 255, 255))
        for i, v in enumerate((228, 204, 182)):
            pygame.draw.ellipse(img, (v, v, min(255, v + 8)), (2 + i * 2, 9 + i, TILE - 3 - i * 4, 6 - i * 2))
        _marks['foot'] = img
    return img


def paint(level, surf, tx0, ty0, tx1, ty1, off, tile_image, built, skip=None):
    """Stand the walls in tiles tx0..tx1, ty0..ty1 up (surf's top left is at world pixel off). The
    tiles must already be drawn there. `tile_image(tx, ty)` is a tile's picture, `built(tx, ty)` says
    a wall is built (courses of stone) rather than rock, `skip(tx, ty)` where something else does it."""
    tiles, w, h = level.tiles, level.w, level.h

    def wall(x, y):
        return not (0 <= x < w and 0 <= y < h) or tiles[y][x] in WALLY
    ADD, MULT = pygame.BLEND_RGB_ADD, pygame.BLEND_RGB_MULT
    for ty in range(max(0, ty0), min(h - 1, ty1) + 1):
        row = tiles[ty]
        for tx in range(max(0, tx0), min(w - 1, tx1) + 1):
            if skip is not None and skip(tx, ty):
                continue
            px, py = tx * TILE - off[0], ty * TILE - off[1]
            if row[tx] in WALLY:
                if not wall(tx, ty - 1):
                    surf.blit(_mark('lit_top'), (px, py), special_flags=ADD)
                if not wall(tx - 1, ty):
                    surf.blit(_mark('lit_left'), (px, py), special_flags=ADD)
                if not wall(tx + 1, ty):
                    surf.blit(_mark('dark_right'), (px + TILE - 3, py), special_flags=MULT)
                continue
            west, north = wall(tx - 1, ty), wall(tx, ty - 1)
            if west:
                surf.blit(_mark('shadow_left'), (px, py), special_flags=MULT)
            elif wall(tx - 1, ty - 1) and not north:
                surf.blit(_mark('shadow_corner'), (px, py), special_flags=MULT)
            if north and ty > 0:
                above = tiles[ty - 1][tx]
                col = _avg(tile_image(tx, ty - 1))
                col = (col[0] // 4 * 4, col[1] // 4 * 4, col[2] // 4 * 4)
                surf.blit(_face(col, above == 'W' or built(tx, ty - 1), (tx * 5 + ty * 3) % 3), (px, py))
