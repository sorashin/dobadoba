"""金輪継ぎの二人椅子。左右X、前後Y（座の前縁の中央が0、後ろが+）、床Z=0、単位mm。"""
import math

import numpy as np
from build123d import (Axis, Box, Compound, Cylinder, Edge, Face, Plane, Polyline, Pos, Rot, SkipClean, Solid, Vector, Wire, extrude, fillet,
                       make_face, mirror)
from nanocct import TopoDS
from nanocct.BRepMesh import BRepMesh_IncrementalMesh
from nanocct.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from nanocct.ShapeUpgrade import ShapeUpgrade_ShapeDivideArea
from scipy.interpolate import CubicSpline, PchipInterpolator

# --- 笠木 ---
HALF, TOP, BOW, RISE, LEAN = 530, 760, 86, 68, 10          # 片側の長さ、中央の高さ、反り、両端の下がり、後ろへの傾き（度）
HOOK = 8                                                   # 脚より外で、さらに前へ回す量（先端）
YC = 481.5                                                 # 中央の芯の奥行
CREST_H = ((0, 80), (80, 79.3), (160, 76.8), (240, 73), (320, 68.3), (370, 61), (420, 53.6), (470, 45.6), (490, 39.6), (510, 31), (520, 27), (530, 24))
CREST_T = ((0, 32), (330, 32), (380, 30.8), (420, 28.8), (470, 25), (490, 22.4), (510, 19.4), (520, 18), (530, 17))
SWELL = 1                                                  # 脚が付く所だけ、なだらかに足す厚み
NOSE, NOSE_D = 20, 9.7                                                  # 先を丸める長さ（上下、前後）。どちらも先端で R7 以上
# --- 金輪継ぎ（笠木の中央の座標：x、前後 y'、高さ z'） ---
LAP, STEP, TIP_A = 90, 9, 6.5                              # 重なりの半分、段の高さの半分、先端での斜めの面の高さ
KEY, TAPER, KEY_LONG = (18.0, 17.2), (-16, 16), (-31, 24)  # 栓の幅（前、後ろ）、その位置、打つ前の長さの範囲
TONGUE = dict(r=11, out=7, t=8, zr=18, zl=-20)             # 半月の突起：半径、出、厚み、右の材と左の材での中心の高さ
CHAMFER = .6                                               # 継ぎ目の糸面
# --- 脚 ---
REAR_X, REAR_Y, FOOT_R = ((350, 380), (668, 320)), ((350, 405), (668, 444)), (462.4, 480)
REAR_W = ((0, 25), (60, 27.6), (130, 32.6), (200, 39), (262, 44.6), (285, 45.2), (376, 45.2), (420, 44.4), (480, 43.1), (540, 41.1), (600, 39.1), (640, 38.2), (720, 38))
REAR_D = ((0, 25), (60, 28.8), (130, 34.6), (200, 41.8), (262, 48.4), (285, 49.2), (376, 49.2), (420, 47.4), (480, 43.4), (540, 40), (600, 34.2), (668, 28.7), (720, 28))
FLARE = (632, 46, 6, .4)                                  # 笠木の下で広げ始める高さ、その長さ、左右と前後に増す量
FRONT_W = ((0, 24), (140, 30), (280, 41.5), (330, 44), (420, 44))
XS = 320                                                   # 笠木と後ろ脚の接合の位置
# --- 座と桁 ---
SEAT_Z, SEAT_T, SLOPE = 420, 28, math.tan(math.radians(3))
OUT = [(0, 0), (150, 1.6), (290, 7), (385, 16), (440, 29), (475, 51), (493, 86), (500, 135), (499, 190), (489, 246), (469, 298), (437, 341),
       (392, 376), (358, 392.5), (318, 398.8), (240, 400), (120, 400), (0, 400)]
EDGE = ((34, 28), (27, 26.6), (17, 23.3), (8, 19.2), (2.4, 15.2), (0, 10.5), (.5, 6.6), (2, 3.6), (5, 1.5), (10, .45), (17, 0))   # 縁の断面（内へ、下へ）
RAIL_T, RAIL_IN = 28, 4                                    # 左右の桁の厚み、脚の外の面からの控え
SIDE_H, LONG_H, LONG_T = (70, 95), {"front": (50, 70), "back": (50, 77)}, 26
LONG_Y = {"front": 57.5, "back": 399.5}
FIT = .1                                                   # ほぞの片側のゆるみ

unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)
pch = lambda t: PchipInterpolator(*np.array(t, float).T, extrapolate=True)
def soft(t, z, k=26): return np.mean([pch(t)(np.maximum(z + d, 0)) for d in np.linspace(-k, k, 15)], 0)
def smooth(t): t = np.clip(t, 0, 1); return t ** 3 * (t * (6 * t - 15) + 10)
def under(y): return SEAT_Z - SEAT_T - SLOPE * y


# --- 立体の道具 ---
def even(q, n):
    q = np.vstack([q, q[:1]]); l = np.r_[0, np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))]
    t = np.linspace(0, l[-1], n + 1)[:-1]
    return np.stack([np.interp(t, l, q[:, k]) for k in range(q.shape[1])], 1)


def sec(w, t, e=3., n=48, low=None):
    """角の丸い断面。1つ目の軸に w、2つ目に t。low は1つ目の軸のマイナス側だけの角の張り"""
    a = 2 * np.pi * np.arange(1440) / 1440; C, S = np.cos(a), np.sin(a); e = np.where(C < 0, low or e, e)
    return even(np.stack([w / 2 * np.sign(C) * abs(C) ** (2 / e), t / 2 * np.sign(S) * abs(S) ** (2 / e)], 1), n)


def loop(p): return Wire([Edge.make_spline([Vector(*map(float, v)) for v in p], periodic=True, parameters=np.linspace(0, 1, len(p) + 1).tolist())])


def loft(rings):
    b = BRepOffsetAPI_ThruSections(True, False); b.CheckCompatibility(False)
    for r in rings: b.AddWire(loop(r).wrapped)
    b.Build(); s = Solid(TopoDS.Solid(b.Shape()))
    return s if s.volume > 0 else Solid(TopoDS.Solid(b.Shape().Reversed()))


def big(s): return s.solids().sort_by(lambda v: v.volume)[-1]
def flip(s): return mirror(s, about=Plane.YZ)
def block(o, x, z, lx, ly, lz):
    """o を基準に、x と z の向きへそろえた箱。lx などは (始め, 終わり)"""
    p = Plane(origin=tuple(map(float, o)), x_dir=tuple(map(float, x)), z_dir=tuple(map(float, z)))
    return p.location * Pos(*[(a + b) / 2 for a, b in (lx, ly, lz)]) * Box(*[b - a for a, b in (lx, ly, lz)])


def tile(s):
    """形は変えずに、大きな曲面を小さな面に分ける。描画用の網が細かくそろう"""
    for area in (1300, 1800, 2600, 5000):
        d = ShapeUpgrade_ShapeDivideArea(s.wrapped); d.SetMaxArea(area); d.Perform()
        t = [v.fix() for v in Compound.cast(d.Result()).solids()]
        if len(t) == 1 and t[0].is_valid and abs(t[0].volume / s.volume - 1) < 2e-3: return t[0]
    return s


def mesh(s, fine=.03, angle=.06):
    """描画用の細かい網を先に作る。外形は先に測って覚えさせる（後から測ると網が粗く作り直される）"""
    box = s.bounding_box(); s.bounding_box = lambda *a, **k: box
    BRepMesh_IncrementalMesh(s.wrapped, fine, False, angle, True); return s


# --- 笠木 ---
TH = math.radians(LEAN); YP, ZP = np.array([0, math.cos(TH), -math.sin(TH)]), np.array([0, math.sin(TH), math.cos(TH)])
_h, _t = (CubicSpline(np.r_[-a[::-1, 0], a[1:, 0]], np.r_[a[::-1, 1], a[1:, 1]]) for a in (np.array([(x, np.mean([pch(t)(abs(x + d)) for d in (-8, -4, 0, 4, 8)])) for x in np.linspace(0, HALF, 54)]) for t in (CREST_H, CREST_T)))


def crest_c(x):
    f = (x / HALF) ** 2; g = max(abs(x) - XS, 0) / (HALF - XS)
    return np.array([x, YC - BOW * f - HOOK * g ** 2.2, TOP - RISE * f - float(_h(x)) / 2 * math.cos(TH)])


