import math

import numpy as np
from build123d import Axis, Box, Compound, Cylinder, Edge, Face, Plane, Pos, Solid, Vector, Wire, chamfer, fillet, mirror
from nanocct.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from nanocct import TopoDS
from nanocct.ShapeUpgrade import ShapeUpgrade_ShapeDivideArea
from scipy.interpolate import CubicSpline, PchipInterpolator

# --- 変えどころ ---
TOP_F, SLOPE = 430, 17 / 395         # 座の前縁の高さと、後ろへの下がり
SEAT_T, DISH, THIGH = 34, 11, 4.5      # 座板の元の厚み、くぼみ、ももの溝
WAIST = (166, 165, 360)              # 後ろ脚の、いちばん太い所の中心
SPREAD = (84, 70)                    # くびれから足先、背の下までの開き（弓の面の中で測る）
TIGHT = 500                          # 小さいほど、くびれに曲がりが集まる。大きいと一定の曲がり
DIR = (.68, .733)                    # 弓の面の向き（外、後ろ）
FOOT, BELLY, NECK = (25, 23), (56, 42), (29, 25)   # 後ろ脚の断面（弓の面の中、直角方向）
FADE = (168, 115)                    # ふくらみが細くなるまでの距離（下、上）
JOINT = 640                          # 脚の線が、背木へ曲がり始める高さ
CREST_Z, CREST_H, CREST_T = 745, (100, 40), (20, 28)    # 背木の上の縁、高さ（中央、端）、厚み
CROWN, CREST_W, CORNER = 22, 212, (.56, .56)      # 上の縁の山なり、木の葉形の広がり、角の丸み
CREST_X, CREST_R, LEAN = 112, 525, 13          # 背木の角が始まる位置、平面の丸み、傾き
F_TOP, F_FOOT = (184, -148), (224, -192)       # 前脚（座の裏、足先）
F_WAIST, F_BELLY, F_FADE = 345, (44, 39), 150  # 前脚のいちばん太い高さ、その断面、細くなるまでの距離
F_TURN, F_HAND = (270, 368), (.7, .96)         # 前脚の内と外の線が、桁へ曲がり始める高さと、角の張り
F_LOW, F_LAP = (25, 33), (18, 18)          # 前の桁の下の縁（座板の裏からの下がり。中央、角）、上の削り代
F_RAIL_X, F_RAIL_T, F_BULGE = 84, (19, 27), 11 # 前の桁の角が終わる位置、厚み（中央、角）、前へのふくらみ
SPLIT, F_SPLIT = 176, 150            # 背木と後ろ脚、前の桁と前脚の継ぎ目（左右の位置）
SIDE = dict(h_end=(88, 74), h_mid=33, t=(19, 27, 23), flat=20)         # 左右の桁（高さは前、後ろ。厚みは中央、前、後ろ）
BACK = dict(h_end=(106, 106), h_mid=38, t=(21, 28, 28), flat=20)           # 後ろの桁


def under(y):
    return TOP_F - SEAT_T - SLOPE * (y + 200)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)


def drop(w, t, n=60):
    """しずく形の断面。+w/2 の稜線が外を向く。内側はふっくらさせる"""
    m = -.13 * w
    a = [math.pi / 2 * i / n for i in range(n + 1)]
    half = [(w / 2 + (m - w / 2) * (1 - math.cos(v)), (1 - math.cos(v) ** 1.7) * t / 2) for v in a]
    half += [(m - (w / 2 + m) * math.sin(v), max(math.cos(v), 0) ** .8 * t / 2) for v in a[1:]]
    return np.array(half + [(p, -q) for p, q in reversed(half[1:-1])])


def leaf(h, t, n=120):
    v = [math.pi * i / n for i in range(n + 1)]
    half = [(h / 2 * math.cos(a), t / 2 * abs(math.sin(a)) ** .62) for a in v]
    return np.array(half + [(p, -q) for p, q in reversed(half[1:-1])])


