import math
import numpy as np
from build123d import Box, Compound, Edge, Face, Plane, Pos, Solid, Vector, Wire, mirror
from nanocct import TopoDS
from nanocct.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from nanocct.ShapeUpgrade import ShapeUpgrade_ShapeDivideArea
from scipy.ndimage import gaussian_filter1d
from scipy.interpolate import CubicSpline, PchipInterpolator

P = dict(FRONT=355, PITCH=6, T=32, XR=178, SPLAY=64, BACK_Y=344, LEAN=21, BACK_R=720)
SL, LN = math.tan(math.radians(P["PITCH"])), math.tan(math.radians(P["LEAN"]))
seat_top = lambda y: P["FRONT"] - SL * y
under = lambda y: seat_top(y) - P["T"]
unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)
def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)

# --- 左右の弓（前の足先から座の下を通り、後ろの足先まで） ---
BOW = [  # 内側の線（奥行, 高さ）、外側の線、左右の厚み
    ((27, -30), (3, -30), 22), ((44.5, 80), (17, 86), 26.5), ((60, 150), (30, 162), 30), ((80, 206), (45, 230), 34),
    ((111, 246), (60, 288), 37), ((150, 265), (64, 345), 39), ((194, 270.5), (194, 356), 40), ((236, 261), (330, 356), 42),
    ((272, 236), (388, 336), 44), ((302, 201), (367, 250), 44), ((330.5, 158.5), (376, 195.5), 42.5), ((389, 86.5), (418.5, 110.5), 33), ((474, -30), (492, -15), 22)]
def bow_curves():
    i, o, w = (np.array([b[k] for b in BOW], float) for k in range(3))
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(i, axis=0), axis=1))]); s /= s[-1]
    q = np.linspace(0, 1, 801)
    o = gaussian_filter1d(PchipInterpolator(s, o)(q), 11, axis=0, mode="nearest")      # 外側の線の曲がりをならす
    return CubicSpline(s, i), CubicSpline(q, o), CubicSpline(s, w)
def splay(z):
    """下へ行くほど外へ開く。1つだけのゆるい反り。床より下はまっすぐ延ばす"""
    t = (264 - np.asarray(z, float)) / 264
    return P["XR"] + P["SPLAY"] * np.where(t > 1, 1 + 1.4 * (t - 1), np.clip(t, 0, 1) ** 1.4)
def bow_ring(u, cap=9, flat=5):
    fi, fo, fw = bow_curves()
    a, b, w = fi(u), fo(u), float(fw(u))
    L = np.linalg.norm(b - a); r = min(L / 2, 17)
    q = np.linspace(0, math.pi / 2, cap)
    d = np.concatenate([r * (1 - np.cos(q)), np.linspace(r, L - r, flat + 2)[1:-1], L - r + r * np.sin(q)])
    h = np.concatenate([np.sin(q) ** .92, np.ones(flat), np.cos(q) ** .92]) * w / 2
    h[0] = h[-1] = 0
    t = np.concatenate([d, d[-2:0:-1]]); x = np.concatenate([h, -h[-2:0:-1]])
    yz = a + np.outer(t / L, b - a)
    return np.column_stack([splay(yz[:, 1]) + x, yz])

# --- 背板（x がマイナスの側が高い） ---
W, TOP_X = 270, 184                        # 背板の左右の半幅、背柱の付く位置
B = dict(hi=675, fall=120, H=(124, 120, 102), cap_h=(110, .80, 1.95), cap_l=(105, .70, 2.1))
LEAF = (15.5, 8., 22., 3.5)                # 葉の厚み（中ほど, 縁）、薄くなり始める縁からの距離、縁の角の丸み
RIDGE = (32.5, 24., 26., 50., 48.)         # 裏のふくらみ：全体の厚み、平らな半幅、縁からの高さ、上へ消える長さ、左右へ消える長さ
def edge_top(x):
    u = (x + W) / (2 * W)
    return B["hi"] - B["fall"] * (.5 * u + .5 * u * u)
def closing(x):
    """端の閉じ具合。1 は閉じる前"""
    c, _, p = B["cap_h" if x < 0 else "cap_l"]
    return (1 - np.clip((abs(x) - W + c) / c, 0, 1) ** p) ** (1 / p)
def edge_bot(x):
    """下の縁"""
    return span(x, closing(x))[0]