def crest_frame(x):
    T = unit(crest_c(x + .5) - crest_c(x - .5)); H = unit(ZP - T * (ZP @ T)); return T, H, np.cross(H, T)


def crest_rings(cut=0.):
    out = []; xs = np.r_[np.linspace(0, 400, 26), np.linspace(400, HALF - NOSE, 15)[1:]]
    end = lambda d, n: max(math.sqrt(1 - max(1 - d / n, 0) ** 2), .02)
    half = [(x, 1., 1.) for x in xs] + [(HALF - d, end(d, NOSE), end(d, NOSE_D)) for d in NOSE * (1 - np.sin( np.radians(np.r_[np.linspace(0, 80, 13)[1:], 84.5, 88])))]
    for x, *k in [(-x, a, b) for x, a, b in half[:0:-1]] + half:
        T, H, N = crest_frame(x); flat = 3 + 10 * math.exp(-((abs(x) - XS) / 48) ** 2)      # 脚が付く所だけ、下の面を平らにする
        t = float(_t(x)) + SWELL * math.exp(-((abs(x) - XS) / 60) ** 2)
        s = sec(float(_h(x)) - 2 * cut, t - 2 * cut, 3 if abs(x) < 420 else 3 - .6 * (abs(x) - 420) / 110, 48, flat if abs(x) < 460 else None)
        out.append(crest_c(x) + s * k @ np.array([H, N]))
    return out


O = crest_c(0); FR = Plane(origin=tuple(O), x_dir=(1, 0, 0), z_dir=tuple(-YP))     # 紙面が笠木の正面、手前が座る側


def local(p): d = np.asarray(p) - O; return np.stack([d @ [1, 0, 0], d @ YP, d @ ZP], -1)
def prism(poly, deep=200): return extrude(FR * make_face(Polyline(*poly, close=True)), deep, both=True)
def cbox(x, y, z): return FR.location * Pos(sum(x) / 2, sum(z) / 2, -sum(y) / 2) * Box(x[1] - x[0], z[1] - z[0], y[1] - y[0])


def wedge(y0, y1, h, grow=0.):
    """栓。左右の幅だけが、前から後ろへ細くなる"""
    w = lambda y: np.interp(y, TAPER, KEY) / 2 + (KEY[1] - KEY[0]) / 2 / (TAPER[1] - TAPER[0]) * (min(y - TAPER[0], 0) + max(y - TAPER[1], 0)) + grow
    top = Plane(origin=tuple(O + ZP * -h), x_dir=(1, 0, 0), z_dir=tuple(ZP))          # x、y'
    return extrude(top * make_face(Polyline((-w(y0), y0), (w(y0), y0), (w(y1), y1), (-w(y1), y1), close=True)), 2 * h)


def disc(x, zc, r, t):
    y = float(np.mean([local(q)[:, 1].min() + local(q)[:, 1].max() for q in [crest_c(x) + sec(60, 32) @ np.array(crest_frame(x)[1:])]])) / 2
    return FR.location * Pos(x, zc, -y) * Cylinder(r, t)


def scarf():
    """左右の材の型。平らな面だけで作り、最後に笠木の形で1度だけ切る"""
    s, a, A, k, j = STEP + .05, TIP_A, LAP, 8.4, TONGUE; line = lambda x: s - (s + a) * (x - k) / (A - k)
    L = [(-700, -200), (A, -200), (A, -a), (10.5, line(10.5)), (k, s - .3), (k, -s), (-k, -s), (-A, a), (-A, 200), (-700, 200)]     # (k, s-.3) は、滑らせるときの逃げ
    left, right = prism(L), prism([(-x, -z) for x, z in L]); hole = wedge(-80, 80, s)
    c = A + j["out"] - j["r"]
    tl, tr = disc(c, j["zl"], j["r"], j["t"]), disc(-c, j["zr"], j["r"], j["t"])
    gl, gr = disc(c, j["zl"], j["r"] + 1, j["t"] + .3), disc(-c, j["zr"], j["r"] + 1, j["t"] + .3)
    out = lambda sg: cbox((A, A + 40) if sg > 0 else (-A - 40, -A), (-60, 60), (-80, 80))
    return left - hole - (gr & out(-1)) + (tl & out(1)), right - hole - (gl & out(1)) + (tr & out(-1)), wedge(-60, 60, STEP)