def even(p, n=32):
    """輪郭の点を等間隔に近づけて取り直し、角を小さな丸みにする"""
    q = np.vstack([p, p[:1]])
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, l[-1], n + 1)[:-1]
    return np.stack([np.interp(t, l, q[:, k]) for k in range(q.shape[1])], 1)


def melt(w, t, f):
    return even(drop(w, t) * (1 - f) + leaf(w, t) * f)


def ring(c, H, N, pts):
    return loop([c + p * H + q * N for p, q in pts])


def loop(pts):
    """閉じた輪。どの断面も同じ刻みにそろえる"""
    return Wire([Edge.make_spline([Vector(*p) for p in pts], periodic=True, parameters=np.linspace(0, 1, len(pts) + 1).tolist())])


def loft(wires):
    """断面を順につなぐ。輪の始点をそろえたまま使う"""
    b = BRepOffsetAPI_ThruSections(True, False)
    b.CheckCompatibility(False)
    for w in wires:
        b.AddWire(w.wrapped)
    b.Build()
    return Solid(TopoDS.Solid(b.Shape()))


unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)


# --- 後ろ脚と背木 ---
def bow(z):
    """弓の開き。くびれで0"""
    k = z - WAIST[2]
    far, s = np.where(k < 0, WAIST[2], 700 - WAIST[2]), np.where(k < 0, SPREAD[0], SPREAD[1])
    f = lambda v: np.sqrt(1 + (v / TIGHT) ** 2) - 1
    return s * f(k) / f(far)


def rear_c(z):
    return np.array([WAIST[0] + DIR[0] * bow(z), WAIST[1] + DIR[1] * bow(z), z], float)


def rear_size(z):
    d, far, end, r = ((WAIST[2] - z, WAIST[2], FOOT, FADE[0]) if z < WAIST[2] else
                      (z - WAIST[2], 700 - WAIST[2], NECK, FADE[1]))
    g = lambda v: math.exp(-abs(v / r) ** 2.1)
    f = (g(d) - g(far)) / (1 - g(far))
    return [a + (b - a) * f for a, b in zip(end, BELLY)]


def rear_ring(z, side=1):
    T = unit(rear_c(z + 1) - rear_c(z - 1))
    d = np.array([*DIR, 0.])
    H, mx = unit(d - T * (d @ T)), np.array([side, 1, 1])
    return ring(rear_c(z) * mx, H * mx, np.cross(T, H) * mx, melt(*rear_size(z), .55 * smooth((z - 470) / (JOINT - 470))))


def corner(a, ta, mid, xb, reach, w0, d, up, hx, th, f0, n=11):
    """脚の先 a から角を回り、横の線 mid へつなぐ。断面も、しずく形から木の葉形へ少しずつ変える"""
    b, tb = mid(xb), unit(mid(xb - 1) - mid(xb + 1))
    L = np.linalg.norm(b - a)
    P = [a, a + ta * L * reach[0], b - tb * L * reach[1], b]
    bez = lambda t: (1 - t) ** 3 * P[0] + 3 * t * (1 - t) ** 2 * P[1] + 3 * t * t * (1 - t) * P[2] + t ** 3 * P[3]
    dbez = lambda t: unit(3 * (1 - t) ** 2 * (P[1] - P[0]) + 6 * t * (1 - t) * (P[2] - P[1]) + 3 * t * t * (P[3] - P[2]))
    rows = [(bez(t), dbez(t)) for t in np.linspace(0, 1, 13)]
    rows += [(mid(x), unit(mid(x - 1) - mid(x + 1))) for x in np.linspace(xb, 0, n)[1:]]
    s = np.concatenate([[0], np.cumsum([np.linalg.norm(q[0] - p[0]) for p, q in zip(rows, rows[1:])])])
    sb, out = s[12], []
    for (c, T), v in zip(rows, s):
        R = d + (up - d) * smooth(v / sb)
        H = unit(R - T * (R @ T))
        h = w0[0] + (hx(c[0]) - w0[0]) * smooth(v / sb)
        t = w0[1] + (th[1] - w0[1]) * smooth(v / sb) + (th[0] - th[1]) * smooth((v - sb * .6) / (s[-1] - sb * .6))
        out.append((c, H, np.cross(T, H), melt(h, t, f0 + (1 - f0) * smooth(v / (sb * 1.25)))))
    return out


