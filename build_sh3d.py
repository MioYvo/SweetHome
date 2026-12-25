#!/usr/bin/env python3
"""Generate a Sweet Home 3D .sh3d project from the measured floor plan.

All coordinates are in floor-plan pixels (the reference image is 1440x1080)
and are converted to centimetres using S = 1.393 cm/px.
"""
import math, os, zipfile, html, struct, zlib
from collections import defaultdict

S = 1.393          # cm per floor-plan pixel (tuned so room areas match labels)
OX, OY = 227.0, 207.0
WALL_H = 280.0

def X(px): return (px - OX) * S
def Y(py): return (py - OY) * S
def f(v): return f"{v:.3f}".rstrip('0').rstrip('.')

# ---------------------------------------------------------------------------
# Walls
# ---------------------------------------------------------------------------
walls = []
def wall(x1, y1, x2, y2, thickness=12.0, height=WALL_H, accent=False):
    w = dict(id=f"wall{len(walls)}", x1=X(x1), y1=Y(y1), x2=X(x2), y2=Y(y2),
             thickness=thickness, height=height, accent=accent)
    walls.append(w)
    return w

# exterior walls (24 cm)
wall(236, 216, 475, 216, 24);   wall(475, 216, 475, 345, 24)
wall(475, 345, 578, 345, 24);   wall(578, 345, 578, 273, 24)
wall(578, 273, 856, 273, 24);   wall(856, 273, 856, 216, 24)
wall(856, 216, 1203, 216, 24);  wall(1203, 216, 1203, 510, 24)
wall(1203, 510, 1078, 510, 24); wall(1078, 510, 1078, 564, 24)
wall(1078, 564, 1115, 564, 24); wall(1115, 564, 1115, 864, 24)
wall(1115, 864, 578, 864, 24);  wall(578, 864, 578, 821, 24)
wall(578, 821, 346, 821, 24);   wall(346, 821, 346, 434.5, 24)
wall(346, 434.5, 236, 434.5, 24); wall(236, 434.5, 236, 216, 24)

# interior walls (12 cm, Bedroom C bottom 18 cm)
wall(578, 345, 578, 434.5, 12)      # central-left upper/lower stub
wall(578, 528.5, 578, 821, 12)      # living / bedroom B
wall(485, 528.5, 578, 528.5, 12)    # bedroom B top
wall(485, 434.5, 485, 591.5, 12)    # bath B right
wall(346, 591.5, 485, 591.5, 12)    # bath B bottom
wall(346, 434.5, 578, 434.5, 18)    # bedroom C bottom
wall(856, 388.5, 1078, 388.5, 12)   # corridor / bath A top
wall(986.5, 216, 986.5, 388.5, 12)  # kitchen left
wall(950.5, 388.5, 950.5, 564, 12)  # bath A left
wall(950.5, 564, 1078, 564, 12)     # bath A bottom / bedroom A top
wall(1078, 388.5, 1078, 510, 12)    # bath A right / kitchen
wall(860.5, 562.492, 950.5, 562.492, 12)    # bedroom A top-left
wall(860.5, 562.492, 860.5, 864, 12, accent=True)  # living / bedroom A (sage wall)

# Link walls whose endpoints meet exactly (unambiguous 2-wall corners)
pts = defaultdict(list)
for w in walls:
    pts[(round(w['x1'], 3), round(w['y1'], 3))].append((w['id'], 'start'))
    pts[(round(w['x2'], 3), round(w['y2'], 3))].append((w['id'], 'end'))
links = defaultdict(dict)
for pt, lst in pts.items():
    if len(lst) == 2:
        (a, aside), (b, bside) = lst
        links[a][aside] = b
        links[b][bside] = a

# ---------------------------------------------------------------------------
# Rooms and colour palette
# ---------------------------------------------------------------------------
# IKEA-led palette from 家装设计需求.md (3D approximations of current IKEA finishes)
WARM_WHITE = 'FFF5F3EF'   # IKEA white (BILLY / BESTÅ / MALM / PAX white)
OAK = 'FFD8CBB8'          # IKEA white-stained oak (HEMNES / BILLY stained oak effect)
SAGE = 'FF8E9C88'         # IKEA muted light-green textile (GUNNARED light green family)
CHARCOAL = 'FF3F4140'     # IKEA dark grey / anthracite (BESTÅ / METOD dark grey family)
METAL = 'FFB6B5B0'        # IKEA brushed steel / nickel handles and appliances
MIST = 'FF7F929B'         # IKEA grey-blue textile backup
TILE_WARM = 'FFEDE8DF'
FLOOR_BASE = 'FFA99C8A'
STONE_LIGHT = 'FFE4E1D9'  # IKEA light stone-effect worktop (SÄLJAN / EKBACKEN family)
JD_TOP = 'FFF1EDE4'       # JD Jingzao cream-white rock slab table top
JD_TAUPE = 'FFB8A58F'     # JD Jingzao greige upholstered dining chair
JD_BED_BEIGE = 'FFD6C1A5'   # JD 0-glue bed: warm cream/light-beige wood-look headboard & frame
JD_BEDSIDE_WHITE = 'FFF2ECE2'  # JD white two-drawer bedside table
FLOOR_TEX_FILE = 'floor_warm_wood_tile.png'
FLOOR_TEX_NAME = '暖灰哑光木纹砖'

# Walls sit slightly warmer/deeper than IKEA white so white furniture reads as a separate layer.
WALL_COLOR = 'FFE2DACB'   # warm greige-white so white cabinets read against walls
WALL_TOP_COLOR = 'FFD5CBB8'
WALL_ACCENT = SAGE

rooms = [
    ('宠物房', [(245,225),(466,225),(466,354),(573.6,354),(573.6,428),(245,428)], FLOOR_BASE, True, WARM_WHITE),
    ('卫生间B', [(355,441),(480.6,441),(480.6,587),(355,587)], FLOOR_BASE, True, WARM_WHITE),
    ('书房（电竞房）', [(355,596),(489.5,596),(489.5,533),(573.6,533),(573.6,812),(355,812)], FLOOR_BASE, True, WARM_WHITE),
    ('卫生间A', [(955,393),(1074,393),(1074,559.6),(955,559.6)], FLOOR_BASE, True, WARM_WHITE),
    ('厨房', [(991,225),(1194,225),(1194,501),(1082.4,501),(1082.4,384),(991,384)], FLOOR_BASE, True, WARM_WHITE),
    ('过道A', [(865,225),(982,225),(982,383.5),(865,383.5)], FLOOR_BASE, True, WARM_WHITE),
    ('过道B', [(865,393),(946,393),(946,568.4),(854.5,568.4),(854.5,470.5),(865,470.5)], FLOOR_BASE, True, WARM_WHITE),
    ('客厅', [(584.5,282),(865,282),(865,383.5),(856,383.5),(856,393),(865,393),(865,470.5),
              (854.5,470.5),(854.5,855),(584,855),(584,524),(491,524),(491,443),
              (584,443),(584,383.5)], FLOOR_BASE, True, WARM_WHITE),
    ('主卧', [(865,568.4),(1106,568.4),(1106,855),(865,855)], FLOOR_BASE, True, WARM_WHITE),
]

label_targets = {
    '宠物房': (360, 315), '卫生间B': (410, 510), '书房（电竞房）': (480, 650),
    '卫生间A': (985, 495), '厨房': (1090, 300), '过道A': (910, 310),
    '过道B': (890, 420), '客厅': (665, 545), '主卧': (912, 700),
}

def polygon_centroid(poly):
    a = cx = cy = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % len(poly)]
        cross = x1 * y2 - x2 * y1
        a += cross; cx += (x1 + x2) * cross; cy += (y1 + y2) * cross
    a *= 0.5
    return cx / (6 * a), cy / (6 * a), abs(a)

# ---------------------------------------------------------------------------
# Embedded resources (flat zip root; subfolders make SH3D content digests collide)
# ---------------------------------------------------------------------------
JAR = zipfile.ZipFile('/usr/share/java/sweethome3d/Furniture.jar')
SRC = 'com/eteks/sweethome3d/io/resources/'
resources = {}

def add_resource(filename, data):
    resources[filename] = data
    return filename

def catalog_res(name, ext):
    fn = f'{name}.{ext}'
    if fn not in resources:
        resources[fn] = JAR.read(SRC + fn)
    return fn

# ---------------------------------------------------------------------------
# Tiny PNG icon generator for the custom models (top-view plan symbols)
# ---------------------------------------------------------------------------
def _rgba(hexcolor):
    h = hexcolor.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)

def _dark(c, k=0.72):
    return (int(c[0] * k), int(c[1] * k), int(c[2] * k), 255)

