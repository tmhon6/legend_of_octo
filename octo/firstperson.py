"""First person: Octo's own view, looking the way he faces (E, or the VIEW button, turns it on and off).

A raycaster over the tile map, drawn front to back one column at a time. Each column walks out tile by
tile: the floor of each tile is a band in its own colour, and where the next tile is higher (a rock
wall, a temple wall, a step of the pyramid, a door) its face is a column cut from that tile's own
picture. Everything fades into the water (or the sky, or the dark) with distance. Kelp, coral, trees,
statues, creatures, folk, treasure and shots stand up as pictures that always face Octo, and his own
tentacles reach up from the bottom of the view.

Only the drawing changes: everything still happens on the map as before. Left and right turn, up and
down swim forwards and back (game.fp_controls), and attacks aim where Octo looks."""
import math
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
HORIZON = int(PLAY_H * 0.46)        # (a little above the middle: Octo is low, and sees more floor)
EYE = 1.0                           # how high the view is, in tiles (a little above Octo, to see more)
WALL_H = 1.75                       # how tall a wall stands, in tiles
STEP_H = 0.5                        # one step of the pyramid, in tiles
DECOR = set('CKS')                  # tiles that stand up as pictures (kelp, coral, trees, statues)
WALLS = set(world.SOLID_ALL) - DECOR | {'X', 'G'}
FOG_LEVELS = 12
TURN = 0.055                        # radians a frame, turning at full stick
COLW = 2 if HI >= 3 else 4          # pixels per column (the browser draws fewer, wider ones)


