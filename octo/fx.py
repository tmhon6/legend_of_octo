"""Visual polish that makes the sea feel real: caustic light, soft shadows, depth shading,
impact rings, swim bubbles and elemental auras. All drawn in code."""
import math
import random

import pygame

from settings import PLAY_H, PLAY_W

_cache = {}


# ---------------------------------------------------------------------------- caustics
def _caustic_rows(s, phase, y0, y1):
    """Rows y0..y1 of a 64x64 tile of rippling light, like sunlight through waves on the sea floor."""
    for y in range(y0, y1):
        for x in range(64):
            v = (math.sin((x + phase * 3) * 0.29 + math.sin(y * 0.21 + phase) * 1.6) +
                 math.sin((y - phase * 2) * 0.33 + math.sin(x * 0.17 - phase) * 1.4))
            v = max(0.0, v - 1.15) * 30         # only the bright crests show
            s.set_at((x, y), (int(v * 0.8), int(v), int(v * 0.9)))


_caustic_job = None


def _caustic_build():
    tiles = []
    for i in range(8):
        s = pygame.Surface((64, 64))
        for y0 in range(0, 64, 8):                   # an eighth of a tile at a time
            _caustic_rows(s, i * math.tau / 8, y0, y0 + 8)
            yield False
        tiles.append(s)
    _cache['caustic'] = tiles
    yield True


def warm_caustics():
    """Make a little more of the light-ripple tiles (so the title screen can do it in the
    background). True once they're all ready."""
    global _caustic_job
    if 'caustic' in _cache:
        return True
    if _caustic_job is None:
        _caustic_job = _caustic_build()
    return next(_caustic_job)