class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.pix = bytearray(w * h * 4)

    def px(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 4
            self.pix[i:i + 4] = bytes(c)

    def rect(self, x0, y0, x1, y1, c):
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                self.px(x, y, c)

    def rrect(self, x0, y0, x1, y1, r, fill, outline=None):
        r = min(r, (x1 - x0) // 2, (y1 - y0) // 2)
        for y in range(y0, y1):
            for x in range(x0, x1):
                dx = dy = 0
                if x < x0 + r and y < y0 + r:
                    dx, dy = x0 + r - x, y0 + r - y
                elif x >= x1 - r and y < y0 + r:
                    dx, dy = x - (x1 - r - 1), y0 + r - y
                elif x < x0 + r and y >= y1 - r:
                    dx, dy = x0 + r - x, y - (y1 - r - 1)
                elif x >= x1 - r and y >= y1 - r:
                    dx, dy = x - (x1 - r - 1), y - (y1 - r - 1)
                if dx * dx + dy * dy <= r * r:
                    edge = outline and (x <= x0 + 1 or y <= y0 + 1 or x >= x1 - 2 or y >= y1 - 2 or
                                        (dx * dx + dy * dy >= (r - 2) * (r - 2) and dx and dy))
                    self.px(x, y, outline if edge else fill)

    def ellipse(self, cx, cy, rx, ry, fill, outline=None):
        for y in range(cy - ry, cy + ry + 1):
            for x in range(cx - rx, cx + rx + 1):
                d = ((x - cx) / max(1, rx)) ** 2 + ((y - cy) / max(1, ry)) ** 2
                if d <= 1.0:
                    self.px(x, y, fill)
        if outline:
            for y in range(cy - ry - 2, cy + ry + 3):
                for x in range(cx - rx - 2, cx + rx + 3):
                    d = ((x - cx) / max(1, rx)) ** 2 + ((y - cy) / max(1, ry)) ** 2
                    if 0.78 <= d <= 1.0:
                        self.px(x, y, outline)

    def png(self):
        raw = b''.join(b'\x00' + bytes(self.pix[y * self.w * 4:(y + 1) * self.w * 4])
                       for y in range(self.h))
        def chunk(tag, data):
            return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
        return (b'\x89PNG\r\n\x1a\n' +
                chunk(b'IHDR', struct.pack('>IIBBBBB', self.w, self.h, 8, 6, 0, 0, 0)) +
                chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))

def make_floor_texture():
    """Seamless warm-grey matte wood-grain tile texture (120 x 60 cm tile)."""
    W, H = 512, 256
    rows = 4
    bh = H // rows
    boards = [
        ((169, 156, 138), 148),
        ((176, 163, 145), 365),
        ((163, 150, 132), 246),
        ((171, 158, 140), 64),
    ]
    c = Canvas(W, H)
    tau = 2 * math.pi
    for y in range(H):
        bi = min(rows - 1, y // bh)
        ly = y - bi * bh
        (br, bg, bb), jx = boards[bi]
        for x in range(W):
            wave = math.sin(tau * x / W * 2 + bi * 1.9 + ly * 0.035) * 5.0
            wave += math.sin(tau * x / W * 5 + ly * 0.055 + bi * 2.7) * 2.0
            gy = ly + wave
            grain = math.sin(gy * 0.42 + bi * 1.3) * 4.0 + math.sin(gy * 0.17 + 0.6) * 3.0
            grain += math.sin(tau * x / W * 3 + gy * 0.21) * 1.2
            fibre = math.sin(gy * 1.15 + 2.2 * math.sin(tau * x / W + bi))
            if fibre > 0.93:
                grain -= 10.0 * (fibre - 0.93) / 0.07
            d = int(round(grain))
            r = max(0, min(255, br + d + 2))
            g = max(0, min(255, bg + d))
            b = max(0, min(255, bb + d - 2))
            if ly <= 1 or ly >= bh - 2:
                r, g, b = int(r * 0.72), int(g * 0.72), int(b * 0.72)
            elif ly == 2 or ly == bh - 3:
                r, g, b = min(255, r + 8), min(255, g + 8), min(255, b + 7)
            if x == jx:
                r, g, b = int(r * 0.72), int(g * 0.72), int(b * 0.72)
            elif x == (jx + 2) % W:
                r, g, b = min(255, r + 7), min(255, g + 7), min(255, b + 6)
            c.px(x, y, (r, g, b, 255))
    return c.png()

add_resource(FLOOR_TEX_FILE, make_floor_texture())

_ICON_CACHE = {}
def custom_icon(key):
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    c = Canvas(128, 128)
    if key.startswith('flat_'):
        col = _rgba(key[5:])
        c.rrect(4, 4, 124, 124, 10, col, _dark(col, 0.62))
        c.rrect(10, 10, 118, 118, 7, col, _dark(col, 0.82))
    elif key.startswith('disc_'):
        col = _rgba(key[5:])
        c.ellipse(64, 64, 60, 60, col, _dark(col, 0.6))
        c.ellipse(64, 64, 48, 48, col, _dark(col, 0.82))
    elif key == 'rug_sage':
        c.rrect(2, 2, 126, 126, 5, _rgba('#8e9c88'), _rgba('#647b64'))
        c.rrect(12, 12, 116, 116, 3, _rgba('#f5f3ef'), _rgba('#cfc8bb'))
        for y in range(18, 112, 12):
            c.rect(20, y, 108, y + 4, _rgba('#c9d2c4'))
    elif key == 'rug_inner':
        c.rrect(4, 4, 124, 124, 4, _rgba('#f5f3ef'), _rgba('#b8c1b4'))
        for y in range(16, 116, 16):
            c.rect(16, y, 112, y + 6, _rgba('#c9d2c4'))
    elif key == 'wood':
        c.rrect(4, 4, 124, 124, 4, _rgba('#d8cbb8'), _rgba('#b9aa93'))
        for x in range(16, 120, 22):
            c.rect(x, 8, x + 2, 120, _rgba('#c4b59f'))
    elif key == 'tv_slat':
        c.rect(4, 4, 124, 124, _rgba('#b2936a'))
        for x in range(8, 124, 16):
            c.rect(x, 4, x + 8, 124, _rgba('#d8cbb8'))
    elif key == 'tv_slat_white':
        c.rect(4, 4, 124, 124, _rgba('#d3ccc0'))
        for x in range(8, 124, 16):
            c.rect(x, 4, x + 8, 124, _rgba('#f5f3ef'))
    elif key == 'gaming_desk':
        wood = _rgba('#d8cbb8'); edge = _rgba('#b9aa93'); dark = _rgba('#3f4140')
        c.rrect(4, 4, 124, 124, 4, wood, edge)
        c.rect(4, 117, 124, 124, edge)
        # charcoal gaming desk mat
        c.rrect(62, 18, 117, 108, 5, _rgba('#3f4140'), _rgba('#222528'))
        # cable grommet
        c.ellipse(23, 24, 9, 9, dark, _rgba('#17181a'))
        c.rect(12, 112, 54, 115, _rgba('#b7a58d'))
    elif key == 'titan_desk_frame':
        steel = _rgba('#2c2f33'); edge = _rgba('#17191c')
        c.rrect(4, 4, 124, 124, 4, steel, edge)
        for x in (15, 108):
            c.rect(x - 4, 8, x + 4, 118, edge)
            c.rect(x - 2, 12, x + 2, 114, steel)
    elif key == 'titan_desk_top':
        base = _rgba('#1d2024'); edge = _rgba('#0d0f11')
        c.rrect(2, 2, 126, 126, 4, base, edge)
        for y in range(6, 122, 2):
            for x in range(6, 122, 2):
                if ((x // 2 + y // 2) % 2) == 0:
                    c.rect(x, y, x + 2, y + 2, _rgba('#282c31'))
        # thin front edge / two cable pass-throughs
        c.rect(6, 119, 122, 123, edge)
        c.ellipse(30, 24, 4, 4, edge)
        c.ellipse(98, 24, 4, 4, edge)
    elif key == 'corner_cabinet':
        wood = _rgba('#d8cbb8'); edge = _rgba('#b9aa93'); dark = _rgba('#3f4140')
        c.rrect(4, 4, 124, 124, 5, wood, edge)
        c.rrect(12, 12, 116, 104, 3, _rgba('#ded2c0'), _rgba('#b9aa94'))
        c.rect(4, 112, 124, 124, edge)
        c.rect(4, 112, 124, 116, _rgba('#8d806d'))
        # front handles
        c.rect(50, 104, 55, 114, dark)
        c.rect(73, 104, 78, 114, dark)
    elif key == 'cat_villa':
        wood = _rgba('#d8cbb8'); edge = _rgba('#b9aa93'); dark = _rgba('#6b5a45')
        c.rrect(4, 4, 124, 124, 4, wood, edge)
        for y in (46, 88):
            c.rect(8, y, 120, y + 4, edge)
        c.rect(62, 8, 66, 46, edge); c.rect(34, 50, 38, 88, edge); c.rect(62, 92, 66, 120, edge)
        c.rect(10, 12, 60, 42, _rgba('#e9e3d8')); c.rect(68, 54, 118, 84, _rgba('#e9e3d8')); c.rect(10, 94, 58, 118, _rgba('#e9e3d8'))
    elif key == 'cat_tree':
        beige = _rgba('#d8cbb8'); dark = _rgba('#b9aa93'); soft = _rgba('#8e9c88')
        c.rrect(12, 12, 116, 116, 10, _rgba('#e6dfd3'), _rgba('#b8ad9d'))
        c.ellipse(46, 46, 18, 18, beige, dark)
        c.ellipse(86, 58, 17, 17, beige, dark)
        c.ellipse(42, 88, 16, 16, beige, dark)
        c.ellipse(88, 94, 18, 18, beige, dark)
        c.ellipse(86, 58, 8, 8, soft, dark)
        c.ellipse(46, 46, 8, 8, soft, dark)
        for x, y in ((60, 70), (72, 36), (34, 68), (100, 76)):
            c.ellipse(x, y, 5, 5, dark)
    elif key == 'litter_tray':
        c.rrect(6, 10, 122, 118, 8, _rgba('#3f4140'), _rgba('#1f2225'))
        c.rrect(15, 20, 113, 108, 6, _rgba('#e6dccb'), _rgba('#c2b49d'))
        for x in range(24, 108, 14):
            for y in range(28, 102, 16):
                c.ellipse(x, y, 3, 3, _rgba('#d2c4ae'))
    elif key == 'scratch_board':
        c.rrect(4, 8, 124, 120, 6, _rgba('#b7a58d'), _rgba('#80715e'))
        c.rrect(14, 20, 114, 108, 4, _rgba('#d9cbb7'), _rgba('#b7a58d'))
        for y in range(28, 104, 10):
            c.rect(22, y, 106, y + 3, _rgba('#c3b29b'))
    elif key in ('vanity', 'vanity_dark'):
        dark = key == 'vanity_dark'
        cab = _rgba('#3f4140') if dark else _rgba('#d8cbb8')
        edge = _rgba('#17191b') if dark else _rgba('#b9aa93')
        mid = _rgba('#3f4448') if dark else _rgba('#b7a58d')
        c.rrect(4, 4, 124, 124, 4, cab, edge)
        c.rect(62, 8, 66, 120, mid)
        c.ellipse(64, 60, 42, 30, _rgba('#f5f3ef'), _rgba('#cfc8bb'))
        c.ellipse(78, 48, 4, 8, _rgba('#b6b5b0'))
    elif key == 'aircon':
        c.rrect(6, 34, 122, 94, 12, _rgba('#f5f3ef'), _rgba('#c4bfb4'))
        for y in (48, 56, 64, 72, 80):
            c.rect(18, y, 110, y + 4, _rgba('#3f4140'))
        c.rect(18, 90, 110, 94, _rgba('#cfc8bb'))
    elif key == 'coffee_machine':
        c.rrect(8, 8, 120, 120, 12, _rgba('#3f4140'), _rgba('#1c1e20'))
        c.rrect(22, 16, 106, 54, 6, _rgba('#b6b5b0'), _rgba('#7d848a'))
        c.ellipse(64, 88, 22, 20, _rgba('#f5f3ef'), _rgba('#c4bfb4'))
    elif key == 'water_dispenser':
        # compact tea-bar water dispenser: warm-white body, metal accents, two taps
        c.rrect(22, 24, 106, 120, 10, _rgba('#f5f3ef'), _rgba('#b8b0a2'))
        c.rrect(32, 8, 96, 38, 8, _rgba('#b6b5b0'), _rgba('#7d848a'))
        c.rect(34, 72, 94, 80, _rgba('#cfc8bb'))
        c.rect(40, 78, 48, 102, _rgba('#3f4140'))
        c.rect(78, 78, 86, 102, _rgba('#3f4140'))
        c.rrect(36, 104, 92, 118, 4, _rgba('#b6b5b0'), _rgba('#7d848a'))
    elif key == 'tea_machine':
        # tea station: charcoal base, brushed-metal kettle, warm-white cups
        c.rrect(8, 58, 120, 118, 8, _rgba('#3f4140'), _rgba('#1c1e20'))
        c.rrect(28, 14, 98, 78, 12, _rgba('#b6b5b0'), _rgba('#7d848a'))
        c.rrect(46, 2, 80, 18, 5, _rgba('#3f4140'), _rgba('#1c1e20'))
        c.rect(98, 34, 112, 42, _rgba('#b6b5b0'))
        c.rrect(14, 84, 42, 108, 5, _rgba('#f5f3ef'), _rgba('#c4bfb4'))
        c.rrect(58, 86, 84, 108, 5, _rgba('#8e9c88'), _rgba('#667d66'))
    elif key == 'rice_cooker':
        c.rrect(12, 28, 116, 118, 12, _rgba('#f5f3ef'), _rgba('#b8b0a2'))
        c.rrect(22, 14, 106, 46, 10, _rgba('#b6b5b0'), _rgba('#7d848a'))
        c.rrect(46, 48, 96, 78, 4, _rgba('#3f4140'), _rgba('#1c1e20'))
        c.rect(28, 108, 100, 114, _rgba('#cfc8bb'))
    elif key == 'microwave':
        c.rrect(4, 14, 124, 114, 8, _rgba('#b6b5b0'), _rgba('#7d848a'))
        c.rrect(14, 24, 96, 104, 4, _rgba('#3f4140'), _rgba('#1c1e20'))
        c.rect(102, 28, 114, 100, _rgba('#3f4140'))
        c.rect(105, 40, 111, 62, _rgba('#cfc8bb'))
    elif key in ('alex_desk_l', 'alex_desk_r'):
        white = _rgba('#f5f3ef'); edge = _rgba('#c9c2b6'); dark = _rgba('#3f4140')
        c.rrect(2, 2, 126, 126, 3, white, edge)
        x0, x1 = (5, 43) if key.endswith('_l') else (85, 123)
        c.rrect(x0, 8, x1, 116, 2, _rgba('#ece8df'), edge)
        for y in (16, 42, 68, 94):
            c.rect(x0 + 4, y, x1 - 4, y + 2, edge)
        lx = 108 if key.endswith('_l') else 20
        c.rect(lx - 6, 18, lx + 6, 116, edge)
    elif key == 'besta_storage':
        white = _rgba('#f5f3ef'); edge = _rgba('#c9c2b6'); glass = _rgba('#d9e0e2'); oak = _rgba('#d8cbb8')
        c.rrect(4, 4, 124, 124, 3, white, edge)
        c.rect(4, 4, 124, 18, oak)
        c.rrect(12, 24, 60, 116, 2, glass, edge)
        c.rrect(68, 24, 116, 116, 2, glass, edge)
        c.rect(61, 24, 67, 116, edge)
    elif key == 'eket':
        c.rrect(10, 4, 118, 124, 4, _rgba('#f5f3ef'), _rgba('#c9c2b6'))
        c.rrect(18, 16, 110, 112, 2, _rgba('#ece8df'), _rgba('#c9c2b6'))
        c.rect(94, 54, 100, 74, _rgba('#3f4140'))
    elif key == 'hemnes_daybed':
        white = _rgba('#f5f3ef'); edge = _rgba('#c9c2b6'); sage = _rgba('#8e9c88')
        c.rrect(22, 2, 124, 126, 5, white, edge)
        c.rect(22, 2, 36, 126, edge)
        c.rrect(42, 8, 114, 120, 3, sage, _rgba('#647b64'))
        c.rrect(52, 12, 104, 38, 6, white, edge)
        c.rrect(52, 44, 104, 70, 6, white, edge)
        for y in (78, 96, 112):
            c.rect(40, y, 116, y + 2, _rgba('#b9aa93'))
    elif key == 'blank':
        # transparent plan icon for composite/modeled sub-parts
        pass
    elif key == 'jd_bed':
        wood = _rgba('#d6c1a5'); edge = _rgba('#aa9478'); white = _rgba('#f5f3ef')
        c.rrect(10, 2, 118, 126, 4, wood, edge)
        c.rrect(18, 8, 110, 122, 3, white, edge)
        c.rrect(22, 12, 62, 32, 5, _rgba('#ffffff'), _rgba('#c9c2b6'))
        c.rrect(66, 12, 106, 32, 5, _rgba('#ffffff'), _rgba('#c9c2b6'))
        c.rect(18, 86, 110, 122, _rgba('#8e9c88'))
        c.rect(10, 2, 118, 10, edge)
    elif key == 'jd_bedside':
        white = _rgba('#f2ece2'); edge = _rgba('#c6bba9'); dark = _rgba('#3f4140')
        c.rrect(18, 22, 110, 108, 10, white, edge)
        c.rect(18, 96, 30, 106, dark); c.rect(98, 96, 110, 106, dark)
        c.rect(22, 50, 106, 52, edge)
        c.rrect(34, 60, 94, 74, 3, _rgba('#faf7f0'), edge)
    elif key == 'jd_wardrobe5':
        white = _rgba('#f8f7f3'); edge = _rgba('#c9c2b6'); seam = _rgba('#b7afa2')
        c.rrect(4, 4, 124, 124, 3, white, edge)
        # five 40 cm columns; left column has three lower drawers + upper door
        for x0, x1 in ((6, 27), (29, 50), (52, 73), (75, 96), (98, 122)):
            if x0 == 6:
                c.rrect(x0, 6, x1, 75, 1, _rgba('#f2f0ea'), edge)
                for yy in (77, 92, 107):
                    c.rrect(x0, yy, x1, yy + 13, 1, _rgba('#f4f2ec'), seam)
                c.rect(x0 + 9, 83, x0 + 11, 94, seam)
                c.rect(x0 + 9, 98, x0 + 11, 109, seam)
                c.rect(x0 + 9, 113, x0 + 11, 120, seam)
            else:
                c.rrect(x0, 6, x1, 122, 1, _rgba('#f2f0ea'), edge)
                c.rect(x1 - 3, 58, x1 - 1, 70, seam)
    elif key == 'malm_bed':
        white = _rgba('#f5f3ef'); edge = _rgba('#c9c2b6'); sage = _rgba('#8e9c88')
        c.rrect(10, 2, 118, 126, 4, white, edge)
        c.rect(10, 2, 118, 16, edge)
        c.rrect(16, 18, 112, 120, 4, _rgba('#fbfaf7'), edge)
        c.rrect(20, 24, 62, 48, 6, _rgba('#ffffff'), edge)
        c.rrect(66, 24, 108, 48, 6, _rgba('#ffffff'), edge)
        c.rect(16, 84, 112, 120, sage)
    elif key == 'malm_dresser':
        white = _rgba('#f5f3ef'); edge = _rgba('#c9c2b6'); dark = _rgba('#3f4140')
        c.rrect(4, 12, 124, 116, 3, white, edge)
        for x0, x1 in ((10, 61), (67, 118)):
            for y0, y1 in ((18, 45), (51, 78), (84, 110)):
                c.rrect(x0, y0, x1, y1, 2, _rgba('#ece8df'), edge)
                c.rect(x0 + 20, y0 + 10, x0 + 30, y0 + 14, dark)
    elif key == 'kivik':
        sage = _rgba('#8e9c88'); edge = _rgba('#647b64'); light = _rgba('#a8b7a2')
        c.rrect(2, 6, 126, 122, 8, sage, edge)
        c.rect(2, 6, 126, 22, edge)
        c.rect(2, 6, 16, 122, edge); c.rect(112, 6, 126, 122, edge)
        for x in (20, 62, 94):
            c.rrect(x, 26, x + 11, 118, 4, light, edge)
    elif key in ('billy', 'billy120'):
        white = _rgba('#f5f3ef'); edge = _rgba('#c9c2b6'); glass = _rgba('#d9e0e2')
        n = 1 if key == 'billy' else 3
        c.rrect(4, 4, 124, 124, 3, white, edge)
        w = 120 / n
        for i in range(n):
            x0 = int(round(4 + i * w)); x1 = int(round(4 + (i + 1) * w))
            c.rrect(x0 + 4, 10, x1 - 4, 118, 1, glass, edge)
            c.rect(x0 + 4, 58, x1 - 4, 60, edge)
    elif key == 'frotorp':
        dark = _rgba('#3f4140'); rim = _rgba('#1f2225'); top = _rgba('#66696a')
        c.ellipse(2, 2, 126, 126, dark, rim)
        c.ellipse(16, 16, 112, 112, top, rim)
        c.ellipse(38, 38, 90, 90, _rgba('#8b9092'), rim)
    elif key == 'lisabo':
        oak = _rgba('#d8cbb8'); edge = _rgba('#b9aa93'); dark = _rgba('#8d806d')
        c.ellipse(2, 2, 126, 126, oak, edge)
        c.ellipse(14, 14, 114, 114, _rgba('#e2d5c1'), edge)
        for x1, y1, x2, y2 in ((20, 64, 108, 64), (64, 20, 64, 108), (32, 32, 96, 96)):
            c.rect(min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2), edge)
        c.ellipse(50, 50, 78, 78, oak, edge)
    elif key == 'pegboard_wood':
        wood = _rgba('#d8cbb8'); edge = _rgba('#b9aa93')
        c.rrect(4, 4, 124, 124, 4, wood, edge)
        for y in range(16, 120, 18):
            for x in range(16, 120, 18):
                c.ellipse(x, y, 3, 3, _rgba('#8d806d'))
    elif key == 'folding_door':
        # PD sliding-folding door plan symbol (local +x south, +y corridor side).
        wall = _rgba('#f5f3ef'); wood = _rgba('#d8cbb8'); edge = _rgba('#b9aa93'); dark = _rgba('#3f4140')
        # clear 78 cm opening on the north/left side; leaves park south/right
        c.rect(4, 43, 98, 61, wall)
        c.rect(4, 43, 98, 45, edge); c.rect(4, 59, 98, 61, edge)
        c.rect(4, 43, 6, 61, edge); c.rect(96, 43, 98, 61, edge)
        # top track is on the corridor (+y) side of the wall
        c.rrect(4, 62, 124, 68, 2, dark, _rgba('#17191b'))
        # four folded leaves parked south against the wall
        for x0, x1, y0, y1 in ((101, 106, 65, 87), (107, 112, 67, 89),
                               (113, 118, 65, 87), (119, 124, 67, 89)):
            c.rrect(x0, y0, x1, y1, 1, wood, edge)
        c.rect(4, 90, 124, 92, dark)   # floor guide
    elif key == 'robot':
        c.rrect(18, 24, 110, 104, 10, _rgba('#f4f4f2'), _rgba('#9fa3a5'))
        c.rect(26, 46, 102, 54, _rgba('#2f3235'))
        c.ellipse(52, 88, 22, 20, _rgba('#3a3e42'), _rgba('#17191b'))
        c.ellipse(52, 88, 8, 8, _rgba('#d9dcde'))
    elif key == 'pegboard':
        c.rrect(4, 4, 124, 124, 4, _rgba('#8e9c88'), _rgba('#647b64'))
        for y in range(16, 120, 18):
            for x in range(16, 120, 18):
                c.ellipse(x, y, 3, 3, _rgba('#4c614d'))
    elif key == 'bottle':
        c.ellipse(64, 64, 44, 44, _rgba('#9c6b32'), _rgba('#5d3f1c'))
        c.ellipse(64, 64, 20, 20, _rgba('#c6924f'))
    elif key == 'wall_art':
        c.rrect(4, 4, 124, 124, 3, _rgba('#f0e9dc'), _rgba('#8f8170'))
        c.rect(18, 18, 110, 110, _rgba('#a9b7a4'))
    else:
        c.rrect(6, 6, 122, 122, 8, _rgba('#c9c2b6'), _rgba('#898378'))
    fn = f'custom_icon_{key}.png'
    add_resource(fn, c.png())
    _ICON_CACHE[key] = fn
    return fn

def flat_icon(hexcolor):
    return custom_icon('flat_' + hexcolor.lstrip('#'))

def disc_icon(hexcolor):
    return custom_icon('disc_' + hexcolor.lstrip('#'))

# ---------------------------------------------------------------------------
# OBJ mesh generator for custom pieces (centimetre units, Y up, +Z front)
# ---------------------------------------------------------------------------
class Mesh:
    def __init__(self):
        self.v = []
        self.f = []

    def box(self, x0, x1, y0, y1, z0, z1):
        b = len(self.v)
        self.v += [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                   (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
        self.f += [(b + 3, b + 2, b + 1, b + 0),  # -z
                   (b + 4, b + 5, b + 6, b + 7),  # +z
                   (b + 4, b + 7, b + 3, b + 0),  # -x
                   (b + 5, b + 1, b + 2, b + 6),  # +x
                   (b + 2, b + 3, b + 7, b + 6),  # +y
                   (b + 0, b + 1, b + 5, b + 4)]  # -y

    def cyl(self, cx, cz, r, y0, y1, n=16):
        cb = len(self.v)
        self.v.append((cx, y0, cz))            # bottom center
        bt = cb + 1
        for i in range(n):
            a = 2 * math.pi * i / n
            self.v.append((cx + r * math.cos(a), y0, cz + r * math.sin(a)))
        ct = len(self.v)
        self.v.append((cx, y1, cz))            # top center
        tt = ct + 1
        for i in range(n):
            a = 2 * math.pi * i / n
            self.v.append((cx + r * math.cos(a), y1, cz + r * math.sin(a)))
        for i in range(n):
            j = (i + 1) % n
            b_i, b_j = bt + i, bt + j
            t_i, t_j = tt + i, tt + j
            # sides
            self.f.append((b_i, t_i, t_j, b_j))
            # bottom (-y)
            self.f.append((cb, b_i, b_j))
            # top (+y)
            self.f.append((ct, t_j, t_i))

    def obj(self):
        lines = ['# generated for Sweet Home 3D']
        lines += [f'v {x:.4f} {y:.4f} {z:.4f}' for x, y, z in self.v]
        lines += ['f ' + ' '.join(str(i + 1) for i in face) for face in self.f]
        return '\n'.join(lines) + '\n'

def add_beam_x(m, x0, x1, y0, z0, y1, z1, width):
    """Rectangular bar between (y0,z0)-(y1,z1), extruded along X."""
    dy, dz = y1 - y0, z1 - z0
    length = math.hypot(dy, dz)
    ny, nz = -dz / length * width / 2.0, dy / length * width / 2.0
    corners = [(y0 + ny, z0 + nz), (y0 - ny, z0 - nz),
               (y1 - ny, z1 - nz), (y1 + ny, z1 + nz)]
    base = len(m.v)
    for x in (x0, x1):
        for yy, zz in corners:
            m.v.append((x, yy, zz))
    m.f += [(base + 3, base + 2, base + 1, base + 0),
            (base + 4, base + 5, base + 6, base + 7),
            (base + 4, base + 7, base + 3, base + 0),
            (base + 5, base + 1, base + 2, base + 6),
            (base + 2, base + 3, base + 7, base + 6),
            (base + 0, base + 1, base + 5, base + 4)]

def rot_box(m, cx, cz, angle, x0, x1, y0, y1, z0, z1):
    """Axis-aligned box rotated around the vertical axis and translated to (cx, cz)."""
    c, s = math.cos(angle), math.sin(angle)
    pts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    base = len(m.v)
    for x, y, z in pts:
        m.v.append((cx + x * c + z * s, y, cz - x * s + z * c))
    m.f += [(base + 3, base + 2, base + 1, base + 0),
            (base + 4, base + 5, base + 6, base + 7),
            (base + 4, base + 7, base + 3, base + 0),
            (base + 5, base + 1, base + 2, base + 6),
            (base + 2, base + 3, base + 7, base + 6),
            (base + 0, base + 1, base + 5, base + 4)]

def make_custom_models():
    models = {}

    m = Mesh(); m.box(-0.5, 0.5, 0, 1, -0.5, 0.5)
    models['prim_box'] = (m.obj(), 'flat_#c9c2b6')
    m = Mesh(); m.cyl(0, 0, 0.5, 0, 1)
    models['prim_cyl'] = (m.obj(), 'disc_#c9c2b6')

    # TV feature wall: 180 x 4 x 230, vertical slats on a base board
    m = Mesh()
    m.box(-90, 90, 0, 230, -2, -0.7)
    for i in range(-8, 9):
        cx = i * 10
        m.box(cx - 3, cx + 3, 0, 230, -0.7, 2)
    models['tv_slat_wall'] = (m.obj(), 'tv_slat')

    # floating vanity carcass: 78 x 44 x 52, doors on +Z front
    m = Mesh()
    m.box(-39, 39, 0, 52, -22, 18)
    m.box(-38.5, -1, 1, 51, 18, 22)
    m.box(1, 38.5, 1, 51, 18, 22)
    models['vanity_cabinet'] = (m.obj(), 'vanity')

    # open-front appliance niche: 60 x 58 x 86
    m = Mesh()
    m.box(-30, 30, 0, 86, -29, -27)
    m.box(-30, -27, 0, 86, -29, 29)
    m.box(27, 30, 0, 86, -29, 29)
    m.box(-30, 30, 83, 86, -29, 29)
    m.box(-30, 30, 0, 3, -29, 29)
    models['appliance_niche'] = (m.obj(), 'flat_#dfc7a1')

    # single gaming desk: 120 x 60 x 77 (top on four legs, rear stretcher)
    m = Mesh()
    m.box(-60, 60, 73, 77, -30, 30)
    for cx in (-56, 56):
        for cz in (-26, 26):
            m.box(cx - 2.5, cx + 2.5, 0, 73, cz - 2.5, cz + 2.5)
    m.box(-56, 56, 12, 17, -28, -24)
    models['gaming_desk'] = (m.obj(), 'gaming_desk')

    # small corner cabinet: 50 x 30 x 88, two doors + handles on +Z front
    m = Mesh()
    m.box(-25, 25, 5, 84, -14, 14)
    m.box(-25.5, 25.5, 84, 88, -15, 15)
    for cx in (-21, 21):
        for cz in (-10, 10):
            m.box(cx - 1.5, cx + 1.5, 0, 5, cz - 1.5, cz + 1.5)
    m.box(-25, -0.5, 7, 82, 14, 15.5)
    m.box(0.5, 25, 7, 82, 14, 15.5)
    m.box(-4, -2, 52, 66, 15.5, 17)
    m.box(2, 4, 52, 66, 15.5, 17)
    models['corner_cabinet'] = (m.obj(), 'corner_cabinet')

    # cat villa: 110 x 55 x 175, open front, 3 levels with dividers
    m = Mesh()
    m.box(-55, 55, 0, 3, -27.5, 27.5)
    m.box(-55, -52, 3, 171, -27.5, 27.5)
    m.box(52, 55, 3, 171, -27.5, 27.5)
    m.box(-55, 55, 3, 171, -27.5, -25)
    m.box(-55, 55, 171, 175, -27.5, 27.5)
    m.box(-52, 52, 58, 61, -25, 27.5)
    m.box(-52, 52, 113, 116, -25, 27.5)
    m.box(-1.5, 1.5, 3, 58, -25, 22)
    m.box(-1.5, 1.5, 61, 113, -25, 22)
    m.box(-1.5, 1.5, 116, 171, -25, 20)
    models['cat_villa'] = (m.obj(), 'cat_villa')

    # cat tree: 55 x 55 x 170 with sisal posts, platforms, top post
    m = Mesh()
    m.box(-27.5, 27.5, 0, 6, -27.5, 27.5)
    for cx, cz, h in ((-15, -10, 170), (14, -10, 120), (-8, 13, 92), (16, 14, 66)):
        m.cyl(cx, cz, 5.5, 6, h, 14)
    m.box(-27, 11, 34, 38, -20, 16)    # platform A
    m.box(-8, 26, 70, 74, -12, 22)     # platform B
    m.box(-26, 6, 104, 108, -6, 24)    # platform C
    m.box(-14, 24, 142, 146, -22, 12)  # platform D (top)
    models['cat_tree'] = (m.obj(), 'cat_tree')

    # litter tray: 55 x 42 x 16, open front, low threshold
    m = Mesh()
    m.box(-27.5, 27.5, 0, 2, -21, 21)
    m.box(-27.5, 27.5, 2, 16, -21, -19)
    m.box(-27.5, -25.5, 2, 12, -19, 19)
    m.box(25.5, 27.5, 2, 12, -19, 19)
    m.box(-27.5, 27.5, 2, 4.5, 19, 21)
    models['litter_tray'] = (m.obj(), 'litter_tray')

    # scratching board: 65 x 28 x 8
    m = Mesh()
    m.box(-32.5, 32.5, 0, 2, -14, 14)
    m.box(-28, 28, 2, 8, -11, 11)
    models['scratch_board'] = (m.obj(), 'scratch_board')

    # standing air conditioner: 36 x 34 x 178
    m = Mesh()
    m.box(-18, 18, 0, 172, -17, 17)
    m.box(-17, 17, 172, 178, -16, 16)
    models['aircon'] = (m.obj(), 'aircon')

    # coffee machine: 26 x 26 x 34
    m = Mesh()
    m.box(-13, 13, 0, 30, -13, 13)
    m.box(-11, 11, 30, 34, -10, 10)
    models['coffee_machine'] = (m.obj(), 'coffee_machine')

    # wall-mounted split air conditioner: 80 x 20 x 28, back at -Z, front at +Z
    m = Mesh()
    m.box(-40, 40, 0, 28, -10, 7)
    m.box(-36, 36, 0, 6, 7, 10)
    models['aircon_wall'] = (m.obj(), 'aircon')

    # compact water dispenser for the tea bar: 28 x 26 x 64
    m = Mesh()
    m.box(-14, 14, 0, 46, -13, 13)
    m.box(-11, 11, 46, 64, -10, 10)
    m.box(-9, 9, 0, 4, 13, 15)
    m.box(-3, 3, 22, 32, 13, 14.5)
    m.box(4, 10, 22, 32, 13, 14.5)
    models['water_dispenser'] = (m.obj(), 'water_dispenser')

    # tea machine with kettle: 26 x 22 x 30
    m = Mesh()
    m.box(-13, 13, 0, 8, -11, 11)
    m.box(-8, 8, 8, 26, -7, 7)
    m.box(-3, 3, 26, 30, -3, 3)
    m.box(8, 12, 18, 22, -2, 2)
    m.box(-13, 13, 8, 16, 11, 13)
    models['tea_machine'] = (m.obj(), 'tea_machine')

    # rice cooker: 26 x 26 x 28
    m = Mesh()
    m.box(-13, 13, 0, 20, -13, 13)
    m.box(-11, 11, 20, 27, -11, 11)
    m.box(-4, 4, 27, 28, -4, 4)
    m.box(-6, 6, 15, 19, 13, 14)
    models['rice_cooker'] = (m.obj(), 'rice_cooker')

    # Corridor-side sliding-folding door (open state), model bbox 101 x 33 x 208.5.
    # Doorway-local coords: x[-39,39] opening, z[-6,27] frame back to fold stack front.
    # Leaves now park SOUTH (positive local x, toward the corridor/B side) so the
    # stack clears the entry shoe cabinet and west-wall mirror.  Shift x - 11.5
    # (101 wide), z - 10.5 (33 deep) to centre the bounding box.
    m = Mesh()
    def fold_box(x0, x1, y0, y1, z0, z1):
        m.box(x0 - 11.5, x1 - 11.5, y0, y1, z0 - 10.5, z1 - 10.5)
    for x0, x1 in ((-39, -35), (35, 39)):          # jamb posts
        fold_box(x0, x1, 0, 208.5, -6, 7)
    fold_box(-39, 39, 202, 208.5, -6, 7)          # frame header
    fold_box(-39, 62, 205, 208.5, 7, 13)          # corridor-side sliding top track
    fold_box(-39, 62, 0, 0.8, 7, 9.5)             # floor guide
    # four leaves 19.2 cm wide folded parallel to the opening, parked south
    for x0, x1, z0, z1 in ((43.1, 46.9, 7.0, 26.2),
                           (47.8, 51.6, 7.8, 27.0),
                           (52.5, 56.3, 7.0, 26.2),
                           (57.2, 61.0, 7.8, 27.0)):
        fold_box(x0, x1, 1.5, 202, z0, z1)
    # hinge blocks at the three folds
    for y0 in (34, 104, 174):
        fold_box(46.6, 48.2, y0, y0 + 6, 25.2, 27.0)
        fold_box(51.3, 52.9, y0, y0 + 6, 7.0, 8.8)
        fold_box(56.0, 57.6, y0, y0 + 6, 25.2, 27.0)
    models['folding_door'] = (m.obj(), 'folding_door')

    # robot vacuum charging dock: 26 x 16 x 34
    m = Mesh()
    m.box(-13, 13, 0, 34, -8, 8)
    m.box(-9, 9, 28, 34, 8, 9)
    models['robot_dock'] = (m.obj(), 'robot')

    # IKEA LAGKAPTEN/ALEX desk: 120 x 60 x 73, top white, ALEX pedestal left/right
    for key, side in (('ikea_alex_desk_l', -1), ('ikea_alex_desk_r', 1)):
        m = Mesh()
        m.box(-60, 60, 70, 73, -30, 30)                  # tabletop
        x0, x1 = (-58, -28) if side < 0 else (28, 58)
        m.box(x0, x1, 0, 70, -27, 25)                    # drawer pedestal
        for yy in (4, 20, 36, 52):
            m.box(x0 + 1, x1 - 1, yy, yy + 14, 25, 27)   # 4 drawer fronts
        lx = 55 if side < 0 else -55
        for zz in (-25, 25):
            m.box(lx - 2.2, lx + 2.2, 0, 70, zz - 2.2, zz + 2.2)
        m.box(lx - 2, lx + 2, 12, 17, -25, 25)           # rear stretcher
        models[key] = (m.obj(), 'alex_desk_l' if side < 0 else 'alex_desk_r')

    # Mainstream 1.4 x 0.7 m full-size gaming desk steel frame (top is a separate slab)
    m = Mesh()
    for xx in (-66, 66):
        for zz in (-30, 30):
            m.box(xx - 2.2, xx + 2.2, 0, 68, zz - 2.2, zz + 2.2)   # legs
        m.box(xx - 2.5, xx + 2.5, 66, 69, -31, 31)              # side rails
    for zz in (-28, 28):
        m.box(-64, 64, 65, 68, zz - 2.5, zz + 2.5)              # crossbars
    m.box(-64, 64, 63, 66, -2, 2)                               # centre beam
    m.box(-48, 48, 60, 64, -29, -19)                            # cable tray
    models['gaming_desk_frame'] = (m.obj(), 'gaming_desk')

    # JD Jingzao Titan A3 1.4 x 0.75 m e-sports desk: cold-rolled-steel X
    # side frames + under-top support rails and rear cable tray.  The black
    # carbon-fibre-pattern tabletop is a separate 140 x 75 x 2 cm slab.
    m = Mesh()
    for x0, x1 in ((-68.0, -63.0), (63.0, 68.0)):
        add_beam_x(m, x0, x1, 72.0, 31.0, 1.5, -30.0, 5.2)
        add_beam_x(m, x0, x1, 72.0, -31.0, 1.5, 30.0, 5.2)
        m.box(x0, x1, 68.5, 72.5, -34.5, 34.5)                # side top rail
    for zz0, zz1 in ((-34.0, -30.0), (30.0, 34.0)):
        m.box(-67.0, 67.0, 68.5, 72.0, zz0, zz1)               # under-top rails
    m.box(-48.0, 48.0, 58.0, 62.0, -31.0, -21.0)               # cable tray
    models['jd_titan_a3_frame'] = (m.obj(), 'titan_desk_frame')

    # IKEA BESTÅ storage frame: 120 x 42 x 191; oak top is a separate slab
    m = Mesh()
    m.box(-58, 58, 0, 8, -19, 19)                        # plinth
    m.box(-60, 60, 8, 191, -21, 18)                      # white carcass
    for x0, x1 in ((-59, -1.5), (1.5, 59)):
        m.box(x0, x1, 10, 189, 18, 20)                   # doors
        m.box(x0 + 3, x1 - 3, 30, 170, 20, 20.6)         # raised door panel
    models['ikea_besta_storage'] = (m.obj(), 'besta_storage')

    # IKEA EKET cabinet: 35 x 35 x 70
    m = Mesh()
    m.box(-17.5, 17.5, 0, 70, -17.5, 16.2)
    m.box(-17, 17, 2, 68, 16.2, 17.5)
    m.box(-5, -3, 42, 57, 17.5, 18.3)
    models['ikea_eket'] = (m.obj(), 'eket')

    # IKEA HEMNES daybed with 3 drawers: 91 x 209 x 83, back on -X (west at angle 0)
    m = Mesh()
    for xx in (-42, 42):
        for zz in (-101, 101):
            m.box(xx - 2.2, xx + 2.2, 0, 8, zz - 2.2, zz + 2.2)
    m.box(-45.5, 45.5, 8, 35, -104.5, 104.5)             # base frame
    m.box(-45.5, -38, 35, 83, -104.5, 104.5)             # back panel
    m.box(-45.5, 45.5, 35, 63, -104.5, -96)              # arm N
    m.box(-45.5, 45.5, 35, 63, 96, 104.5)                # arm S
    m.box(-38, 38, 35, 48, -96, 96)                      # mattress
    m.box(-38, -30, 48, 62, -94, -58)                    # pillow A
    m.box(-38, -30, 48, 62, 58, 94)                      # pillow B
    for z0, z1 in ((-92, -36), (-30, 26), (32, 88)):     # 3 drawer fronts on +X
        m.box(44.6, 45.5, 12, 28, z0, z1)
    models['ikea_hemnes_daybed'] = (m.obj(), 'hemnes_daybed')

    # IKEA MALM high bed frame with 4 storage boxes: 196 x 209 x 100, head at -Z
    m = Mesh()
    m.box(-98, 98, 0, 100, -104.5, -98)                  # headboard
    m.box(-98, 98, 0, 38, 98, 104.5)                     # footboard
    m.box(-98, -92, 8, 35, -98, 98)                      # side rail W
    m.box(92, 98, 8, 35, -98, 98)                        # side rail E
    m.box(-98, 98, 20, 35, -98, 98)                      # platform
    for x0, x1 in ((-95, -2), (2, 95)):
        for z0, z1 in ((-60, -1), (1, 60)):
            m.box(x0, x1, 5, 20, z0, z1)                 # 4 storage boxes
    m.box(-90, 90, 35, 55, -96, 98)                      # mattress
    m.box(-72, -6, 55, 65, -90, -64)                     # pillow A
    m.box(6, 72, 55, 65, -90, -64)                       # pillow B
    m.box(-90, 90, 55, 59, -20, 98)                      # duvet
    models['ikea_malm_bed'] = (m.obj(), 'malm_bed')

    # JD Jingzao 0-glue bed frame + padded headboard: outer 184 x 225 x 111, head at -Z
    # mattress spans local z -87.5..112.5 (200 cm), headboard occupies -112.5..-87.5
    m = Mesh()
    # padded headboard back panel and three soft channel sections
    m.box(-92, 92, 8, 111, -112.5, -107.0)
    for x0, x1 in ((-88, -29.6), (-28.8, 28.8), (29.6, 88)):
        m.box(x0, x1, 25, 108, -110.0, -88.0)
    m.box(-92, 92, 109, 111, -111.0, -87.5)              # top cap
    # two side rails, foot rail and supporting legs
    m.box(-92, -86, 13, 28, -88, 112.5)                  # side rail W
    m.box(86, 92, 13, 28, -88, 112.5)                    # side rail E
    m.box(-92, 92, 13, 28, 109.5, 112.5)                 # foot rail
    for xx in (-84, 84):
        for zz in (-100, 108):
            m.box(xx - 2.5, xx + 2.5, 0, 13, zz - 2.5, zz + 2.5)
    m.box(-84, 84, 20, 25, -88, 110)                     # centre support beam
    # 13 longitudinal wood slats
    for i in range(-6, 7):
        cx = i * 13.5
        m.box(cx - 5.5, cx + 5.5, 25, 28, -88, 109.5)
    models['jd_zero_glue_bed'] = (m.obj(), 'jd_bed')

    # 20 cm latex/spring mattress + pillows + duvet relative to frame top (elevation 28)
    m = Mesh()
    m.box(-90, 90, 0, 20, -100, 100)                     # mattress (200 cm long, 20 cm thick)
    m.box(-84, -2, 20, 31, -96, -58)                     # pillow W
    m.box(2, 84, 20, 31, -96, -58)                       # pillow E
    m.box(-90, 90, 20, 24, -48, 100)                     # duvet
    m.box(-90, 90, 24, 27, -48, -30)                     # folded duvet edge
    models['jd_bedding'] = (m.obj(), 'blank')

    # JD Jingzao TR1D-A five-door wardrobe: 200 x 58 x 240, front +Z.
    # 5 x 40 cm columns; left column has 3 external drawers (lower 92.4 cm) + upper door.
    m = Mesh()
    white = 'FFF8F7F3'
    m.box(-100, 100, 4, 240, -29, 27)                     # carcass shell
    m.box(-100, 100, 0, 4, -29, 29)                       # plinth bottom
    m.box(-100, 100, 236, 240, -29, 29)                   # top board
    # five door / drawer columns, 40 cm wide with 3 mm reveals
    for i in range(5):
        x0 = -100 + i * 40
        x1 = x0 + 40
        if i == 0:
            # upper door: y 96.6..240 cm
            m.box(x0 + 0.6, x1 - 0.6, 96.6, 239.4, 27, 29)
            # 3 external drawers: y 4..92.4 cm (29.47 cm each)
            for j in range(3):
                y0 = 4 + j * 29.47
                m.box(x0 + 0.6, x1 - 0.6, y0 + 0.6, y0 + 28.87, 27.4, 29)
        else:
            m.box(x0 + 0.6, x1 - 0.6, 4.6, 239.4, 27, 29)
    # slim recessed vertical pulls on each tall door and horizontal pulls on drawers
    for i in range(1, 5):
        xr = -100 + i * 40 - 3.2
        m.box(xr - 0.8, xr + 0.8, 104, 124, 29, 29.8)
    for j in range(3):
        yc = 4 + j * 29.47 + 14.7
        m.box(-82, -68, yc - 0.8, yc + 0.8, 29, 29.8)
    models['jd_wardrobe5'] = (m.obj(), 'jd_wardrobe5')

    # JD white two-drawer bedside table: 45 x 36 x 45, front +Z
    m = Mesh()
    for xx in (-19, 19):
        for zz in (-14, 14):
            m.box(xx - 2, xx + 2, 0, 3, zz - 2, zz + 2)
    m.box(-22.5, 22.5, 3, 43.5, -18, 15.5)               # rounded-look body
    m.box(-22.5, 22.5, 42, 45, -18, 18)                  # top
    m.box(-21.2, 21.2, 4.5, 22.5, 15.5, 17.2)            # lower drawer
    m.box(-21.2, 21.2, 24.0, 41.5, 15.5, 17.2)           # upper drawer
    models['jd_bedside_white'] = (m.obj(), 'jd_bedside')

    # IKEA MALM dresser: 120 x 41 x 78, 6 drawers, front +Z
    m = Mesh()
    m.box(-60, 60, 5, 76, -20.5, 19)                     # carcass
    for x0, x1 in ((-59, -1), (1, 59)):
        for y0, y1 in ((7, 28), (31, 52), (55, 75)):
            m.box(x0, x1, y0, y1, 19, 20.5)
    for xx in (-56, 56):
        for zz in (-18, 18):
            m.box(xx - 1.5, xx + 1.5, 0, 5, zz - 1.5, zz + 1.5)
    m.box(-60, 60, 75, 78, -20.5, 20.5)                  # top
    models['ikea_malm_dresser'] = (m.obj(), 'malm_dresser')

    # IKEA KIVIK 3-seat sofa: 227 x 95 x 83, back at -Z, low arms, 3 deep seats
    m = Mesh()
    m.box(-113.5, 113.5, 8, 45, -47.5, 47.5)             # base
    m.box(-113.5, -97, 45, 68, -47.5, 47.5)              # low arm W
    m.box(97, 113.5, 45, 68, -47.5, 47.5)                # low arm E
    m.box(-113.5, 113.5, 45, 83, -47.5, -29)             # back frame
    for x0, x1 in ((-97, -32.3), (-32.3, 32.3), (32.3, 97)):
        m.box(x0 + 0.6, x1 - 0.6, 45, 54, -29, 47.5)     # seat cushions
        m.box(x0 + 1.2, x1 - 1.2, 54, 81, -29, -12)      # back cushions
    for xx in (-105, 105):
        for zz in (-42, 42):
            m.box(xx - 3, xx + 3, 0, 8, zz - 3, zz + 3)
    models['ikea_kivik'] = (m.obj(), 'kivik')

    # IKEA BILLY/OXBERG glass-door bookcases: 40 x 30 x 202 and 120 x 30 x 202
    for key, w, n_doors in (('ikea_billy40', 40, 1), ('ikea_billy120', 120, 3)):
        hw = w / 2.0
        m = Mesh()
        m.box(-hw, -hw + 1.6, 0, 202, -15, 15)
        m.box(hw - 1.6, hw, 0, 202, -15, 15)
        m.box(-hw, hw, 0, 3, -15, 15)
        m.box(-hw, hw, 199, 202, -15, 15)
        m.box(-hw, hw, 3, 199, -15, -13.4)
        for yy in (39, 72, 105, 138, 171):
            m.box(-hw + 1.6, hw - 1.6, yy, yy + 2, -13.4, 13)
        for i in range(n_doors):
            x0 = -hw + i * w / n_doors
            x1 = x0 + w / n_doors
            m.box(x0, x0 + 2, 3, 199, 13, 15)             # stile L
            m.box(x1 - 2, x1, 3, 199, 13, 15)             # stile R
            m.box(x0 + 2, x1 - 2, 3, 7, 13, 15)           # bottom rail
            m.box(x0 + 2, x1 - 2, 195, 199, 13, 15)       # top rail
            m.box(x0 + 2, x1 - 2, 7, 195, 13.4, 14.2)     # glass panel
        models[key] = (m.obj(), 'billy' if n_doors == 1 else 'billy120')

    # IKEA FRÖTORP side table: diameter 48, height 45, dark top
    m = Mesh()
    m.cyl(0, 0, 24, 42.5, 45, 24)
    m.cyl(0, 0, 19, 18, 20, 24)
    m.cyl(0, 0, 3.2, 0, 42.5, 12)
    m.cyl(0, 0, 17, 0, 2.5, 24)
    models['ikea_frotorp_side'] = (m.obj(), 'frotorp')

    # JD Jingzao 1.4m rock slab dining table steel frame: 140 x 80, top at 73.5.
    # The 15 mm rock-slab top itself is added as a prim_box at elevation 73.5.
    m = Mesh()
    for sx in (-1, 1):
        for sz in (-1, 1):
            cx, cz = sx * 57, sz * 29
            m.box(cx - 2, cx + 2, 0, 73.5, cz - 2, cz + 2)
    m.box(-62, 62, 67, 73, -31, -27)
    m.box(-62, 62, 67, 73, 27, 31)
    m.box(-66, -62, 67, 73, -31, 31)
    m.box(62, 66, 67, 73, -31, 31)
    models['jd_rock_table_frame'] = (m.obj(), 'flat_#3f4140')

    # JD Jingzao armless upholstered dining chair: 45 W x 57 D x 86 H cm,
    # seat height ~47 cm and backrest height ~40 cm (product size sheet).
    # Dark steel base 45 x 57 x 40; upholstered shell 45 x 57 x 46 above it.
    # Backrest sits on -Z, seat faces +Z.
    m = Mesh()
    for sx in (-1, 1):
        for sz in (-1, 1):
            cx, cz = sx * 20, sz * 26
            m.box(cx - 2.5, cx + 2.5, 0, 40, cz - 2.5, cz + 2.5)
    m.box(-20, -17.5, 33, 40, -24, 24)
    m.box(17.5, 20, 33, 40, -24, 24)
    m.box(-20, 20, 33, 40, -26, -23.5)
    m.box(-20, 20, 33, 40, 23.5, 26)
    models['jd_chair_legs'] = (m.obj(), 'flat_#3f4140')
    m = Mesh()
    m.box(-22.5, 22.5, 0, 7, -17, 28.5)        # padded seat, ~45 cm deep
    m.box(-22.5, 22.5, 0, 46, -28.5, -21)      # armless padded backrest
    models['jd_chair_shell'] = (m.obj(), 'flat_#b8a58f')

    # JD Jingzao 1.8 m pull-out sofa bed, closed 184 x 93 x 99 cm
    # (2 seat cushions + back cushions, 5-position backrest, pull-out base tucked in).
    # Back on -Z (east wall), front +Z; seat height 46, arm height 62, arm width 19.
    m = Mesh()
    for xx in (-85, 85):
        for zz in (-39, 39):
            m.box(xx - 3, xx + 3, 0, 5, zz - 3, zz + 3)       # 5 cm feet
    m.box(-92, 92, 5, 40, -46.5, 46.5)                      # base + tucked pull-out bed
    m.box(-92, 92, 40, 80, -46.5, -38)                      # back frame (80 high)
    m.box(-92, -73, 5, 62, -46.5, 46.5)                     # north arm (20 wide)
    m.box(73, 92, 5, 62, -46.5, 46.5)                       # south arm (20 wide)
    for x0, x1 in ((-73, 0), (0, 73)):
        m.box(x0 + 1, x1 - 1, 40, 46, -22, 44)              # seat cushions (46 high)
        m.box(x0 + 2, x1 - 2, 46, 99, -38, -20)             # back cushions (99 top)
    models['compact_soft'] = (m.obj(), 'compact_sof')

    # Tall open side shelf, 30 x 24 x 110 cm; back on -Z (wall side).
    m = Mesh()
    m.box(-15, -13.5, 0, 110, -12, 12)
    m.box(13.5, 15, 0, 110, -12, 12)
    m.box(-15, 15, 0, 3, -12, 12)
    m.box(-15, 15, 36, 39, -12, 12)
    m.box(-15, 15, 72, 75, -12, 12)
    m.box(-15, 15, 107, 110, -12, 12)
    m.box(-15, 15, 3, 107, -12, -10.5)
    models['side_rack'] = (m.obj(), 'side_rack')

    # Interior stainless-steel guardrail for the low-sill south windows.
    # Normalized model: top/bottom rails + vertical pickets; scaled per window.
    m = Mesh()
    m.box(-0.5, 0.5, 0.93, 1.0, -0.5, 0.5)      # top rail
    m.box(-0.5, 0.5, 0.0, 0.06, -0.5, 0.5)      # bottom rail
    for i in range(11):
        cx = -0.45 + i * 0.09
        m.box(cx - 0.006, cx + 0.006, 0.05, 0.94, -0.2, 0.2)
    models['window_guardrail'] = (m.obj(), 'flat_#b6b5b0')

    # A gathered curtain panel, 100 x 8 x 250 cm, with vertical folds.
    m = Mesh()
    for i in range(6):
        x0 = -50 + i * 100 / 6
        x1 = x0 + 100 / 6 - 1.2
        z0 = -4 if i % 2 else -1.2
        z1 = 1.2 if i % 2 else 4
        m.box(x0, x1, 0, 250, z0, z1)
    models['curtain_panel'] = (m.obj(), 'flat_#e6dac8')

    # JD Jingzao B100-Pro ergonomic chair, cloud white with elastic lumbar pillow.
    # Product sheet: 66 cm five-star base; seat width 49.5, seat depth 43.5,
    # seat height 43.5-52, arm height 20.5 above seat, overall height 108.5-127.5.
    # Modelled at 66 x 66 x 120 (typical seated height); backrest at -Z, front +Z.
    # Dark five-star base/casters (66 x 66 x 12 approx).
    m = Mesh()
    for i in range(5):
        a = i * 2.0 * math.pi / 5.0
        rot_box(m, 0.0, 0.0, a, 3.0, 30.5, 4.0, 8.5, -2.4, 2.4)
        m.cyl(30.0 * math.cos(a), -30.0 * math.sin(a), 2.7, 0.0, 4.6, 12)
    m.cyl(0, 0, 5.0, 3.0, 11.5, 16)
    models['jd_b100_base'] = (m.obj(), 'flat_#3f4140')

    # White frame: gas lift, seat shell, arm pads/supports, back/headrest spine.
    m = Mesh()
    m.cyl(0, 0, 2.7, 0.0, 43.0, 16)                         # gas lift (hidden in base)
    m.box(-10.5, 10.5, 42.0, 45.0, -12.0, 12.0)              # tilt mechanism
    m.box(-24.75, 24.75, 43.5, 47.5, -16.25, 28.25)          # seat pan shell
    for sx in (-30.0, 30.0):
        m.box(sx - 1.8, sx + 1.8, 45.0, 62.0, -6.5, 1.5)    # arm support
        m.box(sx - 3.0, sx + 3.0, 64.0, 67.5, -16.0, 15.0)  # arm pad (top 67.5)
    m.box(-24.75, 24.75, 47.5, 93.0, -28.25, -22.25)         # lower back shell
    m.box(-22.0, 22.0, 88.0, 110.0, -28.25, -23.25)         # upper back shell
    m.box(-18.25, 18.25, 107.0, 120.0, -28.25, -23.75)      # headrest shell
    models['jd_b100_frame'] = (m.obj(), 'flat_#eceae5')

    # Cloud-white flexible mesh cushions (place at elevation 44, height 76).
    m = Mesh()
    m.box(-24.75, 24.75, 0.0, 8.5, -16.25, 28.25)            # seat mesh cushion
    m.box(-21.0, 21.0, 7.0, 26.0, -26.0, -16.5)             # elastic lumbar pad
    m.box(-24.0, 24.0, 8.0, 49.0, -28.25, -20.5)            # back mesh
    m.box(-18.25, 18.25, 48.0, 76.0, -28.25, -19.5)         # headrest pillow
    models['jd_b100_cushion'] = (m.obj(), 'flat_#f2f0ea')

    return models

CUSTOM = make_custom_models()

# ---------------------------------------------------------------------------
# Doors and windows
# ---------------------------------------------------------------------------
doors = []
def door(model, name, px, py, angle, width, height=208.5, depth=None,
         extra='', sash=None, catalog=None, creator='eTeks', mirrored=True):
    ids = {'door': 'eTeks#door', 'frontDoor': 'eTeks#frontDoor'}[model]
    d = dict(model=catalog_res(model, 'obj'), icon=catalog_res(model, 'png'),
             name=name, catalogId=catalog or ids, creator=creator,
             x=X(px), y=Y(py), angle=angle, width=width, height=height,
             depth=depth if depth else (14.500751 if model == 'door' else 20.445194),
             extra=extra.replace("modelMirrored='true'", f"modelMirrored='{str(mirrored).lower()}'"), sash=sash)
    doors.append(d)
    return d

DOOR_EXTRA = ("modelMirrored='true' modelSize='13950' movable='false' dropOnTopElevation='-0.004796163' "
              "wallThickness='0.51724136' wallDistance='0.06896552' cutOutShape='M0,0 v1 h1 v-1 z' "
              "wallCutOutOnBothSides='true' boundToWall='false'")
FRONT_EXTRA = ("modelMirrored='true' modelSize='23993' wallThickness='0.7826087' "
               "cutOutShape='M0,0 v1 h1 v-1 z' wallCutOutOnBothSides='true'")
DOOR_SASH = "<sash xAxis='0.05464481' yAxis='0.5862069' width='0.89071035' startAngle='0.0' endAngle='-1.5707964'/>"
FRONT_SASH = "<sash xAxis='0.049261082' yAxis='0.7826087' width='0.9014778' startAngle='0.0' endAngle='-1.5707964'/>"
FOLD_DOOR_EXTRA = ("modelMirrored='false' movable='false' wallThickness='0.36363636' wallDistance='0.0' "
                   "cutOutShape='M0.227723,0 v1 h0.772277 v-1 z' wallCutOutOnBothSides='true' boundToWall='false'")

def custom_door(model_key, name, px, py, angle, width, depth, height, color, icon_key, extra=''):
    obj_text, _ = CUSTOM[model_key]
    model_file = f'sh3d_{model_key}.obj'
    if model_file not in resources:
        add_resource(model_file, obj_text.encode('utf-8'))
    icon_file = custom_icon(icon_key)
    d = dict(model=model_file, icon=icon_file, name=name, catalogId=None, creator='Custom',
             x=X(px), y=Y(py), angle=angle, width=width, depth=depth, height=height,
             color=color, extra=extra, sash=None)
    doors.append(d)
    return d

H = 0.0; V = math.pi / 2
door('frontDoor', '入户门', 917, 216, 0, 84, extra=FRONT_EXTRA, sash=FRONT_SASH, catalog='eTeks#frontDoor')
door('door', '宠物房门', 530.5, 434.5, 0, 78, extra=DOOR_EXTRA, sash=DOOR_SASH)
door('door', '书房门', 530.5, 528.5, 0, 78, extra=DOOR_EXTRA, sash=DOOR_SASH)
door('door', '卫生间B门', 485, 488.5, V, 75, extra=DOOR_EXTRA, sash=DOOR_SASH)
# Kitchen doorway shifted 6 cm north (78 cm clear); replace hinged leaf with a
# corridor-side sliding-folding door whose leaves now park SOUTH of the opening,
# away from the entry shoe cabinet and west-wall mirror.
KITCHEN_DOOR_CENTER_PY = 317.014 - 6.0 / S
KITCHEN_FOLD_PX = 986.5 - 10.5 / S
KITCHEN_FOLD_PY = KITCHEN_DOOR_CENTER_PY + 11.5 / S
custom_door('folding_door', '厨房折叠门（净宽78）', KITCHEN_FOLD_PX, KITCHEN_FOLD_PY,
            V, 101, 33, 208.5, OAK, 'folding_door', extra=FOLD_DOOR_EXTRA)
# Bathroom A door faces WEST toward the living room / corridor B, as requested.
# Keep the shared wall with the master bedroom closed.
door('door', '主卧卫生间门', 950.6, 522, V, 66, extra=DOOR_EXTRA, sash=DOOR_SASH)
door('door', '主卧门', 902.564, 559.621, math.pi, 76, depth=23.20075, extra=DOOR_EXTRA, sash=DOOR_SASH, mirrored=False)

WIN_EXTRA = ("movable='false' dropOnTopElevation='-0.0074626864' wallThickness='0.7352941' "
             "cutOutShape='M0,0 v1 h1 v-1 z' wallCutOutOnBothSides='true'")
DBL_EXTRA = ("movable='false' dropOnTopElevation='-0.0074626864' wallThickness='0.7352941' "
             "cutOutShape='M0,0 v1 h1 v-1 z' wallCutOutOnBothSides='true'")
def window(model, name, px, py, angle, width, height, elevation, extra):
    e = {'window85x123': ("eTeks#window85x123", 9284),
         'doubleWindow126x123': ("eTeks#doubleWindow126x123", 13227)}[model]
    d = dict(model=catalog_res(model, 'obj'), icon=catalog_res(model, 'png'),
             name=name, catalogId=e[0], creator='eTeks', x=X(px), y=Y(py),
             angle=angle, width=width, height=height, elevation=elevation,
             depth=35.360752, extra=extra + f" modelSize='{e[1]}'", sash=None)
    doors.append(d)

window('window85x123', '宠物房窗', 298, 434.5, H, 79, 130, 100, WIN_EXTRA)
window('window85x123', '卫生间B高窗', 346, 538.5, V, 50, 70, 140, WIN_EXTRA)
window('window85x123', '厨房窗', 1156.5, 510, H, 83, 120, 110, WIN_EXTRA)
window('doubleWindow126x123', '客厅窗', 724.5, 864, H, 219, 195, 35, DBL_EXTRA)
window('doubleWindow126x123', '主卧窗', 978, 864, H, 196, 210, 25, DBL_EXTRA)
window('window85x123', '卫生间A高窗', 1078, 476, V, 49, 55, 150, WIN_EXTRA)
window('doubleWindow126x123', '书房南窗', 474, 821, H, 188, 150, 92, DBL_EXTRA)

# ---------------------------------------------------------------------------
# Furniture
# ---------------------------------------------------------------------------
furn = []
def piece(model, name, px, py, width, depth, height, angle=0.0,
          color=None, elevation=None, catalog=None, extra='', icon=None):
    model_file = catalog_res(model, 'obj')
    icon_file = catalog_res(icon or model, 'png')
    a = dict(model=model_file, icon=icon_file, name=name,
             catalogId=catalog or f'eTeks#{model}', creator='eTeks',
             x=X(px), y=Y(py), width=width, depth=depth, height=height, angle=angle,
             color=color, elevation=elevation, extra=extra,
             modelSize=len(resources[model_file]))
    furn.append(a)
    return a

def custom_piece(model_key, name, px, py, width, depth, height, angle=0.0,
                 color=None, elevation=None, icon_key=None, extra=''):
    obj_text, default_icon = CUSTOM[model_key]
    model_file = f'sh3d_{model_key}.obj'
    if model_file not in resources:
        add_resource(model_file, obj_text.encode('utf-8'))
    icon_key = icon_key or default_icon
    if icon_key.startswith(('flat_', 'disc_')) and icon_key not in _ICON_CACHE:
        # use the colour of this piece for the generic primitive icon
        hexc = (color or '#c9c2b6')[2:] if color else 'c9c2b6'
        icon_key = ('flat_' if icon_key.startswith('flat_') else 'disc_') + hexc
    icon_file = custom_icon(icon_key)
    a = dict(model=model_file, icon=icon_file, name=name,
             catalogId=None, creator='Custom',
             x=X(px), y=Y(py), width=width, depth=depth, height=height, angle=angle,
             color=color, elevation=elevation, extra=extra,
             modelSize=len(resources[model_file]))
    furn.append(a)
    return a

def wall_center(px, py, angle, depth_cm):
    """Return plan-pixel centre for a piece whose back sits on a wall face."""
    off = depth_cm / 2.0 / S
    return px - math.sin(angle) * off, py + math.cos(angle) * off

def wall_mirror(prefix, px, py, angle, width, height, elevation):
    """Full-length mirror: charcoal frame with a brushed-metal reflective panel."""
    fx, fy = wall_center(px, py, angle, 1.5)
    custom_piece('prim_box', f'{prefix}镜框', fx, fy, width + 8, 1.5, height + 8,
                 angle, color=CHARCOAL, elevation=elevation - 4,
                 icon_key='flat_#3f4140')
    gx, gy = wall_center(px, py, angle, 3.0)
    custom_piece('prim_box', f'{prefix}镜面', gx, gy, width, 1.5, height,
                 angle, color=METAL, elevation=elevation,
                 icon_key='flat_#b6b5b0')

def wall_ac(name, px, py, angle, elevation=225):
    """Wall-mounted split air conditioner on a wall face."""
    ax, ay = wall_center(px, py, angle, 20)
    custom_piece('aircon_wall', name, ax, ay, 80, 20, 28, angle,
                 color=WARM_WHITE, elevation=elevation, icon_key='aircon')

def guardrail(name, px, py, angle, width, height, elevation):
    """Interior stainless-steel guardrail in front of a low-sill window."""
    custom_piece('window_guardrail', name, px, py, width, 4, height, angle,
                 color=METAL, elevation=elevation, icon_key='flat_#b6b5b0')

def framed_wall_art(prefix, px, py, angle, width, height, elevation,
                    frame_color=CHARCOAL, mat_color=WARM_WHITE, core_color=SAGE):
    """Simple framed wall art with a mat and coloured core."""
    fx, fy = wall_center(px, py, angle, 3.0)
    custom_piece('prim_box', f'{prefix}画框', fx, fy, width, 3.0, height, angle,
                 color=frame_color, elevation=elevation,
                 icon_key='flat_#3f4140')
    mx, my = wall_center(px, py, angle, 6.2)
    custom_piece('prim_box', f'{prefix}画芯', mx, my, width - 10, 0.5, height - 10, angle,
                 color=mat_color, elevation=elevation + 5,
                 icon_key='flat_#f5f3ef')
    cx, cy = wall_center(px, py, angle, 6.8)
    custom_piece('prim_box', f'{prefix}画芯色块', cx, cy,
                 max(12, width * 0.46), 0.5, max(12, height * 0.48), angle,
                 color=core_color, elevation=elevation + height * 0.24,
                 icon_key='flat_#8e9c88')

def curtain_set(prefix, cx, window_width, panel_width, panel_color):
    """Floor-to-ceiling curtain box, track and two gathered side panels on the south wall."""
    y_plane = 843.0  # room-side of the guardrail (y=849.8)
    track_w = window_width + 40.0
    custom_piece('prim_box', f'{prefix}窗帘盒', cx, y_plane, track_w, 12, 7, 0,
                 color=WARM_WHITE, elevation=253, icon_key='flat_#f5f3ef')
    custom_piece('prim_box', f'{prefix}窗帘轨道', cx, y_plane, track_w - 4, 2.5, 1.5, 0,
                 color=CHARCOAL, elevation=251.4, icon_key='flat_#3f4140')
    offset = (track_w - panel_width) / 2.0 / S
    for side, sx in (('左', cx - offset), ('右', cx + offset)):
        custom_piece('curtain_panel', f'{prefix}窗帘（{side}）', sx, y_plane - 0.5,
                     panel_width, 8, 250, 0, color=panel_color, elevation=2,
                     icon_key='flat_#e6dac8')

# Guardrails in front of the south windows (photo-based, top ~110 cm).
guardrail('客厅窗不锈钢护栏', 724.5, 849.8, H, 213, 75, 35)
guardrail('主卧窗不锈钢护栏', 978, 849.8, H, 190, 85, 25)

# ----------------------------- 宠物房 / Bedroom C -----------------------------
piece('glassDoorCabinet', '猫别墅（玻璃立柜）', 330, 247.7, 110, 55, 175, 0,
      color=WARM_WHITE)
custom_piece('prim_box', '猫别墅顶垫', 330, 247.7, 72, 38, 5, 0,
             color=SAGE, elevation=175, icon_key='flat_#8e9c88')
piece('glassDoorCabinet', '天花板猫爬架', 438, 257, 55, 55, 278, 0,
      color=WARM_WHITE)
custom_piece('prim_box', '猫爬架软垫（上）', 438, 257, 42, 38, 4, 0,
             color=SAGE, elevation=238.8, icon_key='flat_#8e9c88')
custom_piece('prim_box', '猫爬架软垫（下）', 438, 257, 42, 38, 4, 0,
             color=SAGE, elevation=62.1, icon_key='flat_#8e9c88')
custom_piece('litter_tray', '猫砂盆1', 447.9, 322, 55, 42, 16, V,
             color=CHARCOAL, icon_key='litter_tray')
custom_piece('prim_box', '猫砂1', 447.9, 322, 48, 34, 3, V,
             color=STONE_LIGHT, elevation=2, icon_key='flat_#e4e1d9')
custom_piece('litter_tray', '猫砂盆2', 405, 403, 55, 42, 16, math.pi,
             color=CHARCOAL, icon_key='litter_tray')
custom_piece('prim_box', '猫砂2', 405, 403, 48, 34, 3, math.pi,
             color=STONE_LIGHT, elevation=2, icon_key='flat_#e4e1d9')
custom_piece('prim_box', '猫砂区围挡', 378, 392, 4, 45, 32, 0,
             color=CHARCOAL, elevation=0, icon_key='flat_#3f4140')
custom_piece('scratch_board', '猫抓板', 335, 365, 65, 28, 8, 0,
             color=OAK, icon_key='scratch_board')
custom_piece('prim_box', '宠物喂食垫', 272, 385, 60, 32, 1, 0,
             color=SAGE, elevation=0, icon_key='flat_#8e9c88')
custom_piece('prim_cyl', '食盆', 260, 384, 16, 16, 7, 0,
             color=METAL, elevation=1, icon_key='disc_#b6b5b0')
custom_piece('prim_cyl', '水盆', 284, 384, 16, 16, 7, 0,
             color=WARM_WHITE, elevation=1, icon_key='disc_#f5f3ef')
# wall-mounted cat planks (horizontal boards, depth is protrusion from wall)
for name, (px, py, w, ang, elev) in {
    '猫跳板N1': (395, 235.9, 55, 0, 130),
    '猫跳板W1': (255.9, 300, 65, 3 * V, 42),
    '猫跳板W2': (255.9, 340, 55, 3 * V, 80),
    '猫跳板W3': (255.9, 380, 65, 3 * V, 118),
    '猫跳板E1': (455.1, 300, 60, V, 72),
    '猫跳板E2': (455.1, 338, 55, V, 108),
}.items():
    custom_piece('prim_box', name, px, py, w, 22, 4, ang,
                 color=OAK, elevation=elev, icon_key='flat_#d8cbb8')
wall_ac('宠物房壁挂空调', 370, 428.039, math.pi)

# ----------------------------- 书房（电竞房）/ Bedroom B ----------------------
# Two JD Jingzao Titan A3 1.4 x 0.75 m e-sports desks side by side on the WEST
# wall (black carbon-fibre-pattern tops + cold-rolled-steel X frames), shifted
# 5 cm north for curtain clearance at the south-west window. The extra 5 cm
# depth extends toward the room (rear edge stays at the west wall). A JD 1.8 m
# pull-out sofa bed sits opposite on the EAST wall, with a tall side rack and
# small trash bin on its north side. Wall shelves/pegboards stay above desks;
# the full-wall pegboard stays on the north wall.
DESK_SHIFT = 5.0 / S
DESK_YNS = 653.07 - DESK_SHIFT
DESK_YS = 755.01 - DESK_SHIFT
DESK_MID = (DESK_YNS + DESK_YS) / 2.0
DESK_DEPTH = 75.0
DESK_OLD_DEPTH = 70.0
DESK_CX = 380.85 + (DESK_DEPTH - DESK_OLD_DEPTH) / 2.0 / S  # back edge unchanged
DESK_FRONT_SHIFT = (DESK_DEPTH - DESK_OLD_DEPTH) / S         # +5 cm toward room
DESK_TOP_ELEV = 73.0                                          # +2 cm top = 75 cm
for label, cy in (('北位', DESK_YNS), ('南位', DESK_YS)):
    custom_piece('jd_titan_a3_frame', f'泰坦A3电竞桌X钢架（{label}）', DESK_CX, cy,
                 140, DESK_DEPTH, 73, 3 * V, color='FF34373B',
                 icon_key='titan_desk_frame')
    custom_piece('prim_box', f'泰坦A3黑碳纤维纹桌面（{label}）', DESK_CX, cy,
                 140, DESK_DEPTH, 2, 3 * V, color='FF1B1E22',
                 elevation=DESK_TOP_ELEV, icon_key='titan_desk_top')
    # JD Jingzao B100-Pro ergonomic chair (cloud white, elastic lumbar pillow):
    # 66 cm base, seat width 49.5, typical overall height 120 cm selected from
    # the 108.5-127.5 cm range; center unchanged, front +Z faces west desk.
    chair_cx = 425.4 + DESK_FRONT_SHIFT
    custom_piece('jd_b100_base', f'B100-Pro电竞椅底座（{label}）', chair_cx, cy,
                 66, 66, 12, V, color='FF3F4140', icon_key='disc_#3f4140')
    custom_piece('jd_b100_frame', f'B100-Pro电竞椅云白框架（{label}）', chair_cx, cy,
                 66, 56.5, 120, V, color='FFECEAE5', icon_key='flat_#eceae5')
    custom_piece('jd_b100_cushion', f'B100-Pro电竞椅云白网布座靠（{label}）', chair_cx, cy,
                 49.5, 56.5, 76, V, color='FFF2F0EA', elevation=44,
                 icon_key='flat_#f2f0ea')
    # No desktop rack (wall pegboard + shelf instead). Monitor stays near the
    # rear edge; keyboard/mouse/chair move +5 cm with the new front edge.
    # North desk: fixed desktop PC station (tower at the north outer end,
    # keyboard + mouse on desk). South desk: no tower / no fixed external
    # keyboard or mouse — an open laptop sits toward the south side and the
    # rest of the 1.4 m desk stays usable for laptop, iPad or craft work.
    piece('flatTV', f'已有27英寸电竞显示器（{label}）', 362.3, cy, 58, 15, 36, 3 * V,
          elevation=DESK_TOP_ELEV + 2)
    if label == '北位':
        custom_piece('prim_box', f'已有键盘（{label}）', 391.6 + DESK_FRONT_SHIFT, cy,
                     50, 16, 2, 3 * V, color=CHARCOAL,
                     elevation=DESK_TOP_ELEV + 2, icon_key='flat_#3f4140')
        custom_piece('prim_box', '电脑主机（北位）', 372.24, cy - 57.0 / S,
                     20, 42, 45, 3 * V, color=CHARCOAL,
                     elevation=DESK_TOP_ELEV + 2, icon_key='flat_#3f4140')
        custom_piece('prim_box', f'鼠标（{label}）', 398.6 + DESK_FRONT_SHIFT,
                     cy - 34.0 / S, 6, 10, 2, 3 * V, color=CHARCOAL,
                     elevation=DESK_TOP_ELEV + 2, icon_key='flat_#3f4140')
    else:
        laptop_y = cy + 35.0 / S
        custom_piece('prim_box', '笔记本底座（南位）', 380.2 + DESK_FRONT_SHIFT,
                     laptop_y, 32, 22, 1.5, 3 * V, color='FFC9CBC8',
                     elevation=DESK_TOP_ELEV + 2, icon_key='flat_#c9cbc8')
        custom_piece('prim_box', '笔记本屏幕（南位）', 372.7 + DESK_FRONT_SHIFT,
                     laptop_y, 32, 1.0, 21, 3 * V, color=CHARCOAL,
                     elevation=DESK_TOP_ELEV + 3.5, icon_key='flat_#3f4140')
        custom_piece('prim_box', '笔记本屏幕面（南位）', 373.35 + DESK_FRONT_SHIFT,
                     laptop_y, 29, 0.25, 17.5, 3 * V, color='FFB7C0BA',
                     elevation=DESK_TOP_ELEV + 4.8, icon_key='flat_#b7c0ba')

# JD Jingzao 1.8 m pull-out sofa bed (green cat-scratch fabric), closed
# 184 x 93 x 99 cm on the east wall, pushed south to the south wall inner face
# y=812. Local back (-Z) sits against the east wall (angle V). The pull-out bed
# adds ~100 cm depth toward the room when opened (unfolded depth about 193 cm).
SOFA_LEN = 184.0
SOFA_DEPTH = 93.0
SOFA_H = 99.0
SOFA_Y = 812.0 - (SOFA_LEN / 2.0) / S
SOFA_CX = 573.6 - (SOFA_DEPTH / 2.0) / S
custom_piece('compact_soft', '京东京造1.8m抽拉沙发床184×93（收起）', SOFA_CX, SOFA_Y,
             SOFA_LEN, SOFA_DEPTH, SOFA_H, V, color='FF6E876B')
# Integrated rubberwood armrest side table (folded flat inside the north arm;
# unfolding extends the overall length to 207 cm, so it must stay folded with
# the 2 cm-clear north side rack unless the rack is moved farther north).
tray_y = SOFA_Y - ((SOFA_LEN - 19.0) / 2.0) / S
tray_x = 573.6 - (39.0 / 2.0) / S
custom_piece('prim_box', '沙发扶手橡胶木边几39×19（收拢）', tray_x, tray_y, 19, 39, 2, V,
             color=OAK, elevation=60, icon_key='flat_#d8cbb8')
custom_piece('prim_box', '沙发搭毯', SOFA_CX - 4.7, SOFA_Y - 34.6, 55, 38, 2, V,
             color=WARM_WHITE, elevation=47, icon_key='flat_#f5f3ef')

# One tall side shelf 30 x 24 x 110 and one round bin on the north side of the
# sofa (south side is against the south wall). Rack is 2 cm clear of the sofa;
# the bin sits in front of the rack and stays behind the sofa front line.
SOFA_N = SOFA_Y - (SOFA_LEN / 2.0) / S
RACK_W = 30.0
RACK_D = 24.0
RACK_H = 110.0
RACK_Y = SOFA_N - 2.0 / S - (RACK_W / 2.0) / S
RACK_CX = 573.6 - (RACK_D / 2.0) / S
custom_piece('side_rack', '沙发北侧高置物架30×24×110', RACK_CX, RACK_Y,
             RACK_W, RACK_D, RACK_H, V, color=OAK, icon_key='side_rack')
BIN_X = RACK_CX - (RACK_D / 2.0) / S - 10.0 / S - 1.0 / S
custom_piece('prim_cyl', '沙发北侧垃圾桶', BIN_X, RACK_Y, 20, 20, 28, 0,
             color=STONE_LIGHT, icon_key='disc_#e4e1d9')
custom_piece('prim_cyl', '沙发北侧垃圾桶盖', BIN_X, RACK_Y, 21, 21, 2, 0,
             color=CHARCOAL, elevation=28, icon_key='disc_#3f4140')

# Double wall shelf 180 x 22 cm above the sofa on the EAST wall.
# South end stops 5 cm from the south wall; rack top is 110 cm, lower shelf 150 cm.
# AC (bottom 225 cm) mounts above this shelf at the SE corner; upper shelf top is
# 186 cm, leaving 39 cm clear (keep top-shelf objects <= 30 cm).
SOFA_SHELF_CX = 573.6 - 11.0 / S
SOFA_SHELF_Y = 812.0 - (5.0 + 90.0) / S
for label, elev in (('下层', 150), ('上层', 183)):
    custom_piece('prim_box', f'180×22沙发上方壁挂层板（{label}）', SOFA_SHELF_CX, SOFA_SHELF_Y, 180, 22, 3, V,
                 color=OAK, elevation=elev, icon_key='flat_#d8cbb8')

# Full-wall pegboard on the NORTH wall (main wall x355..489.5 at y596):
# 185 x 270 cm, ~5 cm reveal at floor and ceiling, 10 x 100x60 modular boards.
peg_x, peg_y = wall_center(422.0, 596.0, 0, 2.0)
custom_piece('prim_box', '北墙整墙洞洞板', peg_x, peg_y, 185, 2, 270, 0,
             color=SAGE, elevation=5, icon_key='pegboard', extra="shininess='0'")

# No desktop racks. On the WEST wall above each desk: one 100 x 60 cm wood
# pegboard (elevation 115-175 cm; monitor top is 111 cm, 4 cm clear of the
# panel and 2 cm clear of the frame at 113 cm) plus one 110 x 22 cm wall
# shelf above it at elevation 178 cm. AC is on the opposite east wall.
for label, cy in (('北位', DESK_YNS), ('南位', DESK_YS)):
    frame_px, frame_py = wall_center(355.0, cy, 3 * V, 2.0)
    custom_piece('prim_box', f'书桌上方洞洞板框（{label}）', frame_px, frame_py,
                 104, 2, 64, 3 * V, color=CHARCOAL, elevation=113,
                 icon_key='flat_#3f4140')
    peg_px, peg_py = wall_center(355.0, cy, 3 * V, 5.5)
    custom_piece('prim_box', f'书桌上方墙面洞洞板（{label}）', peg_px, peg_py,
                 100, 1.5, 60, 3 * V, color=WARM_WHITE, elevation=115,
                 icon_key='pegboard_wood', extra="shininess='0'")
    shelf_px, shelf_py = wall_center(355.0, cy, 3 * V, 22.0)
    custom_piece('prim_box', f'书桌上方壁挂置物架（{label}）', shelf_px, shelf_py,
                 110, 22, 3, 3 * V, color=OAK, elevation=178, icon_key='flat_#d8cbb8')
piece('plant', '书桌置物架绿植', 355.0 + 11.0 / S, DESK_YNS - 34.0 / S,
      18, 18, 24, 0, elevation=181)
for i, (off, col) in enumerate([(-22, 'FF8B7A65'), (-16, SAGE), (-10, STONE_LIGHT)]):
    custom_piece('prim_box', f'书桌置物架书本{i+1}', 355.0 + 11.0 / S, DESK_YS + off / S,
                 10, 8, 20, V, color=col, elevation=181, icon_key='flat_#' + col[2:].lower())
# AC at the east wall SE corner per field photo, bottom 225 cm. South end stops 15 cm
# from the south wall; the new south-wall hole sits at the window's upper-left corner.
wall_ac('电竞房壁挂空调', 573.6, 772.5, V)

# --- Gaming room lighting plan (already confirmed; see 电竞房.md) ---
# 1) 4000K full-spectrum ceiling light at the main room center (not over the monitors).
custom_piece('prim_cyl', '电竞房全光谱吸顶灯（40cm·可换光源）', 464.3, 704.0, 40, 40, 5, 0,
             color='FFF7F4EC', elevation=275, icon_key='disc_#f7f4ec')
custom_piece('prim_cyl', '电竞房吸顶灯柔光罩', 464.3, 704.0, 34, 34, 1, 0,
             color='FFFFFBF2', elevation=274, icon_key='disc_#fffbf2')
# 2) 4000K screen bars on the top edge of each 27-inch monitor, plus diffuser strip.
for label, cy in (('北位', DESK_YNS), ('南位', DESK_YS)):
    custom_piece('prim_box', f'屏幕挂灯（{label}·USB-C 4000K）', 363.2, cy, 50, 5, 2, 3 * V,
                 color=CHARCOAL, elevation=111, icon_key='flat_#3f4140')
    custom_piece('prim_box', f'屏幕挂灯发光面（{label}）', 363.2, cy, 46, 1.2, 0.4, 3 * V,
                 color='FFFFF3DF', elevation=110.6, icon_key='flat_#fff3df')
# 3) Hidden 3000K LED strips under the two west desk shelves, near the wall.
for label, cy in (('北位', DESK_YNS), ('南位', DESK_YS)):
    custom_piece('prim_box', f'桌上层板灯带（{label}·24V 3000K）', 355.0 + 1.5 / S, cy, 100, 2, 1.2, 3 * V,
                 color='FFE8C6A0', elevation=176.8, icon_key='flat_#e8c6a0')
# 4) Hidden 3000K LED strip under the lower sofa shelf on the east wall.
custom_piece('prim_box', '沙发层板灯带（24V 3000K）', 573.6 - 1.5 / S, SOFA_SHELF_Y, 160, 2, 1.2, V,
             color='FFE8C6A0', elevation=148.8, icon_key='flat_#e8c6a0')
# 5) Entry motion-sensor wall light above the door; keeps door swing and walkway clear.
custom_piece('prim_box', '门廊感应灯（3000–3500K·USB-C/DC）', 530.5, 533.0 + 1.5 / S, 30, 3, 5, 0,
             color='FFF0E4D0', elevation=225, icon_key='flat_#f0e4d0')
custom_piece('prim_box', '门廊感应灯头', 530.5, 533.0 + 3.0 / S, 4, 1, 2, 0,
             color=CHARCOAL, elevation=227, icon_key='flat_#3f4140')
# 6) Optional low-saturation RGBWW bias strips behind monitors on the desk rear edge.
for label, cy in (('北位', DESK_YNS), ('南位', DESK_YS)):
    custom_piece('prim_box', f'显示器背面氛围灯带（{label}·24V RGBWW可选）', 355.0 + 1.8 / S, cy, 120, 1.2, 1.2, 3 * V,
                 color='FF8FB9AD', elevation=75.0, icon_key='flat_#8fb9ad')

# ----------------------------- 主卧 / Bedroom A --------------------------------
# 主卧重新规划：床头/床头柜靠东墙；北墙放京东京造 TR1D-A 五门衣柜
# （200×58×240，北墙东段贴东北角）；西墙北段放 MALM 梳妆台+椅，避开主卧门扇。
# 床位保持 y=735：北侧留出 82 cm 穿衣通道、南侧不挡窗；床尾到西墙约 111 cm。
custom_piece('jd_wardrobe5', '京东京造 TR1D-A 五门衣柜 200×58×240（云白色）', 1034.628, 589.218, 200, 58, 240, 0,
             color='FFF8F7F3')
# 主卧京东京造0胶床1.8×2m：外径184×225×111，床头朝东顶东墙
custom_piece('jd_zero_glue_bed', '京东京造0胶床1.8×2m', 1025.655, 735, 184, 225, 111, V,
             color=JD_BED_BEIGE)
custom_piece('jd_bedding', '京东京造乳胶床垫+床品', 1016.682, 735, 180, 200, 31, V,
             color=WARM_WHITE, elevation=28)
custom_piece('jd_bedside_white', '京东京造白色床头柜N', 1093.494, 651.367, 45, 36, 45, V,
             color=JD_BEDSIDE_WHITE)
custom_piece('jd_bedside_white', '京东京造白色床头柜S', 1093.494, 818.633, 45, 36, 45, V,
             color=JD_BEDSIDE_WHITE)
piece('lamp', 'TÄRNABY床头灯N', 1093.494, 651.367, 25, 25, 32, 0, elevation=45, color=CHARCOAL)
piece('lamp', 'TÄRNABY床头灯S', 1093.494, 818.633, 25, 25, 32, 0, elevation=45, color=CHARCOAL)
custom_piece('ikea_malm_dresser', 'MALM六屉梳妆台', 879.523, 675, 120, 41, 78, 3 * V,
             color=WARM_WHITE)
piece('chair2', 'SANDSBERG梳妆椅', 911.833, 675, 45, 45, 76, V, color=SAGE)
custom_piece('prim_box', '主卧床尾搭毯', 967.728, 735, 160, 50, 2.5, V,
             color=SAGE, elevation=52, icon_key='flat_#8e9c88')
wall_ac('主卧壁挂空调', 864.807, 815.5, 3 * V)
# 主卧窗帘（窗帘盒装在护栏内侧）、吸顶灯
curtain_set('主卧', 978, 196, 48, 'FFAEBBA8')
custom_piece('prim_cyl', '主卧全光谱吸顶灯（40cm·可换光源）', 985.5, 711, 40, 40, 5, 0,
             color='FFF7F4EC', elevation=273, icon_key='disc_#f7f4ec')
custom_piece('prim_cyl', '主卧吸顶灯柔光罩', 985.5, 711, 34, 34, 1, 0,
             color='FFFFFBF2', elevation=272.4, icon_key='disc_#fffbf2')

# ----------------------------- 玄关 / 客厅 / 餐厅 ------------------------------
# 入户正对南墙的端景柜：顶部绿植 + 画框
entry_wall_face_y = 384.19
entry_console_y = entry_wall_face_y - 15.0 / S
piece('dresser', '玄关端景柜', 920, entry_console_y, 110, 30, 80, math.pi, color=OAK)
custom_piece('prim_box', '玄关端景柜顶板', 920, entry_console_y, 112, 32, 2, math.pi,
             color=STONE_LIGHT, elevation=80, icon_key='flat_#e4e1d9')
piece('plant', '玄关端景柜绿植', 900, entry_console_y - 1.0, 20, 20, 36, 0,
      elevation=82, color=SAGE)
frame_y = entry_wall_face_y - 1.5 / S
custom_piece('prim_box', '玄关画框', 936, frame_y, 42, 3, 52, math.pi,
             color=CHARCOAL, elevation=82, icon_key='flat_#3f4140')
custom_piece('prim_box', '玄关画芯', 936, frame_y - 1.8 / S, 34, 0.5, 42, math.pi,
             color=WARM_WHITE, elevation=87, icon_key='flat_#f5f3ef')
custom_piece('prim_box', '玄关画芯色块', 936, frame_y - 2.2 / S, 22, 0.4, 28, math.pi,
             color=SAGE, elevation=94, icon_key='flat_#8e9c88')

# entry shoe cabinet + pegs + full-length mirror on the short west wall
piece('kitchenCabinet', 'MACKAPÄR玄关鞋柜', 969.63, 258.146, 80, 35, 102, V, color=CHARCOAL)
custom_piece('prim_box', 'SKÅDIS玄关洞洞板', 981.12, 262, 76, 3, 56, V,
             color=SAGE, elevation=125, icon_key='pegboard')
wall_mirror('玄关', 864.614, 245, 3 * V, 40, 167, 25)
# living
custom_piece('tv_slat_wall', '格栅电视墙', 583.743, 686.934, 180, 4, 230, 3 * V,
             color=WARM_WHITE, icon_key='tv_slat_white')
piece('tvUnit', 'BESTÅ电视柜', 597.405, 686.934, 180, 42, 38, 3 * V, color=OAK)
custom_piece('prim_box', 'BESTÅ电视柜顶板', 597.405, 686.934, 180, 42, 1.2, 3 * V,
             color=STONE_LIGHT, elevation=38, icon_key='flat_#e4e1d9')
piece('flatTV', '电视', 590.221, 686.934, 125, 22, 72, 3 * V, elevation=39.2, color=CHARCOAL)
custom_piece('ikea_kivik', 'KIVIK三人沙发', 824.59, 700.593, 227, 95, 83, V, color=SAGE)
custom_piece('prim_box', '客厅地毯', 705.0, 686.536, 260, 200, 1.5, V,
             color=SAGE, elevation=0, icon_key='rug_sage')
custom_piece('prim_box', '客厅地毯内芯', 702.128, 692.279, 236, 176, 0.6, V,
             color=WARM_WHITE, elevation=1.5, icon_key='rug_inner')
piece('coffeeTable', 'LACK茶几', 737.821, 689.408, 90, 55, 45, V, color=OAK, elevation=2.0)
custom_piece('ikea_frotorp_side', 'FRÖTORP边几', 841.118, 600.0, 48, 48, 45, 0, color=CHARCOAL)
piece('lamp', 'TÄRNABY台灯', 845.426, 604.3, 25, 25, 32, 0, elevation=45, color=CHARCOAL)
piece('floorUplight', 'HEKTAR落地灯', 842.7, 795, 34, 34, 181, 0, color=CHARCOAL)
custom_piece('aircon', '立式空调', 839.429, 842.461, 36, 34, 178, V,
             color=WARM_WHITE, icon_key='aircon')
custom_piece('prim_box', '空调出风口', 826.686, 844.617, 30, 1.5, 30, V,
             color=CHARCOAL, elevation=92, icon_key='flat_#3f4140')
# two tall side cabinets flanking the TV wall
custom_piece('ikea_billy40', 'BILLY/OXBERG立柜（北）', 593.07, 608.0, 40, 30, 202, 3 * V, color=CHARCOAL)
custom_piece('ikea_billy40', 'BILLY/OXBERG立柜（南）', 593.07, 765.85, 40, 30, 202, 3 * V, color=OAK)

# 客厅：南窗落地窗帘 + 沙发上方挂画
curtain_set('客厅', 724.5, 219, 55, 'FFE6DAC8')
framed_wall_art('客厅沙发背景', 856.2, 700, V, 130, 80, 124)

# 客厅局部回字形吊顶（四周下吊 16cm）+ 隐藏 3000K 灯带 + 主灯
outer_x0, outer_x1, outer_y0, outer_y1 = 640.0, 835.0, 520.0, 810.0
outer_w_cm = (outer_x1 - outer_x0) * S
outer_d_cm = (outer_y1 - outer_y0) * S
border_cm = 14.0
cx_live, cy_live = (outer_x0 + outer_x1) / 2, (outer_y0 + outer_y1) / 2
custom_piece('prim_box', '客厅局部吊顶-北边', cx_live, outer_y0 + (border_cm / 2) / S,
             outer_w_cm, border_cm, 16, 0, color=WARM_WHITE, elevation=264,
             icon_key='flat_#f5f3ef')
custom_piece('prim_box', '客厅局部吊顶-南边', cx_live, outer_y1 - (border_cm / 2) / S,
             outer_w_cm, border_cm, 16, 0, color=WARM_WHITE, elevation=264,
             icon_key='flat_#f5f3ef')
custom_piece('prim_box', '客厅局部吊顶-西边', outer_x0 + (border_cm / 2) / S, cy_live,
             outer_d_cm, border_cm, 16, V, color=WARM_WHITE, elevation=264,
             icon_key='flat_#f5f3ef')
custom_piece('prim_box', '客厅局部吊顶-东边', outer_x1 - (border_cm / 2) / S, cy_live,
             outer_d_cm, border_cm, 16, V, color=WARM_WHITE, elevation=264,
             icon_key='flat_#f5f3ef')
inner_w_cm = outer_w_cm - 2 * border_cm
inner_d_cm = outer_d_cm - 2 * border_cm
for name, px, py, pw, pd, ang in (
    ('北', cx_live, outer_y0 + border_cm / S, inner_w_cm, 3, 0),
    ('南', cx_live, outer_y1 - border_cm / S, inner_w_cm, 3, 0),
    ('西', outer_x0 + border_cm / S, cy_live, inner_d_cm, 3, V),
    ('东', outer_x1 - border_cm / S, cy_live, inner_d_cm, 3, V),
):
    custom_piece('prim_box', f'客厅吊顶灯槽（{name}·3000K）', px, py, pw, pd, 1.2, ang,
                 color='FFF2D6AC', elevation=263, icon_key='flat_#f2d6ac')
custom_piece('prim_cyl', '客厅全光谱吸顶灯（90cm·可换光源）', cx_live, cy_live, 90, 90, 5, 0,
             color='FFF7F4EC', elevation=272, icon_key='disc_#f7f4ec')
custom_piece('prim_cyl', '客厅吸顶灯柔光罩', cx_live, cy_live, 80, 80, 1, 0,
             color='FFFFFBF2', elevation=271.4, icon_key='disc_#fffbf2')

# dining — JD Jingzao 1.4m rock-slab table with 4 upholstered chairs (1 table 4 chairs)
# Table 140 x 80 cm, 15 mm rock-slab top at 75 cm, charcoal carbon-steel frame.
custom_piece('jd_rock_table_frame', '京东京造岩板餐桌碳钢架', 720, 400, 140, 80, 73.5, 0,
             color=CHARCOAL, icon_key='flat_#3f4140')
custom_piece('prim_box', '京东京造岩板餐桌（140×80·15mm岩板）', 720, 400, 140, 80, 1.5, 0,
             color=JD_TOP, elevation=73.5, icon_key='flat_#f1ede4')
# Four chairs: 45 x 57 x 86 cm, two on each long side, tucked 4 cm under the top.
# Centre offset from table centre = 40 + 57/2 - 4 = 64.5 cm -> 46.303 px.
for label, ch_px, ch_py, ch_ang in (
    ('北侧西', 694.87, 353.70, 0),
    ('北侧东', 745.13, 353.70, 0),
    ('南侧西', 694.87, 446.30, math.pi),
    ('南侧东', 745.13, 446.30, math.pi),
):
    custom_piece('jd_chair_legs', f'京东京造餐椅·{label}（碳钢腿）', ch_px, ch_py,
                 45, 57, 40, ch_ang, color=CHARCOAL, icon_key='flat_#3f4140')
    custom_piece('jd_chair_shell', f'京东京造餐椅·{label}（米杏软包）', ch_px, ch_py,
                 45, 57, 46, ch_ang, color=JD_TAUPE, elevation=40,
                 icon_key='flat_#b8a58f')
# 咖啡吧台北移，与北墙展示架南侧齐平形成连续 L 型，台面三件家电重新留缝布置
dining_bar_y = 349.6
piece('dresser', 'SKRUVBY咖啡吧台', 597.48, dining_bar_y, 120, 37.5, 90, 3 * V, color=CHARCOAL)
custom_piece('prim_box', 'SKRUVBY咖啡吧台顶板', 597.48, dining_bar_y, 122, 39.5, 3, 3 * V,
             color=OAK, elevation=90, icon_key='flat_#d8cbb8')
custom_piece('coffee_machine', '咖啡机', 597.48, 326, 26, 26, 34, 3 * V,
             color=CHARCOAL, elevation=93, icon_key='coffee_machine')
custom_piece('water_dispenser', '饮水机', 597.48, 350, 28, 26, 64, 3 * V,
             color=WARM_WHITE, elevation=93, icon_key='water_dispenser')
custom_piece('tea_machine', '茶吧机', 597.48, 374, 26, 22, 30, 3 * V,
             color=CHARCOAL, elevation=93, icon_key='tea_machine')
custom_piece('ikea_billy120', 'BILLY/OXBERG展示架', 645, 295.77, 120, 30, 202, 0, color=OAK)
custom_piece('prim_box', '展示架顶板', 645, 295.77, 122, 32, 2, 0,
             color=STONE_LIGHT, elevation=202, icon_key='flat_#e4e1d9')
# 吧台上方补一条橡木壁挂层板，衔接高柜与低吧台的空白墙面
shelf_x, shelf_y = wall_center(582.3, dining_bar_y, 3 * V, 22.0)
custom_piece('prim_box', '餐吧壁挂层板', shelf_x, shelf_y, 120, 22, 3, 3 * V,
             color=OAK, elevation=150, icon_key='flat_#d8cbb8')
piece('plant', '餐吧层板绿植', shelf_x, shelf_y + 20.0 / S, 16, 16, 24, 0,
      elevation=153, color=SAGE)
# 餐厅吊灯（餐桌上空）
custom_piece('prim_box', '餐桌吊灯吊线', 720, 400, 1.2, 1.2, 70, 0,
             color=CHARCOAL, elevation=195, icon_key='flat_#3f4140')
custom_piece('prim_cyl', '餐桌吊灯', 720, 400, 36, 36, 12, 0,
             color='FFE9D8B8', elevation=185, icon_key='disc_#e9d8b8')
custom_piece('prim_cyl', '餐桌吊灯发光面', 720, 400, 26, 26, 1, 0,
             color='FFFFF0D0', elevation=184.5, icon_key='disc_#fff0d0')

# ----------------------------- 厨房 --------------------------------------------
piece('fridgeFreezer', '立式冰箱', 1015.404, 362.646, 60, 66, 185, 3 * V, color=METAL)
# L-shaped countertop: run along the north wall, turn down the east wall.
# Base cabinets are 58 cm deep; countertop is 60 cm deep, elevation 86-90 cm.
piece('kitchenCabinet', '底柜（北墙西）', 1014.036, 248.818, 60, 58, 86, 0, color=CHARCOAL)
piece('kitchenCabinet', '底柜（灶台）', 1057.109, 248.818, 60, 58, 86, 0, color=CHARCOAL)
piece('kitchenCabinet', '底柜（北墙东）', 1100.181, 248.818, 60, 58, 86, 0, color=CHARCOAL)
piece('kitchenCabinet', '底柜（转角窄柜）', 1132.486, 248.818, 30, 58, 86, 0, color=CHARCOAL)
custom_piece('prim_box', '转角柜体', 1169.464, 249.536, 60, 60, 86, 0,
             color=CHARCOAL, icon_key='flat_#3f4140')
custom_piece('prim_box', '厨房台面（北墙）', 1091.750, 249.536, (1191.0 - 992.5) * S, 60, 4, 0,
             color=STONE_LIGHT, elevation=86, icon_key='flat_#e4e1d9')
custom_piece('prim_box', '厨房台面（东墙延伸）', 1169.464, 355.536, 235.3, 60, 4, V,
             color=STONE_LIGHT, elevation=86, icon_key='flat_#e4e1d9')
# slim oak shelf + 3000K LED strip above the east worktop (no wall cabinets)
custom_piece('prim_box', '厨房操作隔板（东墙）', 1184.54, 350.0, 132, 18, 3, V,
             color=OAK, elevation=150, icon_key='flat_#d8cbb8')
custom_piece('prim_box', '厨房LED灯带（24V 3000K）', 1180.0, 350.0, 124, 3.2, 1.4, V,
             color='FFF2D6AC', elevation=148.5, icon_key='flat_#f2d6ac')
# east return: sink at the corner end, then dishwasher, then oven/microwave tower
piece('sink', '水槽', 1170.182, 299.788, 80, 58, 105.72, V, color=CHARCOAL)
piece('dishwasher', '洗碗机', 1170.182, 350.039, 60, 58, 85, V, color=METAL)
custom_piece('appliance_niche', '电器柜（开放格）', 1170.182, 393.111, 60, 58, 86, V,
             color=CHARCOAL, icon_key='flat_#3f4140')
piece('oven', '小烤箱', 1163.721, 393.111, 48, 40, 28, V, elevation=5, color=CHARCOAL)
custom_piece('prim_box', '微波炉', 1161.567, 393.111, 48, 34, 27, V,
             color=METAL, elevation=46, icon_key='microwave')
custom_piece('prim_box', '微波炉门', 1149.0, 390.111, 36, 2, 19, V,
             color=CHARCOAL, elevation=51, icon_key='flat_#3f4140')
custom_piece('prim_box', '微波炉控制区', 1149.0, 406.911, 4.5, 2, 15, V,
             color=CHARCOAL, elevation=53, icon_key='flat_#3f4140')
# cooktop on the north wall run, under the hood
custom_piece('prim_box', '灶台面板', 1057.109, 249.536, 56, 46, 3, 0,
             color=CHARCOAL, elevation=90, icon_key='flat_#3f4140')
for i, (bx, by) in enumerate([(1050.609, 243.036), (1063.609, 243.036),
                               (1050.609, 256.036), (1063.609, 256.036)]):
    custom_piece('prim_cyl', f'炉头{i+1}', bx, by, 14, 14, 1, 0,
                 color=CHARCOAL, elevation=93, icon_key='disc_#3f4140')
piece('hood', '油烟机', 1057.109, 246.88, 60, 52.6, 94, 0, elevation=156, color=METAL)
# countertop accessories + rice cooker
custom_piece('prim_box', '调料托盘', 1100, 239, 28, 14, 2, 0,
             color=OAK, elevation=90, icon_key='flat_#d8cbb8')
for i, (bx, by, bh, col) in enumerate([(1093, 240, 13, OAK), (1099, 237, 15, SAGE), (1104, 240.5, 11, 'FF7A6650')]):
    custom_piece('prim_cyl', f'调料瓶{i+1}', bx, by, 5, 5, bh, 0,
                 color=col, elevation=92, icon_key='bottle')
custom_piece('prim_cyl', '厨具筒', 1132, 253, 13, 13, 16, 0,
             color=METAL, elevation=90, icon_key='disc_#b6b5b0')
for i, (bx, by) in enumerate([(1130, 251), (1132, 253), (1134, 255)]):
    custom_piece('prim_cyl', f'厨具{i+1}', bx, by, 1.6, 1.6, 28, 0,
                 color=CHARCOAL, elevation=96, icon_key='disc_#3f4140')
custom_piece('rice_cooker', '电饭煲', 1169.464, 427, 26, 26, 28, V,
             color=WARM_WHITE, elevation=90, icon_key='rice_cooker')
# laundry pair side by side under the south window (height 85 < window sill 110)
piece('clothesWasher', '洗衣机', 1112, 475.75, 60, 62, 85, math.pi, color=METAL)
piece('clothesWasher', '烘干机', 1158, 475.75, 60, 62, 85, math.pi, color=METAL)

# ----------------------------- 卫生间B -----------------------------------------
custom_piece('vanity_cabinet', '悬浮洗手台柜', 415, 459.3, 78, 44, 52, 0,
             color=CHARCOAL, elevation=40, icon_key='vanity_dark')
custom_piece('prim_box', '洗手台面B', 415, 460.4, 84, 47, 3, 0,
             color=WARM_WHITE, elevation=92, icon_key='flat_#f5f3ef')
custom_piece('prim_cyl', '洗手盆B', 415, 463, 46, 32, 9, 0,
             color=WARM_WHITE, elevation=95, icon_key='disc_#f5f3ef')
custom_piece('prim_cyl', '水龙头立管B', 415, 448.2, 2.6, 2.6, 14, 0,
             color=METAL, elevation=95, icon_key='disc_#b6b5b0')
custom_piece('prim_box', '水龙头出水口B', 415, 453.5, 2.6, 10, 2.6, 0,
             color=METAL, elevation=103, icon_key='flat_#b6b5b0')
custom_piece('prim_box', '扫地机器人基站', 415, 451.5, 26, 16, 34, 0,
             color=WARM_WHITE, elevation=0, icon_key='robot')
custom_piece('prim_cyl', '扫地机器人', 415, 463, 32, 32, 8, 0,
             color=CHARCOAL, elevation=0, icon_key='disc_#3f4140')
custom_piece('prim_cyl', '扫地机器人顶盖', 415, 463, 24, 24, 1, 0,
             color=WARM_WHITE, elevation=8, icon_key='disc_#f5f3ef')
piece('toiletUnit', '马桶B', 382.4, 495, 42, 68, 62, 3 * V)
wall_mirror('卫生间B', 415, 440.961, 0, 64, 72, 105)
custom_piece('prim_box', '卫生间地垫B', 425, 512, 44, 28, 1, 0,
             color=SAGE, elevation=0, icon_key='flat_#8e9c88')

# ----------------------------- 卫生间A -----------------------------------------
custom_piece('vanity_cabinet', '悬浮洗手台柜A', 973, 443, 76, 46, 52, 3 * V,
             color=CHARCOAL, elevation=40, icon_key='vanity_dark')
custom_piece('prim_box', '洗手台面A', 973.7, 443, 80, 48, 3, 3 * V,
             color=WARM_WHITE, elevation=92, icon_key='flat_#f5f3ef')
custom_piece('prim_cyl', '洗手盆A', 973.5, 443, 46, 32, 9, 3 * V,
             color=WARM_WHITE, elevation=95, icon_key='disc_#f5f3ef')
custom_piece('prim_cyl', '水龙头立管A', 958.5, 443, 2.6, 2.6, 14, 0,
             color=METAL, elevation=95, icon_key='disc_#b6b5b0')
custom_piece('prim_box', '水龙头出水口A', 963.5, 443, 2.6, 10, 2.6, 3 * V,
             color=METAL, elevation=103, icon_key='flat_#b6b5b0')
piece('toiletUnit', '马桶A', 1034, 418.9, 42, 68, 62, 0)
wall_mirror('卫生间A', 954.807, 443, 3 * V, 62, 72, 105)
custom_piece('prim_box', '卫生间地垫A', 1036, 480, 46, 28, 1, 0,
             color=SAGE, elevation=0, icon_key='flat_#8e9c88')

# ----------------------------- 全屋通用灯具 --------------------------------
# 吸顶灯统一可换光源；筒灯/射灯统一 75mm 开孔 + GU10；灯带统一 24V 10mm 标准段。
# 宠物房吸顶灯（40cm）避开天花板猫爬架。
custom_piece('prim_cyl', '宠物房全光谱吸顶灯（40cm·可换光源）', 360, 315, 40, 40, 5, 0,
             color='FFF7F4EC', elevation=275, icon_key='disc_#f7f4ec')
custom_piece('prim_cyl', '宠物房吸顶灯柔光罩', 360, 315, 34, 34, 1, 0,
             color='FFFFFBF2', elevation=274, icon_key='disc_#fffbf2')
# GU10 可换光源筒灯 10 盏（4000K，玄关/过道A 3、过道B 2、客厅 4、客餐过渡 1）
for name, px, py in [
    ('玄关/过道A-北', 905, 250), ('玄关/过道A-中', 930, 287), ('玄关/过道A-南', 915, 338),
    ('过道B-北', 907, 430), ('过道B-南', 902, 527),
    ('客厅-西北', 683, 560), ('客厅-东北', 799, 560),
    ('客厅-西南', 683, 788), ('客厅-东南', 799, 788),
    ('客餐过渡', 760, 495),
]:
    custom_piece('prim_cyl', f'筒灯（{name}·75mm开孔·GU10 7W 4000K）', px, py,
                 8, 8, 1.2, 0, color='FFF4F1EA', elevation=278.8, icon_key='disc_#f4f1ea')
# GU10 可换光源防眩射灯 8 盏（3000K；玄关端景 2、客厅 4、餐厅餐边 1、主卧梳妆台/衣柜前 1）
for name, px, py in [
    ('玄关端景-西', 898, 356), ('玄关端景-东', 941, 356),
    ('客厅电视墙-北', 606, 646), ('客厅电视墙-南', 606, 727),
    ('客厅沙发背景画', 834, 700), ('客厅展示柜', 606, 785),
    ('餐厅餐边/吧台', 604, 350),
    ('主卧梳妆台/衣柜前', 890, 675),
]:
    custom_piece('prim_cyl', f'防眩射灯（{name}·75mm开孔·GU10 5W 3000K）', px, py,
                 8, 8, 1.2, 0, color='FFF0D7B5', elevation=278.8, icon_key='disc_#f0d7b5')

# ---------------------------------------------------------------------------
# XML output
# ---------------------------------------------------------------------------
lines = []
lines.append("<?xml version='1.0' encoding='UTF-8'?>")
lines.append("<home version='5500' name='户型图.sh3d' camera='topCamera' wallHeight='280.0' furnitureSortedProperty='NAME'>")
lines.append("  <property name='Author' value='Generated from floor plan'/>")
lines.append("  <property name='Description' value='全屋改造方案：宠物房、电竞书房、主卧、客厅餐厅、厨房及双卫'/>")
lines.append("  <furnitureVisibleProperty name='NAME'/>")
lines.append("  <furnitureVisibleProperty name='WIDTH'/>")
lines.append("  <furnitureVisibleProperty name='DEPTH'/>")
lines.append("  <furnitureVisibleProperty name='HEIGHT'/>")
lines.append("  <furnitureVisibleProperty name='VISIBLE'/>")
# Default lighting: neutral white daylight (max lightColor) instead of the
# warm/yellow ambient. Xi'an compass (34.3416 N, 108.9398 E, radians) and a
# fixed 2026-06-21 12:00 CST camera time give bright noon natural light.
NOON_CST_MS = 1782014400000
lines.append("  <environment groundColor='FFDCDCDC' skyColor='FFBFE0FA' lightColor='FFFFFFFF' ceillingLightColor='FFFFFFFF' photoWidth='400' photoHeight='300' photoAspectRatio='VIEW_3D_RATIO' photoQuality='1' videoWidth='320' videoAspectRatio='RATIO_4_3' videoQuality='0' videoFrameRate='25'/>")
lines.append("  <compass x='-270.0' y='1010.0' diameter='90.0' northDirection='0.0' longitude='1.901358' latitude='0.599374' timeZone='Asia/Shanghai'/>")
lines.append(f"  <observerCamera attribute='observerCamera' lens='PINHOLE' x='430.0' y='760.0' z='165.0' yaw='0.0' pitch='0.0' fieldOfView='1.0471976' time='{NOON_CST_MS}'/>")
lines.append(f"  <camera attribute='topCamera' lens='PINHOLE' x='670.0' y='450.0' z='1350.0' yaw='0.0' pitch='1.5707964' fieldOfView='1.0995575' time='{NOON_CST_MS}'/>")

for p in furn:
    attrs = []
    if p['catalogId']:
        attrs.append(f"catalogId='{p['catalogId']}'")
    attrs += [f"name='{html.escape(p['name'], quote=True)}'", f"creator='{p['creator']}'",
              f"model='{p['model']}'", f"icon='{p['icon']}'", f"planIcon='{p['icon']}'",
              f"x='{f(p['x'])}'", f"y='{f(p['y'])}'",
              f"angle='{f(p['angle'])}'", f"width='{f(p['width'])}'", f"depth='{f(p['depth'])}'",
              f"height='{f(p['height'])}'"]
    if p.get('elevation') is not None:
        attrs.append(f"elevation='{f(p['elevation'])}'")
    if p['color']:
        attrs.append(f"color='{p['color']}'")
    if p['modelSize']:
        attrs.append(f"modelSize='{p['modelSize']}'")
    if p['extra']:
        attrs.append(p['extra'])
    lines.append("  <pieceOfFurniture " + ' '.join(attrs) + "/>")

for d in doors:
    attrs = []
    if d['catalogId']:
        attrs.append(f"catalogId='{d['catalogId']}'")
    attrs += [f"name='{html.escape(d['name'], quote=True)}'",
              f"creator='{d['creator']}'", f"model='{d['model']}'", f"icon='{d['icon']}'"]
    if d['creator'] == 'Custom':
        attrs.append(f"planIcon='{d['icon']}'")
    attrs += [f"x='{f(d['x'])}'", f"y='{f(d['y'])}'", f"angle='{f(d['angle'])}'",
              f"width='{f(d['width'])}'", f"depth='{f(d['depth'])}'", f"height='{f(d['height'])}'"]
    if 'elevation' in d:
        attrs.append(f"elevation='{f(d['elevation'])}'")
    if d.get('color'):
        attrs.append(f"color='{d['color']}'")
    if d['extra']:
        attrs.append(d['extra'])
    if d.get('sash'):
        lines.append("  <doorOrWindow " + ' '.join(attrs) + ">")
        lines.append("    " + d['sash'])
        lines.append("  </doorOrWindow>")
    else:
        lines.append("  <doorOrWindow " + ' '.join(attrs) + "/>")

for w in walls:
    attrs = [f"id='{w['id']}'"]
    if 'start' in links[w['id']]:
        attrs.append(f"wallAtStart='{links[w['id']]['start']}'")
    if 'end' in links[w['id']]:
        attrs.append(f"wallAtEnd='{links[w['id']]['end']}'")
    attrs += [f"xStart='{f(w['x1'])}'", f"yStart='{f(w['y1'])}'",
              f"xEnd='{f(w['x2'])}'", f"yEnd='{f(w['y2'])}'",
              f"height='{f(w['height'])}'", f"thickness='{f(w['thickness'])}'",
              "pattern='reversedHatchUp'", f"topColor='{WALL_TOP_COLOR}'",
              f"leftSideColor='{WALL_ACCENT if w['accent'] else WALL_COLOR}'",
              f"rightSideColor='{WALL_ACCENT if w['accent'] else WALL_COLOR}'"]
    lines.append("  <wall " + ' '.join(attrs) + "/>")

for name, poly, floor_color, area_vis, ceiling_color in rooms:
    pts_cm = [(X(x), Y(y)) for x, y in poly]
    cx, cy, _ = polygon_centroid(pts_cm)
    tx, ty = label_targets[name]
    dx = X(tx) - cx
    dy = Y(ty) - cy
    attrs = [f"name='{html.escape(name, quote=True)}'", f"nameXOffset='{f(dx)}'", f"nameYOffset='{f(dy - 11)}'",
             f"areaVisible='{'true' if area_vis else 'false'}'"]
    if area_vis:
        attrs += [f"areaXOffset='{f(dx)}'", f"areaYOffset='{f(dy + 12)}'"]
    attrs += ["floorVisible='true'", f"floorColor='{floor_color}'",
              "floorShininess='0.04'",
              "ceilingVisible='true'", f"ceilingColor='{ceiling_color}'",
              "ceilingShininess='0.0'", "ceilingFlat='true'"]
    lines.append("  <room " + ' '.join(attrs) + ">")
    lines.append(f"    <texture attribute='floorTexture' name='{FLOOR_TEX_NAME}' creator='Custom' width='120.0' height='60.0' angle='0.0' image='{FLOOR_TEX_FILE}'/>")
    for x, y in poly:
        lines.append(f"    <point x='{f(X(x))}' y='{f(Y(y))}'/>")
    lines.append("  </room>")

for text, px, py, color, size in [
    ('餐厅', 720, 492, 'FF333333', 16),
    ('洗衣区', 1128, 437, 'FF333333', 14),
    ('折叠门', 946, 364, 'FF6B4A2F', 13),
]:
    lines.append(f"  <label x='{f(X(px))}' y='{f(Y(py))}' color='{color}'>\n"
                 f"    <textStyle fontSize='{size}.0'/>\n    <text>{html.escape(text)}</text>\n  </label>")
lines.append("</home>")
xml = '\n'.join(lines) + '\n'

out = '/home/mio/Projects/SweetHome/户型图.sh3d'
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
    z.writestr('Home.xml', xml.encode('utf-8'))
    for fn in sorted(resources):
        z.writestr(fn, resources[fn])
print('wrote', out, 'size', os.path.getsize(out))
print('walls', len(walls), 'rooms', len(rooms), 'doors/windows', len(doors),
      'furniture', len(furn), 'resources', len(resources))
for name, poly, _, _, _ in rooms:
    pts = [(X(x), Y(y)) for x, y in poly]
    _, _, a = polygon_centroid(pts)
    print(f"{name}: {a/10000:.2f} m2")
with open('/home/mio/Projects/SweetHome/Home.xml', 'w', encoding='utf-8') as fh:
    fh.write(xml)
