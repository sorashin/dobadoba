import math

import numpy as np
from build123d import Axis, Box, Cylinder, Edge, Face, Plane, Pos, Solid, Vector, Wire, mirror
from scipy.interpolate import PchipInterpolator

# --- 変えどころ ---
SEAT_Z, SEAT_T = 420, 26             # 座面の高さ、座板の厚み
ARM_Z, ARM_T = 625, 28               # 肘木の上面の高さと、脚の上での厚み
LINE = (433, 356, 384)               # 脚の中心線。中央からの距離（足先、高さ WAIST_Z、肘木の下）
WAIST_Z = 350                        # 脚が最も太い高さ
FOOT_Y, HEAD_Y = 179, 118            # 脚の前後の位置（足先、肘木の下）
FOOT, WAIST, HEAD = (24, 23), (57, 42), (29, 27)   # 脚の断面（X方向、Y方向）
FADE = (150, 108)                    # ふくらみが細くなるまでの距離（下、上）
RAIL_T, RAIL_H = (24, 29), (43, 72)  # 長い桁の厚みと高さ（中央、脚ぎわ）
RISE = 14                            # 肘側で、桁の上の縁を座板の縁までせり上げる高さ
CROSS_T, CROSS_H = (20, 25), (33, 70)
CROSS_TOP = 341                      # 横木の上面の高さ
DISH = 6                             # 座面のくぼみ
SWELL = 9                            # 肘側で、桁の内側をふくらませる厚み
SEAT_W, BEVEL = 390, 30              # 座板の奥行と、裏の斜め削りの幅
JOIN = 14                            # 肘木の裏から、脚との継ぎ目までの下がり
CLEAT_X = 300                        # 受け桟の位置
GAP = 4                              # 座板と脚の隙間
FLIP = True                          # True で肘木を右（+X）に置く

UNDER = SEAT_Z - SEAT_T              # 座板の裏の高さ
HEAD_Z = ARM_Z - ARM_T               # 長い脚の上端


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)


# --- 脚 ---
CURVE = np.polyfit((0, WAIST_Z, HEAD_Z), LINE, 2)   # 曲がり方が一定の、1本の弓なり


def leg_x(z):
    return np.polyval(CURVE, z)


def leg_y(z):
    return FOOT_Y + (HEAD_Y - FOOT_Y) * z / HEAD_Z


def flare(z):
    """長い脚の上端が、肘木の裏へ枝のように広がる分（X方向、Y方向）"""
    t = np.clip((z - HEAD_Z + 48) / 62, 0, 1)
    return 5 * t ** 2.6, 38 * t ** 2.6


def leg_size(z, spread=False):
    """接合部で最も太く、足先と肘木の下へ止まらずに細くなる"""
    d, far, end = ((WAIST_Z - z, WAIST_Z, FOOT) if z < WAIST_Z else (z - WAIST_Z, HEAD_Z - WAIST_Z, HEAD))
    r = FADE[0 if z < WAIST_Z else 1]
    g = lambda v: math.exp(-abs(v / r) ** 2.2)
    f = (g(d) - g(far)) / (1 - g(far))
    return [a + (b - a) * f + e for a, b, e in zip(end, WAIST, flare(z) if spread else (0, 0))]


def drop(w, t, n=9):
    """しずく形の断面。+w/2 の稜線が外を向く。桁を受ける内側はふっくらさせる"""
    m = -.13 * w
    a = [math.pi / 2 * i / n for i in range(n + 1)]
    half = [(w / 2 + (m - w / 2) * (1 - math.cos(v)), (1 - math.cos(v) ** 1.7) * t / 2) for v in a]
    half += [(m - (w / 2 + m) * math.sin(v), max(math.cos(v), 0) ** .8 * t / 2) for v in a[1:]]
    return half + [(p, -q) for p, q in reversed(half[1:-1])]


