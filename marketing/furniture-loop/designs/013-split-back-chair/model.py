import math

import numpy as np
from build123d import Axis, Box, Compound, Edge, Face, Plane, Pos, Rot, Solid, Vector, Wire, mirror
from nanocct import TopoDS
from nanocct.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from nanocct.ShapeUpgrade import ShapeUpgrade_ShapeDivideArea
from scipy.interpolate import CubicSpline, PchipInterpolator

# --- 変えどころ（座の前縁が奥行0、後ろが正） ---
TOP_F, SLOPE, SEAT_T, DISH = 420, math.tan(math.radians(2)), 28, 8     # 座の前縁の高さ、後ろへの下がり、元の厚み、くぼみ
H = 718                                               # 背の高さ
INNER = ((-20, 186.5), (0, 185), (343, 112), (430, 73.5), (515, 38), (592, 18.7), (645, 14), (718, 19.5))   # 後ろ脚の内の縁（高さ, 左右）。いちばん狭いすき間は28
OUTER = ((-20, 217.5), (0, 215), (200, 192), (330, 179.5), (440, 170), (560, 167), (650, 169), (718, 170))    # 外の縁。座の高さでくびれ、上へゆるく開く
SHOULDER, SQUARE, NOSE = 118, 2.6, 14                  # 肩が始まる深さ、上の弧の張り、内の角の丸み
Y0, BOW, ZB = 400, 2.48e-4, 288                       # 横から見た1つの反り（いちばん前の奥行、強さ、その高さ）
CUP = 420                                             # 二枚で包む、背中の丸みの半径
THICK = ((-20, 26), (0, 26), (170, 33), (325, 45), (390, 45), (480, 36.5), (580, 27), (660, 22), (718, 18))
REAR = ((-20, 0), (170, 0), (325, 1.5), (390, 1.5), (480, 1), (580, 1), (660, 1), (718, 1.5))      # 厚みを後ろの面だけに足すためのずらし
BLADE = (.86, 1, .93, .46)                            # 背の厚みの割合（内の縁、内寄り、中央、外の縁）
F_TOP, F_FOOT, F_SIZE = (191.5, 47), (221, 16), ((24, 24), (50, 44))      # 前脚の上端と足先の中心、断面
BACK_Y, JOINT_GAP = 397.5, 1.6                           # 後ろの桁の端の奥行、座板と後ろ脚の目地
HOUSE = 6.0                          # 左右の桁の先を、前脚の裏へ落とし込む深さ
TWIN, TWIN_T, TWIN_GAP = 153.7, 7, 5                   # 左右の桁の2枚ほぞの中心、厚み、間
PATCH = (40, 50, 70, 3000)                           # 後ろ脚の面の分け方

unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)


def spread(p, n=64):
    """断面の点を、曲がりの強い縁で細かく、平らな面で粗く取り直す"""
    q = np.vstack([p, p[:1]])
    d = np.diff(q, axis=0)
    l, a = np.linalg.norm(d, axis=1), np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    turn = abs(np.diff(np.concatenate([a[-1:] - 2 * math.pi * np.sign(a[-1] - a[0]), a])))
    m = np.concatenate([[0], np.cumsum(l / l.sum() + .7 * turn / turn.sum())])
    t = np.linspace(0, m[-1], n + 1)[:-1]
    return np.stack([np.interp(t, m, q[:, k]) for k in range(3)], 1)


# --- 後ろ脚と背（1本の木） ---
inner = CubicSpline(*zip(*INNER), bc_type="natural")
outer = CubicSpline(*zip(*OUTER), bc_type="natural")
thick = PchipInterpolator(*zip(*THICK))
back_add = PchipInterpolator(*zip(*REAR))
bow = lambda z: Y0 + BOW * (z - ZB) ** 2
Z_END = H - SHOULDER * (1 - math.sqrt(1 - ((float(inner(H)) + NOSE * .6) / float(outer(H))) ** SQUARE))


def span(z):
    """内と外の縁。肩から上は、二枚を合わせて1つのなめらかな輪郭にする"""
    u = min(max((z - H + SHOULDER) / SHOULDER, 0), 1)
    e = min(max((z - Z_END) / 18 + 1, 0), 1)
    return float(inner(z)) + NOSE * (1 - math.sqrt(1 - e ** 2.6)), float(outer(z)) * (1 - u * u) ** (1 / SQUARE)