def seams():
    """継ぎ目の線に沿う細い板。笠木の表面から CHAMFER の深さだけを、糸面として取る"""
    a, A, k, s = TIP_A, LAP, 9, STEP; w = CHAMFER / 2
    for p, q in (((-A, 70), (-A, a)), ((-A, a), (-k, -s)), ((-k, s), (k, s)), ((-k, -s), (k, -s)), ((k, s), (A, -a)), ((A, -a), (A, -70))):
        d = np.subtract(q, p) / math.dist(p, q); m = np.array([-d[1], d[0]]) * w; p, q = np.array(p) - d * w, np.array(q) + d * w
        yield prism([tuple(v) for v in (p - m, q - m, q + m, p + m)])


# --- 脚 ---
def path(start, pts, a, b):
    """傾きが a から b の高さの間で1度だけ変わる線。pts の2点を通る"""
    z = np.linspace(-30, 760, 1581); s = smooth((z - a) / (b - a)); I = np.r_[0, np.cumsum((s[1:] + s[:-1]) / 2 * np.diff(z))]; I = I - np.interp(0, z, I)
    p, q = np.linalg.solve([[h, np.interp(h, z, I)] for h, _ in pts], [v - start for _, v in pts])
    return CubicSpline(z, start + p * z + q * I)


_rx, _ry = path(FOOT_R[0], REAR_X, 350, 695), path(FOOT_R[1], REAR_Y, 150, 560)
def rear_c(z): return np.array([_rx(z), _ry(z), z])
def front_c(z): return np.array([463 - .27 * z + 9.2e-5 * z * z, 20 + .12 * z - 6.4e-5 * z * z, z])
def rear_size(z):
    k = np.clip((z - FLARE[0]) / FLARE[1], 0, 1) ** 2.2; return float(soft(REAR_W, z, 18)) + FLARE[2] * k, float(soft(REAR_D, z, 18)) + FLARE[3] * k


LEG_E = ((-30, 2.6), (150, 2.6), (262, 10), (386, 10), (440, 4.6), (490, 3.1), (540, 2.65), (632, 2.6), (672, 3.2), (760, 3.2))     # 後ろ脚の角の張り。穴の所だけ角を立て、壁を残す


def leg_rings(front):
    out = []; T = crest_frame(XS)[0]; turn = math.atan2(T[1], T[0])
    for z in np.linspace(-20, 410, 28) if front else np.linspace(-20, 716, 48):
        if front: w = d = float(soft(FRONT_W, z)); e = 2.6 + 7.4 * smooth((z - 215) / 95); r = 0
        else: w, d = rear_size(z); e = float(soft(LEG_E, z, 18)); r = turn * smooth((z - 450) / 190)
        q = sec(w, d, e); q = q @ np.array([[math.cos(r), math.sin(r)], [-math.sin(r), math.cos(r)]])
        out.append((front_c if front else rear_c)(z) + np.c_[q, np.zeros(len(q))])
    return out


# --- 桁。左右の桁は、脚の開きに合わせて傾ける ---
TILT = float(_rx(372) - _rx(278)) / (372 - 278); EX = unit([1, 0, -TILT]); EZ = unit([TILT, 0, 1])     # 桁の厚みと、高さの向き
MID = np.array([_rx(330) + 22.4, 0, 330.])                 # 後ろ脚の外の面の1点
TEN = {"front": (14.2, 24.2), "back": (14, 26)}             # 左右の桁のほぞ：脚の外の面からの位置。桁の中で内へ寄せ、脚の外の壁を厚く残す
TEN_R = 2                                                  # 桁のほぞと穴の四隅の丸み


def along(s, axis, r):
    """axis に平行な4本の角を丸める"""
    return fillet(s.edges().filter_by(axis), r)