def leg_blank(top, spread=False):
    """中心線に直角な断面をつなぐ。前後の傾きは高さに比例させるので、曲がりは1つの平面に収まる"""
    rings = []
    for z in (np.concatenate([np.linspace(-30, HEAD_Z - 60, 40), np.linspace(HEAD_Z - 48, top, 12)]) if spread
              else np.linspace(-30, top + 30, 44)):
        a = math.atan(np.polyval(np.polyder(CURVE), z))
        pts = []
        for p, q in drop(*leg_size(z, spread)):
            zz = z - p * math.sin(a)
            pts.append(Vector(leg_x(z) + p * math.cos(a), leg_y(zz) + q - (.18 * flare(z)[1] if spread else 0), zz))
        rings.append(Wire([Edge.make_spline(pts + [pts[0]])]))
    s = Solid.loft(rings)
    return s & Pos(400, 150, top / 2) * Box(400, 300, top)


# --- 桁と横木 ---
def bulge(x):
    """肘側の桁が、細くなる座板の縁を追って内側へふくらむ割合"""
    return smooth((-x - 110) / 170) * (1 - .8 * smooth((-x - 285) / 65))


def beam(half, thick, height, z, rise=0, lean=0, swell=0):
    """上がほぼ平らで、下の縁が弓形の棒。脚ぎわで厚みも高さもふくらむ。X方向、中心は原点"""
    rings = []
    for x in np.linspace(-half, half, 41):
        u = abs(x) / half
        f = .45 * u ** 2 + .55 * u ** 8
        t, h = (a + (b - a) * f for a, b in zip((thick[0], height[0]), (thick[1], height[1])))
        t, top = t / 2, z + rise * smooth((-x + 60) / 160)
        side = [Vector(x, t * math.copysign(abs(math.cos(v)) ** .45, math.cos(v)),
                       z - h + h * .55 * (1 - abs(math.sin(v)) ** .75)) for v in np.linspace(0, math.pi, 17)]
        side[0], side[-1] = Vector(x, t, side[0].Z), Vector(x, -t, side[0].Z)
        b = swell * bulge(x)         # 内側（+Y）へのふくらみ
        put = lambda p: Vector(p.X, p.Y + (b * (.5 + p.Y / t / 2)) + lean * (p.Z - z + 32), p.Z)
        side = [put(p) for p in side]
        rings.append(Wire([Edge.make_line(put(Vector(x, -t, top)), put(Vector(x, t, top))),
                           Edge.make_line(put(Vector(x, t, top)), side[0]), Edge.make_spline(side),
                           Edge.make_line(side[-1], put(Vector(x, -t, top)))]))
    return Solid.loft(rings)


LEAN = (FOOT_Y - HEAD_Y) / HEAD_Z            # 桁も、脚と同じだけ内へ倒す
RAIL_Y = float(leg_y(362))
RAIL_END = float(leg_x(362) - WAIST[0] / 2 + 11)    # 桁の胴付き。脚のふくらみへ 11mm 沈める
CROSS_X = float(leg_x(318) - 3)
CROSS_END = float(leg_y(318) - WAIST[1] / 2 + 8)


def rail():
    """前の桁。-X が肘側。ほぞは肘側を高く、反対側は脚の上端を残すために低くする"""
    r = beam(RAIL_END, RAIL_T, RAIL_H, UNDER, RISE, LEAN, SWELL)
    r = r + Pos(-RAIL_END - 13.5, 0, 369) * Box(29, 14, 46) + Pos(RAIL_END + 13.5, 0, 363) * Box(29, 14, 40)
    for x in SCREWS:                 # 下から座板を留める穴。奥行方向に長い
        for d, z0, z1 in ((11, 300, UNDER - 20), (5.5, 300, UNDER + 1)):
            for y in (-1.5, 1.5):
                r = r - Pos(x, y, (z0 + z1) / 2) * Cylinder(d / 2, z1 - z0)
            r = r - Pos(x, 0, (z0 + z1) / 2) * Box(3, d, z1 - z0) if d > 9 else r - Pos(x, 0, (z0 + z1) / 2) * Box(d, 3, z1 - z0)
    r = r - Pos(-CLEAT_X, RAIL_Y - CLEAT_END - 6.5, UNDER - 15) * Box(14, 15.5, 20)
    return Pos(0, -RAIL_Y, 0) * r