def caustics(ps, cam, t):
    """Shimmering light patterns drifting over the sea floor."""
    while not warm_caustics():
        pass
    frames = _cache['caustic']
    tile = frames[(t // 9) % len(frames)]
    ox = -int(cam[0] * 0.9 + t * 0.15) % 64
    oy = -int(cam[1] * 0.9 + t * 0.1) % 64
    for y in range(oy - 64, PLAY_H, 64):
        for x in range(ox - 64, PLAY_W, 64):
            ps.blit(tile, (x, y), special_flags=pygame.BLEND_RGB_ADD)


# ---------------------------------------------------------------------------- shadows
def shadow(ps, rect, ox, oy, lift=0):
    """A soft oval shadow under something, falling a little to the south-east (the sun is in the
    north-west); lift raises the thing (flyers cast smaller, fainter shadows, farther off)."""
    w = max(8, rect.w + 4 - lift // 2)
    key = ('sh', w, lift > 0)
    img = _cache.get(key)
    if img is None:
        img = pygame.Surface((w, 7), pygame.SRCALPHA)
        a = 60 if lift else 92
        for i in range(4):                                   # (soft: darkest in the middle)
            pygame.draw.ellipse(img, (0, 8, 24, a * (i + 1) // 5), (i, int(i * 0.75), w - 2 * i, max(1, 7 - int(i * 1.5))))
        _cache[key] = img
    ps.blit(img, (rect.centerx - w // 2 + 2 + ox + lift // 4, rect.bottom - 3 + oy + lift))


# ---------------------------------------------------------------------------- on dry land
def _cloud_tile():
    """A tile of soft cloud shadows (dark where a cloud is overhead), 256 pixels a side; it tiles."""
    img = _cache.get('clouds')
    if img is None:
        n = 256
        rnd = random.Random(21)
        img = pygame.Surface((n, n), pygame.SRCALPHA)
        for _ in range(9):
            cx, cy = rnd.uniform(0, n), rnd.uniform(0, n)
            for _ in range(rnd.randint(4, 7)):
                w, h = rnd.uniform(40, 90), rnd.uniform(24, 50)
                x, y = cx + rnd.uniform(-40, 40), cy + rnd.uniform(-20, 20)
                for dx in (-n, 0, n):                       # (and wrapped round, so it tiles)
                    for dy in (-n, 0, n):
                        pygame.draw.ellipse(img, (10, 20, 40, 36), (int(x + dx - w / 2), int(y + dy - h / 2), int(w), int(h)))
        small = pygame.transform.smoothscale(img, (n // 8, n // 8))       # (very soft edges)
        img = _cache['clouds'] = pygame.transform.smoothscale(small, (n, n))
    return img


def cloud_shadows(ps, cam, t):
    """The shadows of clouds drifting over the land."""
    img = _cloud_tile()
    n = img.get_width()
    ox = -int(cam[0] * 0.5 + t * 0.12) % n                   # (clouds are high: they slide by slower)
    oy = -int(cam[1] * 0.5 + t * 0.05) % n
    for y in range(oy - n, PLAY_H, n):
        for x in range(ox - n, PLAY_W, n):
            ps.blit(img, (x, y))


def water_glints(ps, level, view, t, water='v'):
    """The sun glinting on water: little sparkles that come and go on the ponds and rivers in view."""
    from settings import TILE
    tiles = level.tiles
    x0, y0 = max(0, view.left // TILE), max(0, view.top // TILE)
    x1, y1 = min(level.w - 1, view.right // TILE), min(level.h - 1, view.bottom // TILE)
    for ty in range(y0, y1 + 1):
        row = tiles[ty]
        for tx in range(x0, x1 + 1):
            if row[tx] not in water:
                continue
            for k in range(2):
                seed = (tx * 92821 + ty * 68917 + k * 7919) & 0xffff
                phase = (t + seed) % 90
                if phase >= 14:                               # (each glint shows for 14 frames in 90)
                    continue
                gx = tx * TILE + (seed % 13) + 1 - view.x
                gy = ty * TILE + ((seed >> 4) % 13) + 1 - view.y
                b = 1.0 - abs(phase - 7) / 7.0
                c = (int(200 + 55 * b), int(220 + 35 * b), 255)
                ps.set_at((gx, gy), c)
                if b > 0.5:                                   # (at its brightest, a little star)
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        ps.set_at((gx + dx, gy + dy), (int(150 + 80 * b), int(180 + 60 * b), 255))


# ---------------------------------------------------------------------------- depth shading
def depth_vignette(ps, strength=1.0):
    """Edges fall away into deeper, darker water."""
    key = ('vig', round(strength, 2))
    img = _cache.get(key)
    if img is None:
        img = pygame.Surface((PLAY_W, PLAY_H), pygame.SRCALPHA)
        cx, cy = PLAY_W / 2, PLAY_H / 2
        for i in range(18):
            k = 1 - i / 18
            a = int(70 * strength * k * k)
            pygame.draw.rect(img, (0, 6, 24, a), (i * 2, i * 2, PLAY_W - i * 4, PLAY_H - i * 4), 2)
        # a little more gloom towards the bottom: deeper water
        grad = pygame.Surface((PLAY_W, PLAY_H // 3), pygame.SRCALPHA)
        for y in range(PLAY_H // 3):
            pygame.draw.line(grad, (0, 6, 24, int(28 * strength * y / (PLAY_H // 3))), (0, y), (PLAY_W, y))
        img.blit(grad, (0, PLAY_H - PLAY_H // 3))
        _cache[key] = img
    ps.blit(img, (0, 0))


# ---------------------------------------------------------------------------- effects
class ImpactRing:
    """A quick white ring + spray where a hit lands."""

    def __init__(self, x, y, big=False, col=(255, 255, 255)):
        self.x, self.y = x, y
        self.t = 0
        self.big = big
        self.col = col
        self.dead = False
        self.sparks = [(random.uniform(0, math.tau), random.uniform(1.2, 2.6)) for _ in range(6 if big else 4)]

    def update(self, game):
        self.t += 1
        if self.t > (14 if self.big else 9):
            self.dead = True

    def draw(self, surf, ox=0, oy=0):
        x, y = int(self.x + ox), int(self.y + oy)
        r = 3 + self.t * (2 if self.big else 1.4)
        a = max(0, 255 - self.t * (18 if self.big else 26))
        ring = pygame.Surface((int(r) * 2 + 4, int(r) * 2 + 4), pygame.SRCALPHA)
        pygame.draw.circle(ring, self.col + (a,), (int(r) + 2, int(r) + 2), int(r), 2 if self.t < 4 else 1)
        surf.blit(ring, (x - int(r) - 2, y - int(r) - 2))
        if self.t < 3:
            pygame.draw.circle(surf, (255, 255, 255), (x, y), 4 - self.t)
        for ang, sp in self.sparks:
            d = self.t * sp
            surf.set_at((int(x + math.cos(ang) * d), int(y + math.sin(ang) * d)), (255, 255, 230))


class SwimBubble:
    """A tiny bubble that wobbles up from Octo as he swims."""

    def __init__(self, x, y):
        self.x, self.y = x, y
        self.t = 0
        self.r = random.choice((1, 1, 2))
        self.ph = random.uniform(0, 6)
        self.dead = False

    def update(self, game):
        self.t += 1
        self.y -= 0.45
        self.x += math.sin(self.t * 0.2 + self.ph) * 0.25
        if self.t > 40:
            self.dead = True

    def draw(self, surf, ox=0, oy=0):
        x, y = int(self.x + ox), int(self.y + oy)
        pygame.draw.circle(surf, (200, 235, 255), (x, y), self.r, 1)
        if self.r > 1:
            surf.set_at((x - 1, y - 1), (255, 255, 255))


class AuraMote:
    """An elemental mote drifting off a fused form: frost sparkles, embers, sparks, glints..."""
    STYLE = {
        'freeze': ((210, 240, 255), (0, -0.25), 'spark'),
        'burn': ((255, 150, 60), (0, -0.55), 'dot'),
        'stun': ((255, 250, 150), (0, -0.3), 'star'),
        'heavy': ((170, 140, 100), (0, 0.35), 'dot'),
        'drain': ((255, 120, 170), (0, -0.35), 'heart'),
        'loot': ((255, 220, 90), (0, -0.25), 'spark'),
        'spark': ((255, 255, 130), (0, 0), 'zig'),
        'pull': ((230, 80, 80), (0, 0), 'dot'),
        'corrupt': ((255, 50, 220), (0, 0), 'glitch'),
    }

    def __init__(self, x, y, elem):
        self.x, self.y = x, y
        self.col, (self.vx, self.vy), self.kind = self.STYLE.get(elem, ((200, 200, 255), (0, -0.3), 'dot'))
        self.vx += random.uniform(-0.25, 0.25)
        self.t = 0
        self.life = random.randint(18, 30)
        self.dead = False

    def update(self, game):
        self.t += 1
        self.x += self.vx
        self.y += self.vy
        if self.t > self.life:
            self.dead = True

    def draw(self, surf, ox=0, oy=0):
        x, y = int(self.x + ox), int(self.y + oy)
        c = self.col
        if self.kind == 'spark':
            if (self.t // 3) % 2:
                surf.set_at((x, y), (255, 255, 255))
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    surf.set_at((x + dx, y + dy), c)
        elif self.kind == 'star':
            surf.set_at((x, y), c)
            surf.set_at((x + 1, y), c)
            surf.set_at((x, y + 1), c)
        elif self.kind == 'heart':
            for dx, dy in ((0, 0), (1, 0), (-1, -1), (2, -1), (0, 1), (1, 1)):
                surf.set_at((x + dx, y + dy), c)
        elif self.kind == 'glitch':                # Corrupted: little bars of static that jump about
            if self.t % 3 == 0:
                self.gx = random.randint(-2, 2)
            gx = x + getattr(self, 'gx', 0)
            pygame.draw.line(surf, c, (gx - 1, y), (gx + 1, y))
            surf.set_at((gx + 2, y), (60, 240, 255))
        elif self.kind == 'zig':
            pygame.draw.line(surf, c, (x - 2, y - 2), (x, y))
            pygame.draw.line(surf, c, (x, y), (x + 1, y - 3))
        else:
            surf.set_at((x, y), c)
            if self.t < self.life // 2:
                surf.set_at((x + 1, y), c)


def element_of(mood):
    import forms
    if forms.is_mega(mood):
        return forms.register_mega(mood)['elements'][0]
    if mood in forms.FUSIONS:
        return forms.FUSIONS[mood]['element']
    return {'magnet': 'pull', 'starry': 'loot', 'wobbly': 'stun', 'stony': 'heavy', 'clammy': None,
            'corrupt': 'corrupt'}.get(mood)