def slab(o0, o1, y, z, r):
    """脚の外の面から o0〜o1 の所の、傾いた箱。z は床からの高さ"""
    return along(block(MID, EX, EZ, (-o1, -o0), y, (-400, 400)) & Pos(300, sum(y) / 2, sum(z) / 2) * Box(700, y[1] - y[0] + 1, z[1] - z[0]), Axis.Y, r)


def side_tenon(n, g=0.):
    """左右の桁のほぞ。g を渡すと、1深いほぞ穴"""
    (a, b), d = TEN[n], 1 if g else 0
    if n == "front": y = float(front_c(345)[1] + 22); return slab(a - g, b + g, (y - 30 - d, y + 8), (323.6 - g, 375.6 + g), TEN_R)
    y = float(rear_c(325)[1] - 24.4); return big(slab(a - g, b + g, (y - 12, y + 60), (280 - g, 368.5 + g), TEN_R) & rear_tip(36 + d))


SH = dict(f=0., r=0.)                                      # 左右の桁の胴付きの奥行（parts で測る）


def side_low(y):
    w = np.clip((y - 76) / (381 - 76), -.1, 1.12); return under(y) - SIDE_H[0] - (SIDE_H[1] - SIDE_H[0]) * np.sign(w) * abs(w) ** 1.6