def profile(s, z, w, t):
    """厚みの割合。足先は丸、桁の所は平たく、背では外の縁へ薄くなる板へ、少しずつ移る"""
    j, v = float(smooth((z - 60) / 220)), float(smooth((z - 380) / 310))
    base = (1 - abs(s) ** (2.1 + 1.1 * j)) ** (1 / (2.1 + .4 * j))
    if v == 0: return base
    end = BLADE[3] + .2 * float(smooth((z - 630) / (H - 630)))
    board = PchipInterpolator((-1, -.35, .1, 1), (*BLADE[:3], end))(s)
    r = np.where(s < 0, min(.46 * t, w / 2), min(.3 * t + 1.5, w / 2))
    d = np.clip((abs(s) * w / 2 - w / 2 + r) / r, 0, 1)
    return base * (1 - v) + v * board * np.sqrt(1 - d * d)


def rear_ring(z, grow=0., n=400):
    a, b = span(z)
    a, b = a - grow, b + grow
    e = min(max((z - Z_END) / 16 + 1, 0), 1)
    t = (float(thick(z)) + 2 * grow) * max(math.sqrt(1 - e ** 3), .1)
    a_ = 2 * math.pi * np.arange(n) / n
    s, x = np.cos(a_), (a + b) / 2 + np.cos(a_) * (b - a) / 2
    ref = sum(span(min(z, H - 70))) / 2
    y = bow(z) + float(back_add(z)) + profile(s, z, b - a, t) * t / 2 * np.sign(np.sin(a_) + 1e-12) \
        - float(smooth((z - 380) / 310)) * (x * x - ref * ref) / 2 / CUP
    return spread(np.column_stack([x, y, np.full(n, z)]))


def rear_rings(grow=0., z0=-12):
    z = np.concatenate([np.linspace(z0, Z_END - 200, 43), Z_END - 200 + 200 * np.sin(np.linspace(0, 1, 31)[1:] * math.pi / 2)])
    return [rear_ring(v, grow) for v in z]


# --- 前脚 ---
def front_ring(z, n=400, seat=0.):
    """後ろ脚と同じ調子の反りで、足先へ細く、外と前へ開く。seat は、左右の桁の先を受けるために裏の面だけを厚くする量"""
    u = z / 395
    k = max(1 - u, 0) ** 2
    e = (max(z, 0) / 315) ** 1.5
    g = .04 - math.log(math.exp(-8 * e) + math.exp(-8)) / 8 * .96      # 足先から同じ調子で広がり、ほぞの高さで止まる
    c = [a + (b - a) * k for a, b in zip(F_TOP, F_FOOT)]
    w, t = (a + (b - a) * g for a, b in zip(*F_SIZE))
    j = float(smooth((z - 60) / 220))
    a = 2 * math.pi * np.arange(n) / n
    s = np.cos(a)
    q = np.sin(a)
    # 桁が入る2つの角（内の前、外の後ろ）だけ、桁の高さで角ばらせて、桁の面とそろえる
    f = 9 * float(smooth((z - 20) / 290)) * smooth(abs(s) * 3) * (s * q > 0)
    y = c[1] + (1 - abs(s) ** (2.1 + 1.1 * j + f)) ** (1 / (2.1 + .5 * j + f * .5)) * (t / 2 + seat * float(smooth((z - 130) / 170)) * (q > 0)) * np.sign(q + 1e-12)
    return spread(np.column_stack([c[0] + s * w / 2, y, np.full(n, z)]), 64)


# --- 座板 ---
BACK_EDGE = 399                      # 二枚の脚の間での、座板の後ろの縁
HALF = [(0, 0), (90, 1.5), (150, 5.5), (186, 13), (210, 25), (224, 46), (229.5, 76), (229.5, 110), (225, 165),
        (214.5, 225), (199.5, 285), (183.5, 335), (166.8, 380), (149, 416), (122, 432), (70, 436), (0, 436)]


def outline(n=200):
    h = np.array(HALF, float)
    p = np.vstack([h, (h * [-1, 1])[-2:0:-1], h[:1]])
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1) ** .5)])
    q = CubicSpline(s, p, bc_type="periodic")(np.linspace(0, s[-1], 4001))
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, l[-1], n + 1)[:-1]
    return np.stack([np.interp(t, l, q[:, k]) for k in (0, 1)], 1)


def inward(p):
    d = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    return np.stack([-d[:, 1], d[:, 0]], 1) / np.linalg.norm(d, axis=1)[:, None]