def ribbon(legs, right, x):
    """脚と横木を、x の位置で分ける前の形で返す。両方が継ぎ目のまわりの断面を共有するので、線は折れない"""
    mx = np.array([-1, 1, 1])
    j = next(i for i, q in enumerate(right) if q[0][0] < x)
    turn = right[max(j - 5, 0):]
    bar = [ring(*q) for q in turn] + [ring(c * mx, H * mx, N * mx, p) for c, H, N, p in turn[-2::-1]]
    p, q = right[j - 1], right[j]
    k = (p[0][0] - x) / (p[0][0] - q[0][0])
    at, H = p[0] + (q[0] - p[0]) * k, unit((p[1] + (q[1] - p[1]) * k) * [0, 1, 1])
    return loft(legs + [ring(*q) for q in right[:j + 4]]), loft(bar), Plane(origin=tuple(at), x_dir=(1, 0, 0), z_dir=tuple(H))


def rear_arch():
    """後ろ脚と背木。脚の線が角を回り、そのまま中央の木の葉形へ広がる"""
    lean = math.radians(LEAN)
    hx = lambda x: CREST_H[1] + (CREST_H[0] - CREST_H[1]) * math.cos(min(abs(x) / CREST_W, 1) * math.pi / 2) ** 1.6
    y0 = rear_c(CREST_Z - 25)[1] + CREST_X ** 2 / 2 / CREST_R - 2
    def mid(x):
        z = CREST_Z - CROWN * (x / 180) ** 2 - hx(x) / 2
        return np.array([x, y0 - x * x / 2 / CREST_R + (z - 695) * math.tan(lean), z])
    right = corner(rear_c(JOINT), unit(rear_c(JOINT + 1) - rear_c(JOINT - 1)), mid, CREST_X, CORNER, rear_size(JOINT),
                   np.array([*DIR, 0.]), np.array([0, math.sin(lean), math.cos(lean)]), hx, CREST_T, .55)
    return ribbon([rear_ring(z) for z in np.linspace(-20, JOINT, 29)[:-1]], right, SPLIT)