def lean(x):   # 中央は一定。端へ向けて、低い側は寝かせ、高い側は起こす
    return LN + .14 * smooth((x - 75) / 230) - .04 * smooth((-x - 75) / 230)
def front_y(x, z):
    r = P["BACK_R"]
    return P["BACK_Y"] - 15 + P["XR"] ** 2 / 2 / r - x * x / 2 / r + (505 - seat_top(P["BACK_Y"])) * LN + (z - 505) * lean(x)
def back_stations(n=44):
    """端は、細くなりながらゆるく丸めて閉じる"""
    a = np.radians(np.concatenate([[87, 83, 77], np.linspace(68, 0, 9)[:-1]]))
    (c, _, p), (d, _, q) = B["cap_h"], B["cap_l"]
    end = lambda t, e: (1 - math.sin(t) ** e) ** (1 / e)
    return [(-W + c - c * math.sin(t), end(t, p)) for t in a] + [(x, 1.) for x in np.linspace(-W + c, W - d, n)] + [(W - d + d * math.sin(t), end(t, q)) for t in a[::-1]]
def span(x, k):
    """その断面の下と上の高さ。k は端の閉じ具合"""
    # 下の縁は、上の縁と同じ向きへ、少しだけゆるく下る弧
    a, h, c = B["H"]; q = x / TOP_X
    t = edge_top(x); b = t - (h + (c - a) / 2 * q + ((a + c) / 2 - h) * q * q)
    m = b + (t - b) * B["cap_h" if x < 0 else "cap_l"][1]
    return m - (m - b) * k, m + (t - m) * k
def rim():
    """輪郭の線（左右, 高さ）。縁からの距離を測る"""
    st = back_stations(200); e = [(x, *span(x, k)) for x, k in st]
    p = np.array([(x, lo) for x, lo, _ in e] + [(x, up) for x, _, up in e[::-1]])
    q = np.vstack([p, p[:1]]); l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, l[-1], 2400)
    return np.stack([np.interp(t, l, q[:, i]) for i in (0, 1)], 1)
def ridge(x, z):
    """裏のふくらみの高さ（0〜1）。背柱の線が背板の裏へ登り、上と左右へなだらかに消える"""
    _, a, up, fade, wide = RIDGE
    p = TOP_X if x > 0 else -TOP_X
    h = z - edge_bot(p) - (edge_bot(p + 1) - edge_bot(p - 1)) / 2 * (x - p)
    grow = np.clip((h + 2) / 34, 0, 1); grow = grow * grow * (3 - 2 * grow)
    if abs(x) > TOP_X: wide = 34                                 # 端の側は早めに消し、先を薄く保つ
    a, wide = a - 10 + 10 * grow, 8 + (wide - 8) * grow          # 下の縁では背柱と同じ幅
    t = np.clip(np.hypot(np.maximum(abs(x - p) - a, 0) / wide, np.maximum(h - up, 0) / fade), 0, 1)
    low = np.clip((h - 2) / 16, 0, 1)                            # 下の縁では背柱の面より少し内側から始め、角を出さない
    return (.5 + .5 * np.cos(math.pi * t)) * (.8 + .2 * low * low * (3 - 2 * low))
def back_points(x, k, edge):
    """縦の断面の輪。前の面はそのまま、厚みの変化は裏だけに付ける"""
    lo, up = span(x, k); H = up - lo
    near = np.array([0, .25, 1., 2.2, 4, 7, 11.5, 17, 23.5]) * min(1, H / 80)
    z = np.concatenate([near, np.linspace(near[-1], H - near[-1], 11)[1:-1], H - near[::-1]]) + lo
    d = np.array([np.hypot(edge[:, 0] - x, edge[:, 1] - q).min() for q in z]); d[0] = d[-1] = 0
    t, e, inn, r = LEAF
    rr = r - np.sqrt(np.maximum(r * r - np.maximum(r - d, 0) ** 2, 0))
    th = e + (t - e) * (1 - (1 - np.clip(d / inn, 0, 1)) ** 2)
    g = ridge(x, z); th = th + (RIDGE[0] - th) * g
    f = front_y(x, z)
    front, rear = f + rr, f + th - rr
    n = len(z)
    a, b = np.column_stack([np.full(n, x), front, z]), np.column_stack([np.full(n, x), rear, z])
    m = (a[[0, -1]] + b[[0, -1]]) / 2
    return np.vstack([m[:1], a[1:-1], m[1:], b[-2:0:-1]])