seat_top = lambda y: TOP_F - SLOPE * y
under = lambda y: seat_top(y) - SEAT_T


RIM = ((9.4, -5), (4.6, 0), (2.4, .9), (.7, 3), (0, 6), (.7, 9), (3.5, 12), (9, 16), (17, 21), (24, 26), (27, SEAT_T + 1))   # 縁の断面（内へ、下へ）


def seat():
    """横の縁は後ろ脚の中まで1本の弧で延ばしておき、あとで脚の形と BACK_EDGE で切る"""
    p = outline()
    nrm, rings = inward(p), []
    for o, t in RIM:
        q = p + nrm * o
        rings.append(np.column_stack([q, seat_top(q[:, 1]) - t]))
    hw = lambda y: np.interp(y, [0, 60, 110, 270, 400], [200, 222, 228, 204, 160])
    def sink(x, y):
        u, v = min(abs(x) / (hw(y) - 8), 1), np.interp(y, [18, 245, 385], [0, 1, 2])
        ph = math.sin(math.pi / 2 * v) if v < 1 else math.cos(math.pi / 2 * (v - 1))
        return DISH * max(ph, 0) ** 1.4 * (1 - u ** 3) ** 1.6 + 3 * max(0, (60 - y) / 60) ** 2.5
    grid = [[Vector(x, y, seat_top(y) - sink(x, y)) for y in np.linspace(-30, 440, 41)] for x in np.linspace(-260, 260, 53)]
    return loft(rings) - Solid.extrude(Face.make_surface_from_array_of_points(grid), Vector(0, 0, 60)) - bed(-1)


def bed(side):
    """座の裏の平らな面。桁の上端（side=1）と座板の裏（side=-1）を、同じ面で切りそろえる"""
    tilt = Plane(origin=(0, 200, under(200)), x_dir=(1, 0, 0), z_dir=(0, SLOPE, 1))
    return tilt.location * Pos(0, 0, 50 * side) * Box(900, 900, 100)


# --- 立体にする ---
def loop(pts):
    return Wire([Edge.make_spline([Vector(*map(float, p)) for p in pts], periodic=True, parameters=np.linspace(0, 1, len(pts) + 1).tolist())])


def loft(rings):
    b = BRepOffsetAPI_ThruSections(True, False)
    b.CheckCompatibility(False)
    for r in rings: b.AddWire(loop(r).wrapped)
    b.Build()
    s = Solid(TopoDS.Solid(b.Shape()))
    return s if s.volume > 0 else Solid(TopoDS.Solid(b.Shape().Reversed()))


def even(p, n=40):
    q = np.vstack([p, p[:1]])
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, l[-1], n + 1)[:-1]
    return np.stack([np.interp(t, l, q[:, k]) for k in range(q.shape[1])], 1)