def front_arch():
    """前脚と前の桁。内側の線は、足先から大きな弧で桁の下の縁になり、反対の脚へ下りる。外側の線は座板の角の下で曲がる。
    内と外の2本の線を扇のように結んで断面を並べるので、角だけが広く、桁の中央と足先が細い"""
    v = np.subtract(F_FOOT, F_TOP)
    L = np.linalg.norm(v)
    d = np.array([*(v / L), 0.])
    c = lambda z: np.array([*F_TOP, z], float) + d * L * max(F_WAIST - z, 0) ** 2 / F_WAIST ** 2
    g = lambda k: math.exp(-abs(k / F_FADE) ** 2.1)
    def size(z):
        f = (g(max(F_WAIST - z, 0)) - g(F_WAIST)) / (1 - g(F_WAIST))
        return [a + (b - a) * f for a, b in zip(FOOT, F_BELLY)]
    side = lambda z, s: c(z) + d * s * size(z)[0] / 2           # 脚の外の線（s=1）と内の線（s=-1）
    y = lambda x: F_TOP[1] - F_BULGE * (1 - (x / F_TOP[0]) ** 2)
    low = lambda x: np.array([x, y(x), under(y(x)) - F_LOW[0] - (F_LOW[1] - F_LOW[0]) * (x / F_RAIL_X) ** 2])
    top = lambda x: np.array([x, y(x), under(y(x)) + F_LAP[0] + (F_LAP[1] - F_LAP[0]) * smooth(x / F_RAIL_X)])
    def bend(f, z, g, hand):
        a, b = f(z), g(F_RAIL_X)
        ta, tb = unit(f(z + 1) - f(z - 1)), unit(g(F_RAIL_X - 1) - g(F_RAIL_X + 1))
        n = [abs(b[2] - a[2]), np.linalg.norm((b - a)[:2])]
        P = [a, a + ta * n[0] * hand, b - tb * n[1] * hand, b]
        return lambda t: (1 - t) ** 3 * P[0] + 3 * t * (1 - t) ** 2 * P[1] + 3 * t * t * (1 - t) * P[2] + t ** 3 * P[3]
    inn, out = bend(lambda z: side(z, -1), F_TURN[0], low, F_HAND[0]), bend(lambda z: side(z, 1), F_TURN[1], top, F_HAND[1])
    pairs, lag = [], F_TURN[1] - F_TURN[0]
    for z in np.linspace(-20, F_TURN[0], 17)[:-1]:
        zo = z + lag * smooth((z - 110) / (F_TURN[0] - 110) * .5) * 2
        pairs.append((side(z, -1), side(zo, 1), size((z + zo) / 2)[1], .8 * smooth((z - 60) / 200)))
    for t in np.linspace(0, 1, 13):
        pairs.append((inn(t), out(t), F_BELLY[1] + (F_RAIL_T[1] - F_BELLY[1]) * smooth((t - .35) / .65), .8 + .2 * t))
    for x in np.linspace(F_RAIL_X, 0, 9)[1:]:
        pairs.append((low(x), top(x), F_RAIL_T[0] + (F_RAIL_T[1] - F_RAIL_T[0]) * smooth(x / F_RAIL_X), 1))
    m = np.array([(p + q) / 2 for p, q, *_ in pairs])
    T = np.gradient(m, axis=0)
    T[-1] = (-1, 0, 0)
    rows = []
    for (p, q, t, f), k, e in zip(pairs, m, T):
        H = unit(q - p)
        rows.append((k, H, unit(np.cross(e, H)), melt(np.linalg.norm(q - p), t, f)))
    return ribbon([], rows, F_SPLIT)


def floor(s):
    return s - Pos(0, 0, -50) * Box(1200, 1200, 100)


# --- 桁 ---
def rail(axis, u0, u1, line, lap, sink, tenon, h_end, h_mid, t, flat):
    """軸に沿った桁。中央は細く丸い棒で、両端へ厚みも高さも広がる。脚の中に入る flat の間は太さを変えず、まっすぐ差し込める"""
    rings = []
    for u in np.linspace(u0 + sink[0], u1 - sink[1], 45):
        w = np.clip((u - u0 - flat) / (u1 - u0 - 2 * flat), 0, 1)
        k = abs(2 * w - 1)
        v = line(w)
        z = under(u if axis else v)
        h = h_mid + (h_end[1 if w > .5 else 0] - h_mid) * (.25 * k ** 2 + .3 * k ** 6 + .45 * (1 - (1 - k ** 9) ** .6))
        th = t[0] + (t[2 if w > .5 else 1] - t[0]) * (.3 * k ** 2 + .7 * k ** 6)
        m, top, sec = z - 5 - .3 * (h - h_mid), z + lap(w), []
        for a in np.linspace(0, 2 * math.pi, 241)[:-1]:
            C, D = math.cos(a), math.sin(a)
            q = v + th / 2 * math.copysign(abs(C) ** (.75 - .35 * k), C)
            sec.append((*((q, u) if axis else (u, q)), m + ((top - m) * abs(D) ** .45 if D > 0 else -(h - z + m) * abs(D) ** .85)))
        rings.append(loop(even(np.array(sec), 36)))
    r = loft(rings)
    for u, g, v, (z0, z1, deep, off) in ((u0 + sink[0], -1, line(0), tenon[0]), (u1 - sink[1], 1, line(1), tenon[1])):
        v = v + off                    # 脚の肉が左右で等しくなる位置へ、ほぞだけを寄せる
        c = (v, u + g * (deep / 2 - 1)) if axis else (u + g * (deep / 2 - 1), v)
        peg = Box(12, deep + 2, z1 - z0) if axis else Box(deep + 2, 12, z1 - z0)
        if axis and g > 0:             # 後ろ脚へ深く入るほぞは、先の角を丸めて脚の肉を残す
            peg = fillet(peg.faces().sort_by(Axis.Y)[-1].edges(), 3)
        r = r + Pos(*map(float, c), (z0 + z1) / 2) * peg
    return r