def plate(low, high, thick, plane, r=5):
    """上がまっすぐ、下が曲線の板。下の2本の縁を丸める"""
    P = [Vector(*map(float, p)) for p in low]; e = Edge.make_spline([plane.from_local_coords(p) for p in P])
    a, b, c, d = (plane.from_local_coords(Vector(*map(float, p))) for p in (low[0], (low[0][0], high), (low[-1][0], high), low[-1]))
    f = Face(Wire([e, Edge.make_line(a, b), Edge.make_line(b, c), Edge.make_line(c, d)])); n = Vector(plane.z_dir) * thick
    s = Solid.extrude(f, n); m = plane.from_local_coords(Vector(*map(float, low[len(low) // 2])))
    es = [min(s.edges(), key=lambda q: (q @ .5 - m - v).length + abs(q.length - e.length)) for v in (Vector(0, 0, 0), n)]
    return fillet(es, r)


def side_rail():
    o = MID - EX * (RAIL_IN + RAIL_T); p = Plane(origin=tuple(o), x_dir=(0, 1, 0), z_dir=tuple(-EX)); v = (p.to_local_coords(Vector(*(o + EZ))).Y)
    return plate([(y, v * (side_low(y) - o[2]) / EZ[2]) for y in np.linspace(56, 408, 15)], v * 80, -RAIL_T, p)


def long_rail(n):
    y = LONG_Y[n]; m, e = LONG_H[n]; p = Plane(origin=(0, y + LONG_T / 2, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0)); y0 = under(y)
    return plate([(x, y0 - m - (e - m) * min(abs(x) / 363, 1) ** 2.8) for x in np.linspace(-388, 388, 41)], y0 + 14, LONG_T, p)


LONG_TEN = {"front": (324, 376), "back": (299, 361)}       # 長い桁のほぞの高さの範囲
LONG_DEEP = {"front": (14, 14.5), "back": (12.5, 13)}      # ほぞの長さ、穴の深さ
LONG_SHIFT = {"front": -2, "back": 4.5}                    # 桁の中央から、ほぞを後ろへ寄せる量。脚の傾きで薄くなる側の壁を残す
def rear_face(z): return float(rear_c(z)[1]) - rear_size(z)[1] / 2


def rear_tip(deep):
    """後ろ脚の前の面から deep 以上入った所で、面と平行に切る型"""
    a, b = rear_face(280), rear_face(368.5); line = lambda z: a + (b - a) * (z - 280) / 88.5
    o = deep + max(rear_face(z) - line(z) for z in np.linspace(280, 368.5, 30)); t = unit([0, b - a, 88.5])
    return block((0, line(325) + o, 325), (1, 0, 0), t, (-900, 900), (-400, 0) if np.cross(t, (1, 0, 0))[1] > 0 else (0, 400), (-400, 400))


def long_end(n):
    """長い桁の端を、脚の内の面から 2 入った所で切る型。脚の角の丸みに沿う薄いひれを残さない"""
    c = block(MID, EX, EZ, (-900, -(45 if n == "back" else 44) + 2), (-100, 600), (-400, 400)); return c & flip(c)


def long_tenon(n, g=0.):
    """長い桁のほぞ。g を渡すとほぞ穴。先は、脚の開きと平行に切る"""
    y, (z0, z1), long = LONG_Y[n] + LONG_SHIFT[n], LONG_TEN[n], LONG_DEEP[n][1 if g else 0]
    return along(Pos(360, y, (z0 + z1) / 2) * Box(160, 10 + 2 * g, z1 - z0 + 2 * g), Axis.X, TEN_R) & block(MID, EX, EZ, (-400, -(45 if n == "back" else 44) + long), (-100, 600), (-400, 400))


# --- 座 ---
def outline(n=220):
    h = np.array(OUT, float) * (.998, .99) + (0, 2); p = np.vstack([h, (h * [-1, 1])[-2:0:-1], h[:1]]); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1) ** .5)]
    return even(CubicSpline(s, p, bc_type="periodic")(np.linspace(0, s[-1], 6001))[:-1], n)


def dish(x, y):
    """2人分の浅いくぼみ。間は細い尾根で分ける"""
    r = np.clip(1 - ((abs(x) - 245) / 232) ** 2 - ((y - 214) / 176) ** 2, 0, 1); return .45 + 7.5 * r ** 1.5


def seat():
    p = outline(); d = np.roll(p, -1, 0) - np.roll(p, 1, 0); n = np.c_[-d[:, 1], d[:, 0]] / np.linalg.norm(d, axis=1)[:, None]
    wide = np.where(True, 1 + 1.2 * smooth((abs(p[:, 0]) - 400) / 80) - .85 * smooth((p[:, 1] - 335) / 40) * (1 - smooth((abs(p[:, 0]) - 385) / 60)), 1)[:, None]     # 裏の斜めは、左右で広く、後ろの桁の上では狭く
    wide = wide * (1 - .55 * np.exp(-((abs(p[:, 0]) - 384) / 48) ** 2) * (p[:, 1] < 150))[:, None]
    rings = [np.c_[p + n * (k * (wide if t > 12 else 1)), SEAT_Z - SLOPE * p[:, 1] - t] for k, t in EDGE]
    for r in rings: r[:, 2] += SLOPE * (p[:, 1] - r[:, 1])
    body = loft(rings)
    top = Face.make_surface_from_array_of_points([[Vector(x, y, SEAT_Z - SLOPE * y - float(dish(x, y))) for y in np.linspace(-40, 440, 49)] for x in np.linspace(-540, 540, 109)])
    body = big(body - Solid.extrude(top, Vector(0, 0, 40)))
    y0 = min(float(rear_c(z)[1]) - rear_size(z)[1] / 2 for z in (370, 385, 400)) - 3; x0 = float(_rx(401)) - 22.5 - 3
    # 後ろ脚をよける切り欠き。奥の隅はR6、後ろの角は R で丸める
    R = 12; o = outline(2000); yb = float(np.interp(x0 - R, *o[(o[:, 0] > 200) & (o[:, 1] > 330)][np.argsort(o[(o[:, 0] > 200) & (o[:, 1] > 330)][:, 0])].T)) + .1
    q = lambda c, r, a, b: [(c[0] + r * math.cos(t), c[1] + r * math.sin(t)) for t in np.radians(np.linspace(a, b, 13))]
    pts = q((x0 + 6, y0 + 6), 6, 270, 180) + q((x0 - R, yb - R), R, 0, 90) + [(x0 - R, yb + 40), (x0 + 120, yb + 40), (x0 + 120, y0)]
    n = extrude(Plane(origin=(0, 0, 340)) * make_face(Polyline(*pts, close=True)), 100)
    for c in (n, flip(n)): body = big(body - c)
    return body


# --- 座を留めるコマ（桁の内の面の溝に、舌を差す） ---
BUTTON_X = (-210, 0, 210)
def button(n, x, groove=False):
    y, s = LONG_Y[n], 1 if n == "front" else -1; f = y + s * LONG_T / 2; o = np.array([x, f, under(f)]); ny = unit([0, 1, -SLOPE]); nz = unit([0, SLOPE, 1])
    at = lambda lx, ly, lz: block(o, (1, 0, 0), nz, lx, sorted(s * v for v in ly), lz)
    if groove: return at((-20, 20), (-10, 5), (-19, -10))
    return big(at((-15, 15), (4, 34), (-18, -.02)) + at((-15, 15), (-7, 5), (-18, -10.05)))


def screw_hole():
    """左右の桁の中央の1点だけで、座の前後の位置を決める木ねじの穴"""
    y = 228; o = MID - EX * (RAIL_IN + RAIL_T / 2); o = o + EZ * ((under(y) - o[2]) / EZ[2]); p = Plane(origin=(float(o[0]), y, float(o[2])), z_dir=tuple(EZ)).location
    return p * Pos(0, 0, -20) * Cylinder(2.5, 60) + p * Pos(0, 0, -90) * Cylinder(5, 120)


def peg(g=0., deep=40.):
    """後ろ脚の上のほぞ。笠木の曲がりに合わせて回し、左右とも笠木の傾きの向きへ平行に立てる"""
    T, H, N = crest_frame(XS); x = unit(T - ZP * (T @ ZP)); low = crest_c(XS) - H * float(_h(XS)) / 2
    s = block(low, x, ZP, (-15 - g, 15 + g), (-6 - g, 6 + g), (-30, deep + (1 if g else 0)))
    return fillet([e for e in s.edges() if abs(e.length - 30 - deep - (1 if g else 0)) < .01], 5)


def key_long():
    """打つ前の、長いままの栓"""
    return wedge(*KEY_LONG, STEP)


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。"""
    with SkipClean():
        body, inner = tile(loft(crest_rings())), loft(crest_rings(CHAMFER))
        L, R, K = scarf(); left, right, key = big(body & L), big(body & R), big(body & K)
        for t in seams():
            for c in (t - inner).solids():
                if (body & c).volume < .5: continue
                left, right = big(left - c), big(right - c)
        hole = peg(FIT); right, left = big(right - hole), big(left - flip(hole))
        floor = Pos(0, 200, -50) * Box(1400, 900, 100); roof = Plane(origin=(0, 200, under(200)), z_dir=(0, SLOPE, 1)).location * Pos(0, 0, 60) * Box(1400, 1000, 120)
        lr0, lf0 = big(tile(loft(leg_rings(False))) - floor), big(tile(loft(leg_rings(True))) - floor - roof)
        lr = big(lr0 - body - (peg_zone()))
        lr = big(lr + big(peg() & body))
        side, front, back = (big(s - roof) for s in (side_rail(), long_rail("front"), long_rail("back")))
        tf, tr = side_tenon("front"), side_tenon("back"); hf, hr = side_tenon("front", FIT), side_tenon("back", FIT)
        side = big(big(side - lf0) - lr0); side = big(side + (tf & lf0) + (tr & lr0) - screw_hole())
        out = {}
        for n, leg in (("front", lf0), ("back", lr0)):
            r = front if n == "front" else back; r = big(big(big(r - leg) - flip(leg)) & long_end(n)); t = big(long_tenon(n) & leg)
            r = big(r + t + flip(t))
            for x in BUTTON_X: r = big(r - button(n, x, True))
            out["rail_" + n] = r
        lf = big(big(lf0 - hf) - long_tenon("front", FIT)); lr = big(big(lr - hr) - long_tenon("back", FIT))
        out = {"crest_l": left, "crest_r": right, "key": key, "leg_rear_l": flip(lr), "leg_rear_r": lr, "leg_front_l": flip(lf), "leg_front_r": lf,
               "rail_side_l": flip(side), "rail_side_r": side, **out, "seat": seat()}
        for n in ("front", "back"):
            for i, x in enumerate(BUTTON_X): out[f"button_{n}_{i + 1}"] = button(n, x)
    for n in out:
        if n.startswith(("crest", "leg")): mesh(out[n], .007, .05); continue
        mesh(out[n])
    return out


def peg_zone():
    """胴付きより上に残った脚の切れ端を落とす"""
    T, H, N = crest_frame(XS)
    return block(crest_c(XS) - H * (float(_h(XS)) / 2 - 4.5), T, H, (-80, 80), (-80, 80), (0, 140))