def rail(axis, u0, u1, line, faces, mid, ends, t, reach, power=3.4, steep=(0, 0), into=30, stop=None, cheek=8, rise=22):
    """桁。上は座の裏に合わせて平ら。下の縁も厚みも中央で細く、脚の際（faces）へ向けて広がり、その勢いのまま脚の中へ入る。
    steep は際で脚に沿わせる割合、into は広がりを脚の中へ続ける深さ。
    stop は、faces から測って下の縁を終える位置。尖った先を残さず、短い平らな面で脚に当てる。
    cheek は、その先の両脇の丸み"""
    a, b = faces
    def drop(d, i):
        """際からの距離 d での、広がりの割合と、桁の高さ"""
        d = max(d, -into)
        k = (1 - steep[i]) * max(0, 1 - d / reach[i]) ** power + steep[i] * max(0, 1 - d / 48) ** 3      # 際では、脚の線に沿う向きまで下りる
        return k, mid + (ends[i] - mid) * k
    side = lambda u: 0 if u - a < b - u else 1
    level = lambda u: under(u if axis else line((u - a) / (b - a)))
    # 輪の間隔は、脚の際で細かく、中央で粗く。隣どうしの差を小さくして、面を暴れさせない
    w = np.linspace(u0, u1, 2001)
    step = 6 + 3 * smooth((np.minimum(abs(w - a), abs(w - b)) - 12) / 60)
    n = np.concatenate([[0], np.cumsum(np.diff(w) / step[1:])])
    u_ = np.interp(np.linspace(0, n[-1], int(n[-1]) + 1), n, w)
    rings = []
    for u in u_:
        i = side(u)
        k, h = drop(min(u - a, b - u), i)
        th = t[0] + (t[1 + i] - t[0]) * min(k, 1)
        v, z, c = line((u - a) / (b - a)), level(u), 2 * math.pi * np.arange(160) / 160
        C, S = np.cos(c), np.sin(c)
        q = v + th / 2 * np.sign(C) * abs(C) ** .62
        # 先を切り落とす桁は、際で下の面を平らにして、脚に当たる線をまっすぐにする
        zz = z - h * .45 + np.where(S > 0, h * .45 + 4 + rise, h * .55) * np.sign(S) * abs(S) ** np.where(S > 0, .3, .62 - (.4 if stop else .14) * min(k, 1))
        rings.append(even(np.column_stack([q, np.full(160, u), zz] if axis else [np.full(160, u), q, zz])))
    r = loft(rings)
    for i in (0, 1) if stop else ():
        e = 1 if i == 0 else -1
        at = lambda d: (a if i == 0 else b) + e * d
        low = lambda d: level(at(d)) - drop(d, i)[1]
        p = np.array([stop[i], low(stop[i])])
        up = np.array([1, low(stop[i] + 1) - p[1]])
        arc, m = rounded(p, np.array([-1., 0]), up / np.linalg.norm(up), 4)
        if arc[0][0] > arc[-1][0]: arc = arc[::-1]                      # 脚の側から
        poly = [*arc, arc[-1] - m * 6, (arc[-1][0] + 3, p[1] - 70), (-45, p[1] - 70), (-45, p[1])]
        c = line(0 if i == 0 else 1)
        pts = [Vector(c - 60, at(d), z) if axis else Vector(at(d), c - 60, z) for d, z in poly]
        r = r - Solid.extrude(Face(Wire.make_polygon(pts, close=True)), Vector(120, 0, 0) if axis else Vector(0, 120, 0))
        # 先の両脇も丸める。ほぞの下端より下だけにかかる
        half = (t[0] + (t[1 + i] - t[0]) * min(drop(stop[i], i)[0], 1)) / 2
        c = line((at(stop[i]) - a) / (b - a))
        for g in (1, -1):
            arc, m = rounded(np.array([g * half, p[1]]), np.array([0, 1.]), np.array([-g, 0.]), cheek)
            if arc[0][1] < arc[-1][1]: arc = arc[::-1]
            poly = [*arc, (arc[-1][0], p[1] - 6), (g * (half + 6), p[1] - 6), (g * (half + 6), arc[0][1])]
            y0 = min(at(-30), at(45))
            pts = [Vector(c + x, y0, z) if axis else Vector(y0, c + x, z) for x, z in poly]
            r = r - Solid.extrude(Face(Wire.make_polygon(pts, close=True)), Vector(0, 75, 0) if axis else Vector(75, 0, 0))
    return r


def rounded(c, a, b, radius, n=13):
    """角 c から a と b の向きへ出る2辺に接する丸み。点の列と、角から内へ向かう向きを返す"""
    half = math.acos(np.clip(a @ b, -1, 1)) / 2
    m = (a + b) / np.linalg.norm(a + b)
    w = np.array([-m[1], m[0]])
    if a @ w < 0: w = -w
    cen = c + m * radius / math.sin(half)
    return [cen + radius * (w * math.sin(v) - m * math.cos(v)) for v in np.linspace(-1, 1, n) * (math.pi / 2 - half)], m


def crossing(a, b):
    """折れ線 a が b と最初に交わる点と、それぞれの線の何番目か"""
    p, r, q, t = a[:-1, None], np.diff(a, axis=0)[:, None], b[None, :-1], np.diff(b, axis=0)[None]
    x = lambda u, v: u[..., 0] * v[..., 1] - u[..., 1] * v[..., 0]
    d = x(r, t) + 1e-15
    u, v = x(q - p, t) / d, x(q - p, r) / d
    i, j = np.argwhere((u >= 0) & (u <= 1) & (v >= 0) & (v <= 1))[0]
    return a[i] + u[i, j] * (a[i + 1] - a[i]), i, j