# --- 座板 ---
HALF = [(0, -194), (60, -192.5), (110, -188.6), (149, -182.3), (173.5, -176.4), (188.8, -170.6), (197, -163.8), (202.8, -153),
        (207, -138.5), (213.2, -115.5), (221, -80), (224, -38), (211, 25), (183, 84), (155, 125), (131, 157), (112, 177), (87, 190), (48, 195.5), (0, 197)]
SHOULDER = (197, -165)               # 前脚の肩の角。ここだけ座板の縁を厚く残し、脚の線を座面へ流す
BEAD = (34, 11)                       # 肩の上の縁の裏の丸み：内への寄り、丸みが始まる深さ
SEAM = 1.0                           # 座板と前脚、前の桁の間に見せる目地


def outline(n=230):
    h = np.array(HALF, float)
    p = np.vstack([h, (h * [-1, 1])[-2:0:-1], h[:1]])
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1) ** .5 )])
    cs = CubicSpline(s, p, bc_type="periodic")
    q = cs(np.linspace(0, s[-1], 4001))
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, l[-1], n + 1)[:-1]
    return np.stack([np.interp(t, l, q[:, 0]), np.interp(t, l, q[:, 1])], 1)


def seat():
    p = outline()
    def inward(p):
        d = np.roll(p, -1, 0) - np.roll(p, 1, 0)
        return np.stack([-d[:, 1], d[:, 0]], 1) / np.linalg.norm(d, axis=1)[:, None]
    nrm = inward(p)
    wide = (15 + 31 * (1 - smooth((p[:, 1] - 60) / 90)))[:, None]     # 裏の斜め削りの幅。後ろは狭い
    near = np.linalg.norm(p * np.sign(p[:, :1] + 1e-9) ** [1, 0] - SHOULDER, axis=1)
    knob = (1 - smooth((near - 12) / 104))[:, None]
    # 縁の断面（輪郭から内へ、上面から下へ）。等間隔に取り直して、縁の丸みから裏の斜め削りまでを1枚の面にする
    k = np.array([(3 * (1 - math.sin(v)), 3 * (1 - math.cos(v))) for v in np.radians((0, 22, 45, 68, 90))] + [(0, 6), (.4, 9)]
                 + [(2 + 28 * u, 12 + (SEAT_T - 12) * v) for u, v in ((0, 0), (.2, .27), (.45, .55), (.72, .82), (1, 1))])
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(k, axis=0), axis=1))])
    t_ = np.linspace(0, l[-1], 26)
    rows = [(float(PchipInterpolator(l, k[:, 0])(v)), float(PchipInterpolator(l, k[:, 1])(v))) for v in t_]
    # 上面の下がり：輪郭を追うくぼみ、ももの当たる溝、前縁の丸み
    r = p[p[:, 0] >= 0]; r = r[np.argsort(r[:, 1])]
    y_, i = np.unique(np.round(r[:, 1], 3), return_index=True)
    ys = np.linspace(-240, 240, 41)
    hw = np.interp(ys, y_, r[i, 0]); hw = np.convolve(np.pad(np.maximum(hw, 120), 3, "edge"), np.ones(7) / 7, "valid")
    ph = PchipInterpolator([-240, -165, -60, 20, 88, 140, 186, 240], [0, .02, .42, .84, 1, .8, .0, 0])
    def sink(x, y):
        u = min(abs(x) / (np.interp(y, ys, hw) - 9), 1)
        z = DISH * float(ph(y)) * (1 - u ** 3.4) ** 1.6 + 8 * max(0, (-y - 134) / 60) ** 2.2
        return z + 6 * min(abs(x) / 190, 1.1) ** 1.9 * float(smooth((40 - y) / 200))
    zt = lambda q: TOP_F - SLOPE * (q[:, 1] + 200)
    top = p + nrm * 3    # 上へ少し伸ばしておき、上面で切り取る
    wires = [loop([(*a, z + 3 - (3 + e) * f) for a, z, e in zip(top, zt(top), [sink(*a) for a in top])]) for f in (0, .25, .5, .75)]
    for o, t in rows:
        thin = o if t < 9 else .4 + (o - .4) * wide / 30
        v = .97 * max(t - BEAD[1], 0) / (SEAT_T - BEAD[1])
        thick = nrm * ((o if t < 6 else 0) + BEAD[0] * (1 - math.sqrt(max(1 - v * v, 0))))
        q = p + nrm * thin * (1 - knob) + thick * knob
        wires.append(loop([(*a, z - t - e * (1 - t / SEAT_T)) for a, z, e in zip(q, zt(q), [sink(*a) for a in q])]))
    grid = [[Vector(x, y, TOP_F - SLOPE * (y + 200) - .4 - sink(x, y)) for y in ys] for x in np.linspace(-260, 260, 53)]
    # 座板の裏が平らな範囲。ここだけを脚と桁に当てる
    core = Solid.extrude(Face(loop([(*a, 300) for a in q + nrm * (6 - 15 * knob)])), Vector(0, 0, 160))
    return loft(wires) - Solid.extrude(Face.make_surface_from_array_of_points(grid), Vector(0, 0, 60)), core