SCREWS = (-100, 90, 280)
CLEAT_END = RAIL_Y - 13.3 - SWELL - 1.5            # 受け桟の胴付き（桁の内側の面）


def cleat():
    """座板の絞った所を裏から受ける桟。両端を桁の内側へほぞで差す"""
    c = Pos(0, 0, UNDER - 15) * Box(22, 2 * CLEAT_END, 30) + Pos(0, 0, UNDER - 15) * Box(14, 2 * CLEAT_END + 28, 20)
    for y in (-70, 70):
        c = c - Pos(0, y, UNDER - 15) * (Pos(0, -1.5, 0) * Cylinder(2.75, 40) + Pos(0, 1.5, 0) * Cylinder(2.75, 40) + Box(5.5, 3, 40))
    return Pos(-CLEAT_X, 0, 0) * c


def cross():
    c = beam(CROSS_END, CROSS_T, CROSS_H, CROSS_TOP)
    for s in (-1, 1):
        c = c + Pos(s * (CROSS_END + 11.5), 0, 303) * Box(25, 14, 58)
    return Pos(CROSS_X, 0, 0) * c.rotate(Axis.Z, 90)


# --- 座板 ---
def width(x):
    """座板の奥行の半分。両端は丸く閉じ、肘側だけ脚の間を通る細さへ絞る"""
    mid = 40                         # 最も広い所
    t = np.clip(np.where(x > mid, (x - mid) / (450 - mid), (mid - x) / (450 + mid)), 0, 1)
    cap = np.where(x > mid, (1 - t ** END[0]) ** (1 / END[1]), (1 - t ** 7) ** (1 / 3.2))
    neck = (leg_y(405) - leg_size(405)[1] / 2 - GAP) / (1 - ((mid + leg_x(405)) / (450 + mid)) ** 7) ** (1 / 3.2)
    return cap * (neck + (SEAT_W / 2 - neck) * smooth((x + 340) / 300))


END = (4.2, 3.6)                     # 反対側の端の丸さ


def outline():
    """上から見た輪郭。等間隔の点で返す"""
    u = np.linspace(0, 1, 3001) ** 4 * 450
    x = np.concatenate([-450 + u, 450 - u[-2::-1]])
    p = np.concatenate([np.stack([x, -width(x)], 1), np.stack([x, width(x)], 1)[-2:0:-1]])
    q = np.vstack([p, p[:1]])
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, s[-1], 97)[:-1]
    return np.stack([np.interp(t, s, q[:, 0]), np.interp(t, s, q[:, 1])], 1)


def seat():
    p = outline()
    d = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    nrm = np.stack([-d[:, 1], d[:, 0]], 1) / np.linalg.norm(d, axis=1)[:, None]
    rows = [(2.5 * (1 - math.sin(v)), 2.5 * (1 - math.cos(v))) for v in np.radians((0, 30, 60, 90))]
    rows += [(0, 6), (1, 9)] + [(BEVEL * u, 9 + 17 * v) for u, v in ((.2, .22), (.5, .53), (.78, .82), (.91, .95), (1, 1))]   # 裏の斜め削り
    s = Solid.loft([Wire([Edge.make_spline([Vector(*(a + b * o), SEAT_Z - t) for a, b in zip(p, nrm)], periodic=True)])
                    for o, t in rows])
    grid = []
    for x in np.linspace(-500, 500, 41):
        row = []
        for y in np.linspace(-220, 220, 25):
            r2 = ((x - 50) / 400) ** 2 + (y / 182) ** 2
            row.append(Vector(x, y, SEAT_Z - DISH * (1 - r2) ** 2 if r2 < 1 else SEAT_Z + .8 * (r2 - 1) ** 2))
        grid.append(row)
    s = s - Solid.extrude(Face.make_surface_from_array_of_points(grid), Vector(0, 0, 40))
    for x in SCREWS:
        for y in (-RAIL_Y, RAIL_Y):
            s = s - Pos(x, y, UNDER + 7) * Cylinder(1.75, 14)
    for y in (-70, 70):
        s = s - Pos(-CLEAT_X, y, UNDER + 7) * Cylinder(1.75, 14)
    return s