def _shade(c):
    return (c[0] * 7 // 8, c[1] * 7 // 8, c[2] * 7 // 8)


def _mix(a, b, k):
    return (int(a[0] + (b[0] - a[0]) * k), int(a[1] + (b[1] - a[1]) * k), int(a[2] + (b[2] - a[2]) * k))


# the look of each world: (water or sky above at the top, at the horizon), fog colour, how far you see
SKIES = {
    'sea': ((96, 186, 226), (26, 72, 124), (22, 64, 112), 11.0),
    'under': ((40, 24, 70), (18, 12, 36), (14, 10, 30), 9.0),
    'land': ((96, 164, 240), (196, 226, 250), (176, 208, 236), 16.0),
    'sky': ((84, 150, 236), (214, 234, 255), (200, 224, 250), 16.0),
    'dark': ((6, 8, 14), (6, 8, 14), (4, 6, 10), 4.5),
    'dungeon': ((30, 34, 54), (16, 18, 30), (12, 14, 24), 9.0),
}


class FirstPerson:
    def __init__(self):
        self.cells = {}             # (tx, ty) -> (tile char, height, floor colour, texture), as last seen
        self.tex_cols = {}          # (texture id, side, fog level) -> 16 one-pixel-wide columns
        self.fogged = {}            # (colour, fog, level) -> colour
        self.backs = {}             # look -> the background (sky or water above, floor below)
        self.sprites = {}           # (image id, fog level) -> fogged image
        self.ncol = (PLAY_W + COLW - 1) // COLW
        self.zbuf = [0.0] * self.ncol

    # ---- what each tile is -----------------------------------------------------------
    def cell(self, lv, tx, ty):
        """(tile char, floor height, floor colour, texture) for a tile; cached until the tile changes."""
        ch = lv.tiles[ty][tx]
        c = self.cells.get((tx, ty))
        if c is not None and c[0] == ch:
            return c
        tex = lv.tile_image(gfx.TILES, tx, ty)
        land = terrain.height(tx, ty)                   # (hills, valleys and mountains: terrain.py)
        if ch in 'PQ':
            h = lv._height(tx, ty) * STEP_H             # the pyramid's steps (solid, but low)
        elif ch in WALLS:
            h = max(WALL_H, land + 0.75) if land else WALL_H     # (the Surface's rock rises into mountains)
        elif ch == 'v':
            h = land - 1.0                              # a pit or a trench: a drop
        elif ch == 'l':
            h = land - 0.12                             # lava, a little below the floor
        else:
            h = land + lv._height(tx, ty) * STEP_H      # (the pyramid's steps; flat ground is 0)
        if ch in DECOR or (ch in 'PQH' and h > 0):
            col = self._floor_colour(lv, tx, ty)
        else:
            col = tuple(pygame.transform.average_color(tex))[:3]
        if ch in 'PQH' or (ch == '=' and h > 0):
            tex = gfx.pyramid_tile('T' if ch == '=' else ch, (True, True, True, True), (False, False))
            col = tuple(pygame.transform.average_color(tex))[:3]
        j = ((tx * 73856093) ^ (ty * 19349663)) % 9 - 4         # (each tile a shade lighter or darker)
        col = tuple(max(0, min(255, int(v * (1 + j * 0.014)))) for v in col)
        if terrain.X0 <= tx <= terrain.X1 and terrain.Y0 <= ty <= terrain.Y1:      # (the Surface)
            if ch in WALLS:
                tex = self._rock_tex(lv.themes[ty][tx])        # mountains and ridges: layered rock
            else:
                tex = self._cliff_tex(lv.themes[ty][tx], tex)  # (its face, where it stands above its neighbours)
        c = self.cells[(tx, ty)] = (ch, h, col, tex)
        if len(self.cells) > 20000:
            self.cells.clear()
        return c

    def _cliff_tex(self, theme, floor):
        """The face of the ground where it drops away: grass (or sand) on the lip, earth or rock below."""
        key = ('cliff', theme)
        t = self.cells.get(key)
        if t is None:
            top, bot = terrain.CLIFF.get(theme, terrain.EARTH)
            t = pygame.Surface((16, 16))
            for y in range(16):
                f = y / 15
                pygame.draw.line(t, _mix(top, bot, f), (0, y), (15, y))
            for x in (2, 7, 12):
                pygame.draw.line(t, _mix(bot, (20, 14, 10), 0.4), (x, 3 + x % 4), (x + (1 if x % 2 else -1), 13))
            lip = pygame.transform.average_color(floor)[:3]
            pygame.draw.rect(t, lip, (0, 0, 16, 2))
            self.cells[key] = t
        return t

    def _rock_tex(self, theme):
        key = ('rock', theme)
        t = self.cells.get(key)
        if t is None:
            t = self.cells[key] = terrain.rock_face(theme)
        return t

    def _floor_colour(self, lv, tx, ty):
        area = 'dungeon' if world.area_at(tx, ty) in ('dungeon', 'trial') else 'overworld'
        themed = gfx.TILES['themes'].get(lv.themes[ty][tx], {}) if area == 'overworld' else {}
        floor = themed.get('.') or gfx.TILES[area].get(world.floor_for(tx, ty)) or gfx.TILES['overworld']['.']
        return tuple(pygame.transform.average_color(floor[0]))[:3]

    def fog_col(self, col, fog, level):
        key = (col, fog, level)
        c = self.fogged.get(key)
        if c is None:
            if len(self.fogged) > 6000:
                self.fogged.clear()
            c = self.fogged[key] = _mix(col, fog, (level / FOG_LEVELS) ** 1.1)
        return c

    def columns(self, tex, side, fog, level):
        """A wall texture cut into 16 one-pixel columns, shaded for its side and the distance."""
        key = (id(tex), side, fog, level)
        cols = self.tex_cols.get(key)
        if cols is None:
            if len(self.tex_cols) > 3000:
                self.tex_cols.clear()
            t = pygame.Surface(tex.get_size())
            t.blit(tex, (0, 0))
            k = (level / FOG_LEVELS) ** 1.1
            s = int(255 * (1 - k) * (0.78 if side else 1.0))
            t.fill((s, s, s), special_flags=pygame.BLEND_RGB_MULT)
            t.fill((int(fog[0] * k), int(fog[1] * k), int(fog[2] * k)), special_flags=pygame.BLEND_RGB_ADD)
            w, h = t.get_size()
            cols = self.tex_cols[key] = [t.subsurface((x, 0, 1, h)).copy() for x in range(w)]
        return cols

    # ---- the look of where Octo is ---------------------------------------------------
    def look(self, game):
        area = game.area
        p = game.player
        tx, ty = p.rect.centerx // TILE, p.rect.centery // TILE
        dark = (game.region in world.DARK_REGIONS and area == 'overworld' and not game.trial) or \
            (game.trial and world.TRIALS[game.trial['name']].get('dark'))
        if dark:
            top, hor, fog, reach = SKIES['dark']
            reach += p.stat('light', 0) / TILE * 0.5
            return top, hor, fog, reach
        if area in ('dungeon', 'trial', 'temple') or world.area_at(tx, ty) in ('dungeon', 'trial'):
            return SKIES['dungeon']
        w = world.world_at(tx, ty)
        if w == 'land' or world.theme_at(tx, ty) in world.DRY_WORLDS:
            return SKIES['land']
        return SKIES.get(w, SKIES['sea'])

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
                    c = _mix(fog, floor, min(1.0, ((y - HORIZON) / (PLAY_H - HORIZON)) ** 0.7))
                pygame.draw.line(bg, c, (0, y), (PLAY_W, y))
        return bg

    # ---- drawing -----------------------------------------------------------------------
    def draw(self, game, surf):
        lv, p = game.level, game.player
        yaw = game.fp_yaw
        cx, cy = p.rect.centerx / TILE, (p.rect.bottom - 3) / TILE
        top, hor, fog, reach = self.look(game)
        tx0, ty0 = int(cx), int(cy)
        here = self.cell(lv, tx0, ty0)
        floor_col = here[2] if here[1] <= 0 else self._floor_colour(lv, tx0, ty0)
        surf.blit(self.background(top, hor, fog, floor_col), (0, 0))
        eye = EYE + (here[1] if here[0] not in WALLS else terrain.height(tx0, ty0))
        dx, dy = math.cos(yaw), math.sin(yaw)
        plx, ply = -dy * HALF_TAN, dx * HALF_TAN
        decor = {}
        self._cast_all(lv, surf, cx, cy, dx, dy, plx, ply, eye, fog, reach, decor)
        things = self._gather(game, cx, cy, dx, dy, plx, ply, eye, reach, decor)
        self._draw_sprites(surf, things, fog, reach, eye)
        self._draw_tentacles(game, surf)

    def _cast_all(self, lv, surf, cx, cy, dx, dy, plx, ply, eye, fog, reach, decor):
        ncol, colw = self.ncol, COLW
        W, H = lv.w, lv.h
        F = FOCAL
        hz = HORIZON
        zbuf = self.zbuf
        cell = self.cell
        fill = surf.fill
        blit = surf.blit
        scale = pygame.transform.scale
        fog_col = self.fog_col
        columns = self.columns
        levels = FOG_LEVELS
        inv_reach = levels / reach
        snow_h = WALL_H + terrain.SNOW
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
            ch, h_cur, col, tex = cell(lv, mx, my)
            if ch in WALLS:
                h_cur = eye - EYE                   # (squeezed into a wall: look out of it)
            zwall = reach
            run_col, run_bot = None, ybuf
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
                last = d >= reach
                if last:
                    d = reach
                if d < 0.05:
                    d = 0.05
                lvl = int(d * inv_reach)
                if lvl > levels:
                    lvl = levels
                # the floor of the tile we're leaving, out to here
                y = int(hz + (eye - h_cur) * F / d)
                if y < ybuf:
                    fc = fog_col(col, fog, lvl)
                    if fc != run_col:
                        if run_col is not None and run_bot > ybuf:
                            fill(run_col, (x, ybuf, colw, run_bot - ybuf))
                        run_col, run_bot = fc, ybuf
                    ybuf = y if y > 0 else 0
                if last or not (0 <= mx < W and 0 <= my < H):
                    break
                ch, h_next, col, tex = cell(lv, mx, my)
                if ch in DECOR:
                    k = (mx, my)
                    if k not in decor:
                        decor[k] = d
                if h_next > h_cur:                  # a wall, or a step up: its face, from its picture
                    yt = int(hz + (eye - h_next) * F / d)
                    if yt < ybuf and h_next - h_cur < 0.45 and ch not in WALLS:
                        fc = fog_col(_shade(col), fog, lvl)          # (a hillside: no cliff here)
                        if fc != run_col:
                            if run_col is not None and run_bot > ybuf:
                                fill(run_col, (x, ybuf, colw, run_bot - ybuf))
                            run_col, run_bot = fc, ybuf
                        ybuf = yt if yt > 0 else 0
                    elif yt < ybuf:
                        if run_col is not None and run_bot > ybuf:
                            fill(run_col, (x, ybuf, colw, run_bot - ybuf))
                        run_col = None
                        if side == 0:
                            wx = cy + d * ry
                        else:
                            wx = cx + d * rx
                        wx -= math.floor(wx)
                        cols = columns(tex, side, fog, lvl)
                        n = len(cols)
                        tc = cols[min(n - 1, int(wx * n))]
                        th = tc.get_height()
                        yb = hz + (eye - h_cur) * F / d
                        reps = max(1, int((h_next - h_cur) / 1.2 + 0.5))     # (tall faces: the picture repeats)
                        seg = (yb - yt) / reps
                        for r_ in range(reps):
                            st = yt + r_ * seg                  # this piece of the face, on screen
                            if st >= ybuf:
                                break
                            if st + seg <= 0:
                                continue
                            face = max(1.0, seg)
                            v0 = (0 - st) / face * th if st < 0 else 0.0
                            v1 = (ybuf - st) / face * th if st + seg > ybuf else th
                            a, b = int(v0), min(th, int(math.ceil(v1)))
                            if b > a:
                                part = tc if (a == 0 and b == th) else tc.subsurface((0, a, 1, b - a))
                                sy0 = st + a * face / th
                                hgt = int((b - a) * face / th) + 1
                                if hgt > 0:
                                    blit(scale(part, (colw, hgt)), (x, int(sy0)))
                        face = max(1.0, yb - yt)
                        if ch in WALLS and h_next >= snow_h and yt < ybuf:      # snow on the peaks
                            sy1 = min(ybuf, int(yt + face * 0.3))
                            if sy1 > max(0, yt):
                                fill(fog_col((236, 242, 250), fog, lvl), (x, max(0, yt), colw, sy1 - max(0, yt)))
                        ybuf = yt if yt > 0 else 0
                        if h_next - eye > 0 and zwall == reach:
                            zwall = d
                        if ybuf <= 0:
                            break
                h_cur = h_next
            if run_col is not None and run_bot > ybuf:
                fill(run_col, (x, ybuf, colw, run_bot - ybuf))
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
        """Everything that stands up as a picture: (depth, screen x, image, height in tiles, lift, kind)."""
        out = []
        proj = self._project
        lv = game.level
        # kelp, coral, trees, statues the rays passed over (the nearest few dozen)
        for (tx, ty), d in sorted(decor.items(), key=lambda kv: kv[1])[:48]:
            st = blocks3d.style(lv, tx, ty, lv.tiles[ty][tx], world.area_at)
            pic = blocks3d.picture(st, game.t, tx, ty) if st and st[0] != 'geyser' else None
            if pic is None:
                img = lv.tile_image(gfx.TILES, tx, ty)
                pr = proj(tx + 0.5, ty + 0.6, cx, cy, dx, dy, plx, ply)
                if pr:
                    out.append((pr[1], pr[0], img, 1.0, 0.0, 'pic', 0.5, 1.0))
                continue
            img, (ox, oy) = pic
            # the picture's foot (the middle of the tile's ground) in its own pixels
            pr = proj(tx + 0.5, ty + blocks3d.GROUND / TILE, cx, cy, dx, dy, plx, ply)
            if pr:
                out.append((pr[1], pr[0], img, img.get_height() / HI / TILE, terrain.height(tx, ty), 'pic',
                            (TILE * HI / 2 - ox) / img.get_width(), (blocks3d.GROUND * HI - oy) / img.get_height()))
        # creatures, folk, treasure, Pebble
        ents = [e for e in game.enemies if e.active and not e.dead]
        ents += [n for n in game.npcs if not getattr(n, 'dead', False)]
        ents += [it for it in game.pickups if not it.dead]
        sn = getattr(game, 'snail', None)
        if sn is not None:
            ents.append(sn)
        near = []
        for e in ents:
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
            lift = (getattr(e, 'z', 0) or 0) / TILE if isinstance(getattr(e, 'z', 0), (int, float)) else 0.0
            lift += terrain.height(e.rect.centerx // TILE, (e.rect.bottom - 1) // TILE)
            out.append((depth, sx, img, img.get_height() / TILE * k, lift, 'pic', fx, fy))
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
                        (ax + prop.w / 2 * HI) / iw, (ay + prop.h * HI) / ih))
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

    def _draw_sprites(self, surf, things, fog, reach, eye=EYE):
        F, hz = FOCAL, HORIZON
        ncol, colw = self.ncol, COLW
        zbuf = self.zbuf
        for t in sorted(things, key=lambda t: -t[0]):
            depth, sx, img, hgt, lift, kind = t[:6]
            ph = hgt * F / depth                              # height on screen
            yb = hz + (eye - lift) * F / depth                # its foot on the ground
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
            lvl = min(FOG_LEVELS, int(depth / reach * FOG_LEVELS))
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
            k = (lvl / FOG_LEVELS) ** 1.1
            pic = img.copy()
            s = int(255 * (1 - k))
            pic.fill((s, s, s, 255), special_flags=pygame.BLEND_RGBA_MULT)
            pic.fill((int(fog[0] * k), int(fog[1] * k), int(fog[2] * k), 0), special_flags=pygame.BLEND_RGBA_ADD)
            self.sprites[key] = pic
        return pic

    # ---- Octo's own tentacles ------------------------------------------------------------
    def _draw_tentacles(self, game, surf):
        p = game.player
        pal = gfx.OCTO_PAL[p.mood] if p.mood in gfx.OCTO_PAL else gfx.OCTO_PAL['blue']
        body, light, dark = pal['B'], pal['H'], pal['k']
        sucker = _mix(body, (255, 255, 255), 0.5)
        t = game.t
        moving = getattr(p, 'moving', False)
        bob = math.sin(p.walk_t * 0.32) * 4 if moving else math.sin(t * 0.05) * 1.5
        strike = p.attack_t / 10 if p.attack_t else 0.0
        mid = PLAY_W / 2
        for side in (-1, 1):
            lunge = strike if side == 1 else strike * 0.3
            sway = math.sin(t * 0.045 + side) * 3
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