def tile(s, area=1200):
    """形は変えずに、大きな曲面を小さな面に分ける。画像用の三角形が細かくそろう"""
    d = ShapeUpgrade_ShapeDivideArea(s.wrapped)
    d.SetMaxArea(area)
    d.Perform()
    return Compound.cast(d.Result()).solids()[0].fix()


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。"""
    flip = lambda s: mirror(s, about=Plane.YZ)
    big = lambda s: s.solids().sort_by(lambda v: v.volume)[-1]
    b, core = seat()
    gap = Pos(0, 0, -SEAM) * b
    uf, ur = under(F_TOP[1]), under(WAIST[1])
    # 左右の桁。前側のほぞは前の桁のほぞより下、後ろ側のほぞは後ろの桁のほぞより上
    xf, xr = 176, WAIST[0] - 3
    side_rail = lambda sink: rail(1, F_TOP[1], WAIST[1], lambda w: xf + (xr - xf) * smooth(w) + 14 * (1 - (2 * w - 1) ** 2) ** 2,
                lambda w: 22 - 13 * smooth((w - .72) / .28), (sink, 22), ((uf - 84, uf - 42, 28, 4), (ur - 70, ur - 6, 34, 0)), **SIDE)
    side = side_rail(17)
    ry = WAIST[1] - 2
    re = rail(0, -WAIST[0], WAIST[0], lambda w: ry + 6 * (1 - (2 * w - 1) ** 2) ** 2, lambda w: 13, (18, 18),
              ((ur - 102, ur - 73, 30, 0),) * 2, **BACK)
    rear, c, pr = rear_arch()
    front, fr, pf = front_arch()
    # 背木と前の桁の両端から、木目に沿った水平の角ほぞを出し、脚へ内側から差す
    # 背木のほぞは、脚の丸みに近い手前の先の角を斜めに落とす。穴は 0.8 深くして接着剤の逃げにする
    tip = lambda e: e.center().X - e.center().Y
    peg = lambda deep: pr * Pos((deep - 2) / 2, 2, -5) * chamfer(Box(deep + 2, 12, 17).edges().filter_by(Axis.Z).sort_by(tip)[-1], 4)
    tr = peg(17)
    tf = Pos(F_SPLIT + 17, pf.origin.Y, uf - 21) * Box(38, 12, 30)
    out_ = lambda x, z: Pos(x + 250, 0, z) * Box(500, 1000, 1000)
    c = c - out_(SPLIT, 700) - flip(out_(SPLIT, 700)) + tr + flip(tr)
    fr = fr - out_(F_SPLIT, 400) - flip(out_(F_SPLIT, 400)) + tf + flip(tf)
    rear = floor(rear) - Pos(SPLIT - 100, 200, 725) * Box(200, 400, 250) - peg(17.8) - side - re
    # 前脚の肩の後ろに、左右の桁と同じ断面を短く出す。桁の線が肩の丸みへそのまま入り、座板の下に穴が残らない
    front = front + (side_rail(1) & Pos(F_TOP[0], F_TOP[1] + 10, uf - 20) * Box(60, 14, 90))
    front = floor(front) - Pos(F_SPLIT - 100, -150, 400) * Box(200, 200, 200) - tf - side
    # 前脚の丸い肩は、座板の裏の丸みに沿って受ける。平らな所だけを当て、外まわりは SEAM 空けて細い影の目地にする
    front = front - b - (gap - core)
    # 座板は奥行の伸びで後ろへ動く。座の傾きに沿って 3.5 ずらした形でも引き、裏の斜面が桁に当たらないようにする
    slide = Pos(0, 3.5, -SLOPE * 3.5 - .02)
    side = side - b - (gap - core) - slide * b - slide * (gap - core)
    # 前の桁は、手前だけ同じ幅の目地に見せ、奥は 0.3 まで詰めて光が抜けないようにする。荷重は脚と左右の桁が先に受ける
    fr = fr - Pos(0, 0, -.3) * b - (gap & Pos(0, -412, 400) * Box(900, 500, 200))
    # 座板の留め方。前は桁の下からねじで固定して肩の線をそろえ、後ろは桁の溝に掛けた木の駒で、奥行の伸び縮みを逃がす
    x = 75
    y = F_TOP[1] - F_BULGE * (1 - (x / F_TOP[0]) ** 2)
    z = under(y)
    for d, h in ((5, z + 5), (8.5, z - 20)):
        h = Pos(x, y, h - 40) * Cylinder(d / 2, 80)
        fr = fr - h - flip(h)
    p = Pos(x, y, z + 9.5) * Cylinder(1.6, 22)          # 座板の裏（ここでは斜面）から 17 まで
    yb, zb = ry + 6 * (1 - (x / WAIST[0]) ** 2) ** 2 - BACK["t"][0] / 2, under(140)     # 後ろの桁の前の面
    q = Pos(x, yb - 19, zb + 6) * Cylinder(1.6, 13)
    key = Pos(x, yb - 19, zb - 8) * Box(28, 26, 24) + Pos(x, yb - 2, zb - 11) * Box(28, 16, 7) - Pos(x, 0, zb - 26) * Box(60, 600, 20)
    b = b - p - flip(p) - q - flip(q)
    groove = Pos(x, yb + 1, zb - 11) * Box(34, 18, 7.6)
    re = re - groove - flip(groove)
    key = key - b - Pos(x, yb - 19, zb) * Cylinder(2.4, 60)
    out = {"leg_rear_r": big(rear), "leg_front_r": big(front), "rail_side_r": big(side - b), "key_r": big(key)}
    out |= {k[:-1] + "l": flip(v) for k, v in list(out.items())}
    out |= {"rail_front": big(fr), "rail_back": big(re - b - slide * b), "seat": big(b), "crest": big(c)}
    return {n: tile(v) for n, v in out.items()}