def soften(s, radius=3.3):
    """座板の後ろの角（脚の前で終わる外の角と、二枚の間の内の角）を、高さごとに丸みの位置を求めて削る"""
    p = outline()
    nrm = inward(p)
    k = (p[:, 0] > 120) & (p[:, 1] > 340)
    side, n_side = p[k][np.argsort(p[k][:, 1])], nrm[k][np.argsort(p[k][:, 1])]
    y = np.linspace(side[0, 1], side[-1, 1], 200)
    side, n_side = (np.column_stack([CubicSpline(side[:, 1], v[:, c])(y) for c in (0, 1)]) for v in (side, n_side))
    mid = np.column_stack([np.linspace(40, 125, 60), np.full(60, BACK_EDGE)])
    unit = lambda v: v / np.linalg.norm(v)
    def ahead(line, c, i, step, dist=2.6):
        """c から線に沿って dist 進んだ点の向き。i は c の手前の番号"""
        i = i if step < 0 else i + 1
        while np.linalg.norm(line[i % len(line)] - c) < dist: i += step
        return unit(line[i % len(line)] - c)
    for q, n, rear in ((side, n_side, False), (mid, np.array([[0, -1.]]), True)):
        # 縁の断面。面と同じく、なめらかな曲線でつなぐ
        e = np.array([(o * (.25 if rear and t > 8 else 1), t) for o, t in RIM])
        g = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(e, axis=0), axis=1))])
        curve = CubicSpline(g, e)(np.linspace(0, g[-1], 2000))
        rings = []
        for z in np.concatenate([np.linspace(374, 396, 12), np.linspace(397, 411, 22)]):
            t = seat_top(q[:, 1]) - z
            o = np.interp(t, curve[:, 1], curve[:, 0])
            rim, leg = q + n * o[:, None], rear_ring(z, JOINT_GAP, 1600)[:, :2]
            c, i, j = crossing(rim, np.vstack([leg, leg[:1]]))
            a = ahead(rim, c, i, -1)
            # 脚の線は、座板のある側（手前の面）へ進む向きを選ぶ
            b = min((ahead(leg, c, j, e) for e in (-1, 1)), key=lambda v: v[1] if rear else v[0])
            half = math.acos(np.clip(a @ b, -1, 1)) / 2
            m = unit(a + b)
            w = np.array([-m[1], m[0]])
            if a @ w < 0: w = -w
            cen = c + m * radius / math.sin(half)
            arc = [cen + radius * (w * math.sin(v) - m * math.cos(v)) for v in np.linspace(-1, 1, 13) * (math.pi / 2 - half)]
            out = [arc[-1] - m * 4 + w * .3, c - m * 5, arc[0] - m * 4 - w * .3]
            rings.append([Vector(*v, z) for v in arc + out])
        tool = Solid.make_loft([Wire.make_polygon(r, close=True) for r in rings], True)
        for v in (tool, mirror(tool, about=Plane.YZ)): s = (s - v).solids().sort_by(lambda k: k.volume)[-1]
    return s


def meshed(s):
    """描画用の三角形に、欠けた面がないか。体積で見る"""
    v, f = s.tessellate(.1)
    v, f = np.array([tuple(p) for p in v]), np.array(f)
    return abs(np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum() / 6 / s.volume - 1) < 5e-3