# --- 肘木 ---
def arm():
    """前端(-Y)は手のひらを載せる丸み、脚の上で厚く、後ろへ薄く流す"""
    x0 = -float(leg_x(HEAD_Z))
    #        y   幅   上面  厚み
    k = np.array([(-160, 46, 624.5, 27), (-118, 46, 625, 28), (-85, 43, 624.3, 25.5), (-40, 39, 622.8, 22.5),
                  (15, 37, 622, 22), (70, 37, 622.3, 23), (118, 37, 623.2, 24.5), (135, 33, 623.6, 19), (160, 27, 624, 12)], float)
    f = [PchipInterpolator(k[:, 0], k[:, i]) for i in (1, 2, 3)]
    rings, v = [], np.radians((80, 66, 52, 38, 24, 10))
    for y in np.concatenate([-128 - 24 * np.sin(v), np.linspace(-126, 124, 28), 126 + 24 * np.sin(v[::-1])]):
        w, z, t = (float(g(y)) for g in f)
        e = math.sqrt(1 - max((-128 - y) / 24, (y - 126) / 24, 0) ** 2)     # 両端を丸く閉じる
        z, w, t = z - t * (1 - e) * .45, w * e, t * e
        c = [(math.copysign(abs(math.cos(a)) ** .75, math.cos(a)) * w / 2,
              math.copysign(abs(math.sin(a)) ** .8, math.sin(a)) * t / 2) for a in np.linspace(0, 2 * math.pi, 25)[:-1]]
        rings.append(Wire([Edge.make_spline([Vector(x0 + p, y, z - t / 2 + q) for p, q in c], periodic=True)]))
    return Solid.loft(rings)


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。"""
    flip = lambda s, pl: mirror(s, about=pl)
    both = lambda s: [s, flip(s, Plane.XZ)]
    big = lambda s: s.solids().sort_by(lambda v: v.volume)[-1]
    joint = HEAD_Z - JOIN            # 脚と肘木の継ぎ目。肘木の裏のふくらみは、脚の線の続き
    whole = flip(flip(leg_blank(HEAD_Z + 14, True), Plane.YZ), Plane.XZ)       # 肘側の前
    above = Pos(0, 0, joint + 100) * Box(2000, 2000, 200)
    peg = Pos(-float(leg_x(joint)), -float(leg_y(joint)), joint + 11) * Cylinder(10, 24)
    a = arm()
    for t, g in zip(both(whole & above), both(peg)):
        a = a + t - g
    b = seat()
    room = [Pos(0, y, 0) * b for y in (-1.2, 0, 1.2)]                          # 座板が伸び縮みする余裕
    r_f, c_r = rail(), cross()
    c_l = flip(c_r, Plane.YZ)
    tall = whole - above - r_f - c_l + peg
    short = flip(leg_blank(UNDER + 13), Plane.XZ) - r_f - c_r                  # 反対側の前
    for v in room:
        r_f, short = r_f - v, short - v
    out = {}
    for n, v in (("leg_long", tall), ("leg_short", short), ("rail", r_f)):
        out[n + "_f"], out[n + "_b"] = both(big(v))
    out |= {"cross_arm": c_l, "cross_end": c_r, "cleat": cleat(), "seat": big(b), "arm": big(a)}
    return {n: flip(s, Plane.YZ) if FLIP else s for n, s in out.items()}