# --- 背柱 ---
ROOT_LEAN = .30                            # 座の所での後ろへの傾き
def post_c(z):
    """根元は起き、上へ行くほど背板の傾きにそろう。1つだけのゆるい反り"""
    z0, z1 = seat_top(P["BACK_Y"]), 505.
    t = np.clip((z - z0) / (z1 - z0), 0, 1.3); L = z1 - z0
    dev = (LN - ROOT_LEAN) * L * t * (1 - t) ** 2 if t < 1 else 0.
    y = P["BACK_Y"] + (z - z0) * LN - dev if z > z0 else P["BACK_Y"] + (z - z0) * ROOT_LEAN
    return np.array([P["XR"] + (TOP_X - P["XR"]) * min(t, 1) ** 2, y, z])
FLARE, WING, SINK = 82, 12, 16              # 上の広がりの始まる深さ、左右への伸び、背板の中へ沈む深さ
FACE = 1.5                                 # 背柱の前の面を、背板の前の面より引っ込める量。正面で下の縁を1本に見せる
def post_ring(z, side=1, n=48, foot=False):
    """上は左右へ少し広がり、背板の裏のふくらみへ続く。根元は座の面で少し広がる"""
    zb = edge_bot(side * TOP_X)
    t = np.clip((z - 318) / (zb - 318), 0, 1)
    v = np.clip((z - (zb + SINK - FLARE)) / FLARE, 0, 1)
    f = v ** 1.8
    a = 36 - 9 * smooth(t * 1.15); b = 40 - 9.5 * smooth(t * 1.05)
    b = b + (RIDGE[0] - FACE - b) * smooth(np.clip((z - zb + 75) / 70, 0, 1))
    c = post_c(z)
    if foot:                                  # 座の面から立ち上がる裾
        g = np.clip(1 - (z - seat_top(c[1])) / 34, 0, 1.2) ** 2.6
        a, b = a + 13 * g, b + 11 * g
    m = 2 * math.pi * np.arange(n) / n; C, S = np.cos(m), np.sin(m)
    e = .68 + .15 * smooth(t * 1.2) - .12 * smooth((t - .6) / .3)
    x = (a / 2 + WING * f) * np.sign(C) * abs(C) ** e
    slope = (edge_bot(side * (TOP_X + 1)) - edge_bot(side * (TOP_X - 1))) / 2
    dz = slope * smooth(v) * x
    s = smooth(np.clip((z - zb + 75) / 70, 0, 1))
    # 上では、背板の面の曲がりにそろえる
    mid = np.array([float(front_y(side * (c[0] + q), z)) for q in x]) + (RIDGE[0] + FACE) / 2
    y = c[1] + (mid - c[1]) * s
    return np.column_stack([c[0] + x, y + dz * LN + b / 2 * np.sign(S) * abs(S) ** e, z + dz])


# --- 座板 ---
DISH, TONGUE = 11, (29, 36, 8)             # 彫りの深さ、桟の上の蟻（首の幅, 先の幅, 高さ）
def sink(x, y):
    """座の彫りの深さ。縁に沿った1本の輪の内側を、なだらかに彫る"""
    a = 236 - 22 * smooth((y - 90) / 330)
    q = (abs(x / a) ** 4 + abs((y - 201) / 172) ** 4) ** .25
    return DISH * max(0, 1 - q ** 4) ** 1.5 + 2.5 * max(0, (50 - y) / 50) ** 2.5
def seat_outline(n=220):
    a = 2 * math.pi * np.arange(4000) / 4000 - math.pi / 2
    C, S = np.cos(a), np.sin(a)
    back = np.where(S > 0, .30, .44)                        # 後ろの角だけ張らせ、背柱の後ろの木を残す
    x = 260 * np.sign(C) * abs(C) ** np.where(S > 0, .40, .44)
    y = 196 + 196 * np.sign(S) * abs(S) ** back
    y = y + 20 * (x / 260) ** 2 * (1 - y / 392)             # 前縁の弧
    x = x * (1 - .085 * smooth((y - 90) / 330))             # 後ろを少しすぼめる
    p = np.column_stack([x, y]); q = np.vstack([p, p[:1]])
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, l[-1], n + 1)[:-1]
    return np.stack([np.interp(t, l, q[:, k]) for k in (0, 1)], 1)