def tile(s, areas=(3000, 2600, 3400, 2200, 4000)):
    """形は変えずに、大きな曲面を小さな面に分ける。画像用の三角形が細かくそろう。面が壊れる分け方は使わない"""
    for area in areas:
        d = ShapeUpgrade_ShapeDivideArea(s.wrapped)
        d.SetMaxArea(area)
        d.Perform()
        t = Compound.cast(d.Result()).solids()[0].fix()
        if t.is_valid and abs(t.volume / s.volume - 1) < 1e-3 and meshed(t): return t
    return s


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。"""
    flip = lambda s: mirror(s, about=Plane.YZ)
    big = lambda s: s.solids().sort_by(lambda v: v.volume)[-1]
    box = lambda x0, x1, y0, y1, z0, z1: Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)
    floor = Pos(0, 0, -50) * Box(1200, 1200, 100)
    s = seat()
    o = outline()
    core = Solid.extrude(Face(loop(np.column_stack([o + inward(o), np.full(len(o), 200.)]))), Vector(0, 0, 300))
    outside = bed(1) - core
    # 座板は後ろで固定する。奥行が3縮んで前の縁が下がっても、裏の斜面が前脚と桁に当たらない形に抜く
    dry = (Pos(0, 3, -SLOPE * 3 - .05) * s) & box(-300, 300, -20, 460, 300, 500)
    lr = big(loft(rear_rings()) - floor)
    # 前脚は座の縁の裏の斜めの所まで立ち上げ、座板の形で切る。すき間が残らない
    lf, lf_ = (big(loft([front_ring(z, seat=v) for z in np.linspace(-12, 412, 40)]) - floor - outside - s - dry) for v in (0, HOUSE))
    fit = lambda q: big(q - outside - s - dry)
    yf, yr, f0 = F_TOP[1], bow(343), F_TOP[1] + F_SIZE[1][1] / 2       # 前脚の芯、後ろ脚の芯、前脚の後ろの面
    r0 = yr - 21                                                      # 後ろ脚の前の面
    zf, zr = under(yf), under(yr)
    xf = 200.6
    side = fit(rail(1, yf, yr + 4, lambda w: xf + (TWIN - .85 - xf) * w + 5 * math.sin(math.pi * np.clip(w, 0, 1)), (f0 - 2, r0 + 2),
                    41, (103, 106), (20, 29, 26), (158, 190), 5, (.15, 0), 8, (5.9, 7.1)))
    front = fit(rail(0, -F_TOP[0], F_TOP[0], lambda w: 41 - 3 * math.sin(math.pi * np.clip(w, 0, 1)), (-164, 164), 35, (84, 84), (20, 28, 28), (164, 164), 5, (.32, .32), 8, (-1.2, -1.2)))
    # 後ろの桁の上は平ら。座板が後ろへ滑って入る
    back = big(rail(0, -150, 150, lambda w: BACK_Y - 8.5 * math.sin(math.pi * np.clip(w, 0, 1)), (-109, 109), 30, (64, 64), (20, 28, 28), (109, 109), 2.5) - bed(1))
    # ほぞ。左右の桁 → 後ろ脚と、後ろの桁 → 後ろ脚は2枚。後ろの桁は手前で止める
    c = (TWIN_T + TWIN_GAP) / 2
    twin = [box(TWIN + d - TWIN_T / 2, TWIN + d + TWIN_T / 2, r0 - 8, r0 + 36, zr - 79, zr - 5) for d in (-c, c)]
    p_back = [box(95, 135.5, BACK_Y + d - 3.5, BACK_Y + d + 3.5, zr - 57, zr - 5) for d in (-6.7, 5.3)]
    p_front = box(150, 189, 35, 47, zf - 56, zf - 6)
    p_side = box(194, 206, f0 - 34, f0 + 9, zf - 56, zf - 6)
    # 左右の桁の先は、前脚の裏へ HOUSE だけ落とし込む。前脚の裏と桁の下の弧がつながり、段も尖った先も残らない
    side = big(side - lf)
    lf = big(lf_ - side)
    front, back = big(big(front - lf) - flip(lf)), big(big(back - lr) - flip(lr))
    side = big(big(big(side - lr) - front) - back)
    leg_f, leg_r = big(big(lf - p_front) - p_side), lr
    for p in twin: side, leg_r = side + (p & lr), big(leg_r - p)
    for p in p_back: back, leg_r = back + (p & lr) + flip(p & lr), big(leg_r - p)
    side, front = side + (p_side & lf), front + (p_front & lf) + flip(p_front & lf)
    # 座板の後ろ。二枚の間は BACK_EDGE で丸く終え、脚のまわりは脚の形に JOINT_GAP だけ空ける
    e = [Vector(0, BACK_EDGE - (o * .25 if t > 8 else o), seat_top(BACK_EDGE) - t) for o, t in RIM]
    p, q = Vector(0, 480, e[0].Z), Vector(0, 480, e[-1].Z)
    rear = Face(Wire([Edge.make_spline(e), Edge.make_line(e[-1], q), Edge.make_line(q, p), Edge.make_line(p, e[0])]))
    s = big(s - Pos(-300, 0, 0) * Solid.extrude(rear, Vector(600, 0, 0)))
    g = loft([rear_ring(z, JOINT_GAP) for z in np.linspace(330, 450, 16)])
    s = big(big(s - g) - flip(g))
    s = soften(s)
    out = {"leg_rear_r": leg_r, "leg_front_r": leg_f, "rail_side_r": side}
    out |= {n[:-1] + "l": flip(big(v)) for n, v in list(out.items())}
    out |= {"rail_front": front, "rail_back": back, "seat": s}
    return {n: tile(big(v), PATCH) if n.startswith("leg_rear") else tile(big(v)) for n, v in out.items()}