def seat_rings():
    p = seat_outline()
    d = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    nrm = np.stack([-d[:, 1], d[:, 0]], 1) / np.linalg.norm(d, axis=1)[:, None]
    # 裏の斜めの削りの幅。後ろは桟が縁の近くまで来るので狭い
    y = p[:, 1]
    rear = 14
    wide = 41; wide = wide + (rear - wide) * smooth((y - 210) / 130)
    out = [np.column_stack([p + nrm * o, np.zeros(len(p))]) for o in (3.4, 1.2, .1, 0)]
    for q, t in zip(out, (0, 1.0, 3.2, 5.2)): q[:, 2] = seat_top(q[:, 1]) - t
    # 表の彫り。縁から中央へ、輪を縮めながら面をつなぐ
    o = np.array([0., 198.])
    for k in (.97, .945, .91, .86, .79, .70, .59, .47, .35, .23, .12, .03):
        q = o + (p - o) * k
        d = np.array([sink(*v) for v in q]) if k > .05 else np.full(len(q), sink(*o))
        out.insert(0, np.column_stack([q, seat_top(q[:, 1]) - d]))
    for k in (.012, .06, .15, .28, .44, .62, .8, .93, 1):       # 縁は薄く、裏の平らな面へなめらかに消える
        q = p + nrm * (k * wide)[:, None]
        t = 7.2 + (P["T"] - 7.2) * (1 - (1 - k) ** 1.9)
        out.append(np.column_stack([q, seat_top(q[:, 1]) - t]))
    return out


# --- 立体にする ---
def loop(pts):
    return Wire([Edge.make_spline([Vector(*map(float, p)) for p in pts], periodic=True, parameters=np.linspace(0, 1, len(pts) + 1).tolist())])
def loft(rings):
    b = BRepOffsetAPI_ThruSections(True, False)
    b.CheckCompatibility(False)
    for r in rings:
        b.AddWire(loop(r).wrapped)
    b.Build()
    s = Solid(TopoDS.Solid(b.Shape()))
    return s if s.volume > 0 else Solid(TopoDS.Solid(b.Shape().Reversed()))
def even(p, n):
    """輪郭の点を等間隔に取り直す"""
    q = np.vstack([p, p[:1]])
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, l[-1], n + 1)[:-1]
    return np.stack([np.interp(t, l, q[:, k]) for k in range(3)], 1)
def big(s): return s.solids().sort_by(lambda v: v.volume)[-1]
def bar(c, axis, x, size):
    """c を中心に、axis の向きへ長い角棒。size は（x の向き, 直角の向き, 長さ）"""
    z = unit(axis); x = unit(np.asarray(x, float) - z * (np.asarray(x, float) @ z))
    return Plane(origin=tuple(map(float, c)), x_dir=tuple(map(float, x)), z_dir=tuple(map(float, z))).location * Box(*size)
def half(c, n):
    """点 c を通り、n の向きの側をすべて含む塊"""
    n = unit(n)
    return Plane(origin=tuple(map(float, c)), x_dir=(1, 0, 0), z_dir=tuple(map(float, n))).location * Pos(0, 0, 250) * Box(900, 900, 500)
UP = unit([0, SL, 1])                      # 座に直角な向き
def tongue(y0, y1, grow=0.):
    """桟の上の蟻。座板の溝も同じ形"""
    w0, w1, h = TONGUE
    pts = [(-w0 / 2 - grow, -4), (w0 / 2 + grow, -4), (w0 / 2 + grow, 0), (w1 / 2 + grow, h + grow), (-w1 / 2 - grow, h + grow), (-w0 / 2 - grow, 0)]
    o = np.array([P["XR"], y0, under(y0)])
    v = [Vector(*map(float, o + np.array([a, 0, 0]) + UP * b)) for a, b in pts]
    f = Face(Wire([Edge.make_line(v[i], v[(i + 1) % 6]) for i in range(6)]))
    s = Solid.extrude(f, Vector(0, y1 - y0, -SL * (y1 - y0)))
    return s if s.volume > 0 else Solid(TopoDS.Solid(s.wrapped.Reversed()))
def tile(s, areas=(3000, 2600, 3400, 2200, 4000)):
    """形は変えずに、大きな曲面を小さな面に分ける。画像用の三角形が細かくそろう"""
    for area in areas:
        d = ShapeUpgrade_ShapeDivideArea(s.wrapped)
        d.SetMaxArea(area); d.Perform()
        t = Compound.cast(d.Result()).solids()[0].fix()
        if t.is_valid and abs(t.volume / s.volume - 1) < 1e-3: return t
    return s


CUT = {True: .352, False: .684}             # 弓を脚と桟に分ける位置
PEG = {True: (18, 32, 32, 0), False: (22, 28, 34, 8)}      # 脚のほぞ（左右, 奥行, 長さ, 前へのずらし）
PEG_Y = {1: .5, -1: -.35}                   # 上のほぞを厚みの中央へ寄せる量
POST_PEG, TOP_PEG = (26, 34, 50), (24, 16, 38)       # 背柱の下と上のほぞ
ROOT_AXIS, TOP_AXIS = unit([0, ROOT_LEAN, 1]), unit([0, LN + .002, 1])      # ほぞの向き。左右で平行
def cut_plane(front):
    fi, fo, _ = bow_curves()
    a, b = fi(CUT[front]), fo(CUT[front])
    m = (a + b) / 2; t = unit([0, *(fi(CUT[front] + .01) - fi(CUT[front] - .01) + fo(CUT[front] + .01) - fo(CUT[front] - .01))])
    n = unit([0, *np.array([-(b - a)[1], (b - a)[0]])]); n = n if n[2] > 0 else -n
    return np.array([float(splay(m[1])), *m]), n
def neck_c(side):
    """背柱の上の肩の中心。ここより上は背板と一体で削り出す"""
    return post_ring(edge_bot(side * TOP_X) - 16, side).mean(0)
def seat_blank():
    s = loft(seat_rings()) - half([0, 0, P["FRONT"] - P["T"]], -UP)
    return big(s)
def above(lift=0., x0=-280, x1=280, y0=-30, y1=430, n=(57, 47), high=60):
    """座の表の面より上をすべて含む塊"""
    g = [[Vector(x, y, seat_top(y) - sink(x, y) + (lift(y) if callable(lift) else lift)) for y in np.linspace(y0, y1, n[1])] for x in np.linspace(x0, x1, n[0])]
    return Solid.extrude(Face.make_surface_from_array_of_points(g), Vector(0, 0, high))
KEYS = ((84, 152), (210, 278)); SLIDE = 74   # 桟の蟻（2か所の始まりと終わり）、差し込んでから前へ滑らせる長さ
def pocket(y0, y1):
    """蟻を下から入れるための、まっすぐな穴"""
    m = (y0 + y1) / 2; w, h = TONGUE[1] + 1, TONGUE[2] + .3
    c = np.array([P["XR"], m, under(m)]) + UP * (h / 2 - 2)
    return bar(c, UP, (1, 0, 0), (w, y1 - y0, h + 4))


def bow_parts():
    """弓を、前脚・桟・後ろ脚に分ける"""
    bow = loft([even(bow_ring(u, 60, 30), 48) for u in np.linspace(0, 1, 64)]) - Pos(0, 0, -100) * Box(1500, 1500, 200)
    # 上の面は座の裏の平らな面に合わせる。後ろの端だけは、座の縁の裏の削りに沿わせて、すき間を残さない（桟は後ろから入る）
    top = half([0, 0, P["FRONT"] - P["T"]], UP)
    seat = seat_blank()
    bow = big(big(bow - (top & Pos(0, -646, 0) * Box(2000, 2000, 2000))) - seat)
    bow = big(bow - (Pos(0, 0, -.3) * seat & Pos(0, 866, 0) * Box(2000, 1000, 2000)))      # 後ろの端の削りとの間は 0.3 空ける
    legs, rail = {}, bow
    for front in (True, False):
        c, n = cut_plane(front)
        side = half(c, -n) & Pos(0, -300 if front else 700, 0) * Box(1500, 1000, 1500)
        a, b, l, off = PEG[front]
        o = c - np.array([0, n[2], -n[1]]) * off
        g = unit([0, .14, 1]) if front else n           # 前脚のほぞは、脚の木目の向きに通す
        legs[front] = big(big(bow & side) + (bar(o + g * (l - 16) / 2, g, (1, 0, 0), (a, b, l + 16))))
        rail = big(big(rail - side) - bar(o + g * (l + 1 - 16) / 2, g, (1, 0, 0), (a, b, l + 17)))
    for k in KEYS: rail = big(rail + tongue(*k))
    c = root_c(); a, b, l = POST_PEG
    rail = big(rail - bar(c - ROOT_AXIS * (l + 1 - 20) / 2, ROOT_AXIS, (1, 0, 0), (a, b, l + 21)))
    return legs[True], legs[False], rail
def root_c():
    """背柱の下の肩の中心（桟の上の面との交点）"""
    c = post_c(300.)
    return c - ROOT_AXIS * (((c - [0, 0, P["FRONT"] - P["T"]]) @ UP) / (ROOT_AXIS @ UP))
def post_parts(side):
    """背柱と、背板の側に残す部分"""
    zb = edge_bot(side * TOP_X)
    zs = np.concatenate([np.linspace(296, 356, 22), np.linspace(362, zb + SINK, 34)])
    whole = loft([post_ring(z, side, foot=True) for z in zs])
    c = neck_c(side); a, b, l = TOP_PEG
    neck, stem = big(whole & half(c, TOP_AXIS)), big(whole - half(c, TOP_AXIS))
    # 根元の裾は座の面から GAP だけ浮かせ、力をかけない。座の中を通る所は、少し細い棒のまま桟まで届く
    stem = big(stem & above(GAP, 130, 226, 300, 480, (17, 31), 300))
    y = P["BACK_Y"]
    stub = loft([post_ring(z, side) for z in np.linspace(268, seat_top(y) + 8, 7)]) - half([0, 0, P["FRONT"] - P["T"]], -UP)
    stem = big(stem + big(stub))
    f, (p, q, m) = root_c(), POST_PEG
    stem = big(stem + bar(f - ROOT_AXIS * (m - 8) / 2, ROOT_AXIS, (1, 0, 0), (p, q, m + 8)))
    c = c + [0, PEG_Y[side], 0]            # 穴の前後の壁をそろえる
    stem = big(stem + bar(c + TOP_AXIS * (l - 12) / 2, TOP_AXIS, (1, 0, 0), (a, b, l + 12)))
    return stem, neck, bar(c + TOP_AXIS * (l + 1 - 12) / 2, TOP_AXIS, (1, 0, 0), (a, b, l + 13))
GAP = lambda y: .5 + .45 * float(smooth((y - 344) / 24))      # 裾と座の面のすき間。後ろだけ広い
def back_part(necks):
    edge = rim()
    back = tile(loft([back_points(x, k, edge) for x, k in back_stations()]), (500, 600, 400))      # 先に面を分け、あとの足し引きを安定させる
    for neck, way in necks: back = big(big(back + neck) - way)
    return back
def seat_part():
    flip = lambda s: mirror(s, about=Plane.YZ)
    seat = seat_blank()
    # 背柱の穴。左右と前は 0.45、後ろは 1.2 空ける
    def ring(z):
        q = post_ring(z, 1); c = q.mean(0); d = q - c
        d[:, 0] += .45 * np.sign(d[:, 0]) * (abs(d[:, 0]) > 1); d[:, 1] += np.where(d[:, 1] > 1, 1.2, np.where(d[:, 1] < -1, -.45, 0))
        return c + d
    slot = loft([ring(z) for z in np.linspace(266, 345, 9)])
    cuts = [slot]
    for a, b in KEYS: cuts += [tongue(a - 5, b + 4), pocket(b + 2, min(b + SLIDE, 352))]
    for g in cuts: seat = big(big(seat - g) - flip(g))
    return seat


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。"""
    flip = lambda s: mirror(s, about=Plane.YZ)
    front, rear, rail = bow_parts()
    (pr, nr, wr), (pl, nl, wl) = post_parts(1), post_parts(-1)
    out = {"post_r": pr, "post_l": flip(pl)}
    back, seat = back_part([(nr, wr), (flip(nl), flip(wl))]), seat_part()
    out |= {"leg_front_r": front, "leg_rear_r": rear, "rail_r": rail}
    out |= {n[:-1] + "l": flip(out[n]) for n in ("leg_front_r", "leg_rear_r", "rail_r")}
    out |= {"seat": seat, "back": back}
    return {n: tile(v) if n == "seat" else v.fix() if n == "back" else tile(v, (500, 600, 420, 800, 1100, 3000)) for n, v in out.items()}
