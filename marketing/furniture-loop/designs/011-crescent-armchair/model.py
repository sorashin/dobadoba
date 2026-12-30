import math

import numpy as np
from build123d import Box, Compound, Edge, Face, Plane, Pos, Solid, Vector, Wire, mirror
from nanocct import TopoDS
from nanocct.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from nanocct.ShapeUpgrade import ShapeUpgrade_ShapeDivideArea
from scipy.interpolate import BSpline, CubicSpline
from scipy.optimize import fsolve

# --- 変えどころ（座の前縁が奥行0、後ろが正） ---
P = dict(
    TOP_F=420, SLOPE=20 / 395,                       # 座の前縁の高さと、後ろへの下がり
    BACK_Y=447, BACK_R=370,                          # 三日月の中央の位置と丸み
    ARM_X=265, ARM_Y=108, CURL=.0036,                # 肘が前脚に載る位置（ここが最も外）、そこから先を内へ向ける曲がり
    CORNER=62, TIP_Y=54,                             # 角の丸みの広がり、肘の先
    F=((6, 270), (47, 247)), R=((490, 210), (386, 193)), R_X=180,   # 脚の足先と座の高さでの中心（奥行, 左右）
    ZTOP=(750, 750, 744, 717, 677, 652, 639.5, 629.5, 621.5),             # 上の縁の高さ
    W=(104, 104, 97, 76, 47, 42, 39, 36.5, 35),                       # 三日月の幅（背では高さ）
    T=(38, 37, 35, 34, 33, 33.5, 34, 34, 34),                         # 三日月の厚み
    ROLL=(16, 16, 15.5, 20.5, 37, 68, 91, 97, 98),                      # 寝かせる角度（0で縦、90で水平、90を超えると外の縁が下がる）
    TIP=(.67, .55),                                  # 肘の先の、幅と厚みの残し方
)
FOOT, BELLY, NECK = (24, 24), (35, 41), (26, 25)     # 脚の断面（左右, 奥行）
Z_BELLY, SOFT = 392, (130, 120)                      # いちばん太い高さと、そこの丸み（下, 上）
LEAN = 18                                            # 三日月をかぶせる向き（後ろへ倒す角度）
# 脚の上端の広がり：始まる深さ、曲線に沿った前と後ろへの伸び、上端の左右の半幅、三日月へ重ねる深さ
ROOT = {True: (115, 20, 40, 15, 5), False: (95, 24, 17, 11.5, 10)}
NOSE, LIFT = 26, .55                                 # 肘の先を丸める長さと、その間に下の面を上へ削り上げる割合
SKIN, GLUE = 9.5, 1                                  # 前脚のほぞの上に残す厚み（芯で）、穴の底の接着剤の逃げ
SPLIT = {True: 9, False: 6}                          # 三日月と脚の分け目。裏に触れる平面からの下がり

unit = lambda v: np.asarray(v, float) / np.linalg.norm(v)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)


def glide(c, u):
    """制御値を順になぞる、折れのない変化。制御値が一方向なら結果も一方向になる"""
    k, n = 3, len(c)
    kn = np.concatenate([[0] * k, np.linspace(0, 1, n - k + 1), [1] * k])
    return BSpline(kn, np.asarray(c, float), k)(np.clip(u, 0, 1))


# --- 三日月 ---
def plan():
    """上から見た中心線。曲がりの強さを1つのなめらかな山で決め、角で折れないようにする"""
    s = np.linspace(0, 640, 6401)
    def run(q):
        a, m = q[0] / 1000, q[1] * 100
        k = (1 / P["BACK_R"]) * (1 - smooth((s - m + 60) / 160)) + a * np.exp(-((s - m) / P["CORNER"]) ** 2) + P["CURL"] * smooth((s - m - 170) / 110)
        th = np.concatenate([[0], np.cumsum((k[1:] + k[:-1]) / 2 * np.diff(s))])
        x = np.concatenate([[0], np.cumsum(np.cos((th[1:] + th[:-1]) / 2) * np.diff(s))])
        y = P["BACK_Y"] - np.concatenate([[0], np.cumsum(np.sin((th[1:] + th[:-1]) / 2) * np.diff(s))])
        return th, x, y, k
    def err(q):
        th, x, y, _ = run(q)
        return [(np.interp(-P["ARM_Y"], -y, th) - math.pi / 2) * 100, np.interp(-P["ARM_Y"], -y, x) - P["ARM_X"]]
    th, x, y, k = run(fsolve(err, [8, 2.4]))
    end = np.interp(-P["TIP_Y"], -y, s)
    return s, th, x, y, k, end


def section(w, t, flat=0., n=72):
    """三日月の断面。+側（背では上、肘では外）の縁を少し締め、-側は丸くする。flat は、脚が付く所の裏を平らに、上を丸くする割合"""
    a = 2 * math.pi * np.arange(n) / n
    C, S_ = np.cos(a), np.sin(a)
    e = np.where(C > 0, .62, .8)
    e = np.where(S_ < 0, e + (.32 - e) * flat, e + (1 - e) * .5 * flat)      # 肘では上の面を丸くして、外の縁へなだらかに落とす
    return np.stack([w / 2 * np.sign(C) * abs(C) ** .92, t / 2 * np.sign(S_) * abs(S_) ** e], 1)


def crescent():
    s, th, x, y, k, end = plan()
    at = lambda v, q: np.interp(q, s, v)
    zt = lambda q: glide(P["ZTOP"], q / end)
    sf = np.interp(-P["ARM_Y"], -y, s)
    def frame(q, cap=1.0):          # cap: 先の丸み。上はなだらかに残し、裏から削ぐ
        u, h = q / end, at(th, q)
        flat = np.array([math.cos(h), -math.sin(h), 0])
        out = np.array([math.sin(h), math.cos(h), 0])
        r = math.radians(float(glide(P["ROLL"], u)))
        w, t = float(glide(P["W"], u)), float(glide(P["T"], u))
        f = smooth((q - sf + 120) / 90)
        v = np.clip((q - sf + 14) / (end - sf + 14), 0, 1) ** 1.45     # 脚の上から先へ、薄く細くする
        w, t = w * (1 - (1 - P["TIP"][0]) * v), t * (1 - (1 - P["TIP"][1]) * v)
        dz = 0.
        for _ in range(2):          # 上の縁の高さから中心の高さを逆算する
            T = unit(flat + [0, 0, dz])
            up = unit(np.cross(out, T)); up = up if up[2] > 0 else -up
            H = math.cos(r) * up + math.sin(r) * out
            N = np.cross(T, H)
            sec = section(w, t, f)
            zc = float(zt(q)) - (sec @ np.array([H[2], N[2]])).max()
            dz = float(zt(min(q + 1, end)) - zt(max(q - 1, 0))) / 2
        c = np.array([at(x, q), at(y, q), zc]) + N * (t / 2 * (1 - cap ** .8) * LIFT)
        return dict(s=q, c=c, T=T, H=H, N=N, w=w, t=t, ring=c + section(w * cap, t * cap ** .8, f) @ np.array([H, N]))
    return frame, end


def crescent_rings(n=70, nose=NOSE):
    frame, end = crescent()
    q = np.linspace(0, end - nose, n)
    rows = [frame(v) for v in q]
    for a in np.radians(np.linspace(0, 88, 18)[1:]):   # 先を丸く納める
        rows.append(frame(end - nose + nose * math.sin(a), math.cos(a) ** .9))
    return rows


# --- 脚 ---
def leg_size(z, top):
    if z < Z_BELLY: d, far, end, r = Z_BELLY - z, Z_BELLY, FOOT, SOFT[0]
    else: d, far, end, r = z - Z_BELLY, top - Z_BELLY, NECK, SOFT[1]
    g = lambda v: math.sqrt(v * v + r * r) - r
    f = min(g(d) / g(far), 1.15)
    return np.array([b + (a - b) * f for a, b in zip(end, BELLY)])


def lean():
    return np.array([0, math.sin(math.radians(LEAN)), math.cos(math.radians(LEAN))])


def root(front):
    """脚が三日月に入る所。裏の面に沿った平面と、その上の向き"""
    frame, end = crescent()
    q = np.linspace(60, end - 20, 1200)
    k = np.array([frame(v)["c"] for v in q[::6]])
    v = q[::6][np.argmin(abs(k[:, 1] - P["ARM_Y"])) if front else np.argmin(abs(k[:, 0] - P["R_X"]))]
    def low(u):
        f = frame(u)
        c = f["c"] if front else f["c"] - .42 * f["w"] * f["H"]
        return np.array([c[0], c[1], f["ring"][:, 2].min()])
    _, af, aa, half, sink = ROOT[front]
    b = NECK[1 if front else 0] / 2
    span = np.linspace(-(b + aa), b + af, 15)
    p = np.array([low(v + e) for e in span])
    T = unit(p[-1] - p[0]); E = unit(np.array([T[1], -T[0], 0])); E = E if E[0] > 0 else -E
    n = np.cross(T, E); n = n if n[2] > 0 else -n
    c = low(v) + (0 if front else 2) * E * np.sign(E[1]); c = c + n * ((p[0] - c) @ n + (1.1 if front else 0))      # 広がりの前後の端で裏の面に触れる平面。前脚は 1.1 だけ中へ入れ、段を残さない
    return dict(c=c, T=T, E=E, n=n, v=v, f=frame(v))


def leg(front, grow=0., n=30):
    """足先、座の高さ、三日月の裏の3点を通る1本の曲線。上端は丸く広がって、三日月の裏へ流れ込む"""
    g = root(front)
    top = g["c"]
    hf, af, aa, half, _ = ROOT[front]
    a, b = P["F" if front else "R"]
    zz = [0, Z_BELLY, top[2]]
    Y = np.polyfit(zz, [a[0], b[0], top[1]], 2); X = np.polyfit(zz, [a[1], b[1], top[0]], 2)
    c = lambda z: np.array([np.polyval(X, z), np.polyval(Y, z), z])
    m = 2 * math.pi * np.arange(48) / 48
    C, S_ = np.cos(m), np.sin(m)
    rings = []
    side = lambda z: np.clip(1 - (top[2] - z) / 190, 0, 1) ** 2      # 前脚の左右は、ずっと下から少しずつ肘の幅へ広げる
    def ring(z, w, k=0., open_=0.):
        """k: 三日月の裏の向きへそろえる割合、open_: 広がりの割合"""
        T = unit(c(z + 1) - c(z - 1))
        ax = unit(np.array([1, 0, 0]) - T * T[0]); ay = np.cross(T, ax); ay = ay if ay[1] > 0 else -ay
        # 三日月に沿う向き（前脚では奥行、後ろ脚では左右）と、直角の向き
        u0, w0 = (-ay, ax) if front else (-ax, ay)
        E = g["E"] if front else (g["E"] if g["E"][1] > 0 else -g["E"])
        T_ = g["T"] if g["T"] @ u0 > 0 else -g["T"]
        u, e = unit(u0 + (T_ - u0) * k), unit(w0 + (E - w0) * k)
        lu, le = (w[1] / 2, w[0] / 2) if front else (w[0] / 2, w[1] / 2)
        fore, aft = (af, aa) if T_ @ g["T"] > 0 else (aa, af)
        A = np.where(C > 0, lu + fore * open_, lu + aft * open_)
        B = le + (half - le) * (side(z) if front else open_)
        rings.append(c(z) + np.outer(A * np.sign(C) * abs(C) ** .84, u) + np.outer(B * np.sign(S_) * abs(S_) ** .84, e))
    for z in np.linspace(-15, top[2] - hf, n)[:-1]:
        ring(z, leg_size(z, top[2]) + 2 * grow)
    for v in 1 - np.sin(np.radians(np.linspace(0, 79, 20))) / math.sin(math.radians(79)) * .985:      # v: 三日月の裏までの残り
        z = top[2] - hf * (v - .015)
        ring(z, leg_size(z, top[2]) + 2 * grow, float(smooth(1 - v)), 1 - (1 - (1 - v) ** 1.7) ** (1 / 1.7))
    return rings, c, g


# --- 座板 ---
HALF = [(0, 0), (100, 2), (170, 7.5), (208, 14), (233, 25.5), (247, 44), (254, 70), (257, 102), (256, 142), (250, 205),
        (240.5, 270), (229.5, 325), (219, 358), (204, 378), (178, 389), (135, 394), (75, 397), (0, 398)]
CROWN = 14                                 # 座の前縁の山なり（中央が高い）
SEAT_T = 28


def outline(n=200):
    h = np.array(HALF, float)
    p = np.vstack([h, (h * [-1, 1])[-2:0:-1], h[:1]])
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1) ** .5)])
    q = CubicSpline(s, p, bc_type="periodic")(np.linspace(0, s[-1], 4001))
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, l[-1], n + 1)[:-1]
    return np.stack([np.interp(t, l, q[:, k]) for k in (0, 1)], 1)


def seat_top(y): return P["TOP_F"] - P["SLOPE"] * y
def under(y): return seat_top(y) - SEAT_T


def crown(q):
    return CROWN * np.minimum(abs(q[..., 0]) / 235, 1.1) ** 2 * smooth((210 - q[..., 1]) / 200)


def seat_rings():
    p = outline()
    d = np.roll(p, -1, 0) - np.roll(p, 1, 0)
    nrm = np.stack([-d[:, 1], d[:, 0]], 1) / np.linalg.norm(d, axis=1)[:, None]
    out = []
    for o, t in ((4.6, 0), (2.4, .9), (.7, 3), (0, 6.5), (.7, 9.6), (3, 12.8), (8, 16.8), (15, 21.8), (22, 27), (25, SEAT_T + 1)):
        q = p + nrm * (o * (1 - .6 * smooth((p[:, 1:] - 350) / 30)) if t > 9 else o)       # 後ろの縁は桁に近いので、斜めの削りを浅くする
        out.append(np.column_stack([q, seat_top(q[:, 1]) - t - crown(p) * (1 - t / SEAT_T)]))
    return out


# --- 立体にする ---
def loop(pts):
    """閉じた輪。どの断面も同じ刻みにそろえる"""
    return Wire([Edge.make_spline([Vector(*map(float, p)) for p in pts], periodic=True, parameters=np.linspace(0, 1, len(pts) + 1).tolist())])


def loft(rings):
    b = BRepOffsetAPI_ThruSections(True, False)
    b.CheckCompatibility(False)
    for r in rings:
        b.AddWire(loop(r).wrapped)
    b.Build()
    s = Solid(TopoDS.Solid(b.Shape()))
    return s if s.volume > 0 else Solid(TopoDS.Solid(b.Shape().Reversed()))


def even(p, n=40):
    """輪郭の点を等間隔に近づけて取り直す"""
    q = np.vstack([p, p[:1]])
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, l[-1], n + 1)[:-1]
    return np.stack([np.interp(t, l, q[:, k]) for k in range(q.shape[1])], 1)


SEAM, SPLINE = 115, (76, 15, 50)          # 三日月の継ぎ目（中央からの長さ）、別木のほぞ（長さ、厚み、高さ）
DISH = 8                                   # 座のくぼみ
RAIL_T, RAIL_H = (21, 24), 34              # 桁の厚み（中央、脚の際）、中央の高さ
INSET = 1                                  # 桁が座の縁から内へ入る量
END_H = dict(side=(102, 96), front=94, back=80)  # 脚の芯での桁の高さ。左右の桁は（前, 後ろ）（脚の表では約84）
STEP = (340, 18)                           # 座板の後ろの裏の段（始まる奥行、残す厚み）。段の面は滑る向きと平行


def bed(side):
    """座の裏の平らな面。桁の上端（side=1）と座板の裏（side=-1）を、同じ面で切りそろえる"""
    tilt = Plane(origin=(0, 200, under(200)), x_dir=(1, 0, 0), z_dir=(0, P["SLOPE"], 1))
    return tilt.location * Pos(0, 0, 50 * side) * Box(900, 900, 100)


def seat():
    r = seat_rings()
    p = r[3][:, :2]
    body = loft([np.column_stack([r[0][:, :2] + (r[0][:, :2] - r[1][:, :2]) * 1.2, seat_top(r[0][:, 1]) - crown(p) + 5])] + r[1:])
    # 上面：前縁と左右は浅く、腰の当たる所をいちばん深くする
    hw = lambda y: np.interp(y, [0, 60, 140, 270, 400], [232, 250, 256, 240, 200])
    def sink(x, y):
        u = min(abs(x) / (hw(y) - 8), 1)
        v = np.interp(y, [18, 245, 385], [0, 1, 2])
        ph = math.sin(math.pi / 2 * v) if v < 1 else math.cos(math.pi / 2 * (v - 1))
        return DISH * max(ph, 0) ** 1.4 * (1 - u ** 3) ** 1.6 + 3 * max(0, (60 - y) / 60) ** 2.5 + float(crown(np.array([x, y], float)))
    grid = [[Vector(x, y, seat_top(y) - sink(x, y)) for y in np.linspace(-30, 440, 41)] for x in np.linspace(-280, 280, 57)]
    return body - Solid.extrude(Face.make_surface_from_array_of_points(grid), Vector(0, 0, 60)) - bed(-1) \
        - Pos(0, STEP[0] + 450, 0) * Pos(0, 0, SEAT_T - STEP[1] - P["SLOPE"] * (STEP[0] + 450)) * step_block()


def step_block():
    """座板の後ろの裏を切り取る塊。上の面が座の傾きと平行"""
    q = Plane(origin=(0, 0, P["TOP_F"] - SEAT_T), x_dir=(1, 0, 0), z_dir=(0, P["SLOPE"], 1))
    b = Pos(0, 0, -50) * Box(354, 900, 100)      # 後ろ脚の間だけ
    return q.location * b.fillet(2.5, b.faces().sort_by()[-1].edges())      # 入り隅を丸める


def rail(axis, u0, u1, line, reach, rise=22, end=False):
    """桁。上は座の裏に合わせて平ら。中央は細く、脚の際だけ高さと厚みがなめらかに増す。
    rise は、座の縁の裏の斜めの所まで上へ伸ばす量（あとで座板の形に合わせて切る）"""
    rings = []
    for w in np.linspace(0, 1, 41):
        u, v = u0 + (u1 - u0) * w, line(w)
        d = (min(w, 1 - w) * (u1 - u0)) - 4       # 脚の芯の近くからの距離
        k = max(0, 1 - max(d, 0) / reach[0]) ** reach[1]
        h = RAIL_H + (np.atleast_1d(reach[2])[-1 if w > .5 else 0] - RAIL_H) * k
        t = RAIL_T[0] + (RAIL_T[1] - RAIL_T[0]) * k
        z = under(u if axis else v)
        a = 2 * math.pi * np.arange(160) / 160
        C, S_ = np.cos(a), np.sin(a)
        q = v + t / 2 * np.sign(C) * abs(C) ** .62
        zz = z - h * .45 + np.where(S_ > 0, h * .45 + 4 + rise, h * .55) * np.sign(S_) * abs(S_) ** np.where(S_ > 0, .3, .62)
        rings.append(even(np.column_stack([q, np.full(160, u), zz] if axis else [np.full(160, u), q, zz])))
    return rings[-1] if end else loft(rings)


def tile(s):
    """形は変えずに、大きな曲面を小さな面に分ける。画像用の三角形が細かくそろう。面が壊れる分け方は使わない"""
    for area in (3000, 2600, 3400, 2200, 4000):
        d = ShapeUpgrade_ShapeDivideArea(s.wrapped)
        d.SetMaxArea(area)
        d.Perform()
        t = Compound.cast(d.Result()).solids()[0].fix()
        if t.is_valid and abs(t.volume / s.volume - 1) < 1e-3: return t
    return s


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。"""
    flip = lambda s: mirror(s, about=Plane.YZ)
    big = lambda s: s.solids().sort_by(lambda v: v.volume)[-1]
    frame, end = crescent()
    # 三日月：中央と左右の肘。継ぎ目は曲線に直角。どちらも継ぎ目の先まで作ってから切るので、線が折れない
    j = frame(SEAM)
    cut = Plane(origin=tuple(j["c"]), x_dir=tuple(j["H"]), z_dir=tuple(j["T"])).location
    half = [frame(v)["ring"] for v in np.linspace(0, SEAM + 36, 18)]
    ends = cut * Pos(0, 0, 100) * Box(400, 400, 200)
    crest = loft([r * [-1, 1, 1] for r in half[:0:-1]] + half) - ends - flip(ends)
    rows = [r["ring"] for r in crescent_rings(80) if r["s"] > SEAM - 60]
    arm = loft(rows) - cut * Pos(0, 0, -100) * Box(400, 400, 200)
    key = Plane(origin=tuple(j["c"] - j["H"] * 2), x_dir=tuple(j["T"]), z_dir=tuple(j["H"])).location * Box(*SPLINE)
    crest = big(big(crest - key) - flip(key))
    # 脚。上端の広がりは三日月の裏の出っ張りとして一体で削り出し、その下の平らな面で脚を突き付ける。
    # ほぞは LEAN の向きにそろえ、上から一度にかぶせる
    rf, cf, gf = leg(True)
    rr, cr, gr = leg(False)
    up = lean()
    floor = Pos(0, 0, -50) * Box(1200, 1200, 100)
    def head(rings, g, front, long, thick, deep):
        fix = lambda q: q if q.volume > 0 else Solid(TopoDS.Solid(q.wrapped.Reversed()))
        whole = loft(rings) - floor
        plug = fix(Solid.extrude(Face(loop(rings[-1])), Vector(*map(float, g["n"] * ROOT[front][4]))))
        o = g["c"] - g["n"] * SPLIT[front]
        above = Plane(origin=tuple(map(float, o)), x_dir=tuple(g["T"]), z_dir=tuple(g["n"])).location * Pos(0, 0, 100) * Box(400, 400, 200)
        near = min(rings, key=lambda q: abs((q.mean(0) - o) @ g["n"]))
        c = near.mean(0) if not front else g["c"] - g["n"] * SPLIT[front]
        c = c - up * ((c - o) @ g["n"]) / (up @ g["n"])
        x = unit(g["T"] - up * (g["T"] @ up))
        peg = lambda a, e=0: Plane(origin=tuple(map(float, c + up * (deep + e - a) / 2)), x_dir=tuple(x), z_dir=tuple(up)).location * Box(long, thick, deep + e + a)
        # 前脚のほぞの先は、肘の上の面と平行に切る。穴はそれより GLUE 深く彫り、上に SKIN を残す
        f = g["f"]
        skin = lambda e: Plane(origin=tuple(map(float, f["c"] + f["N"] * (f["t"] / 2 - SKIN - GLUE + e))), z_dir=tuple(map(float, f["N"]))).location * Pos(0, 0, 50) * Box(300, 300, 100)
        cut = (lambda q, e=0: big(q - skin(e))) if front else (lambda q, e=0: q)
        return big(whole - above), big(big(whole & above) + plug), cut(peg(12)), cut(peg(40, GLUE), GLUE)
    foot_f, boss_f, peg_f, hole_f = head(rf, gf, True, 28, 12, 28)
    foot_r, boss_r, peg_r, hole_r = head(rr, gr, False, 28, 16, 32)
    lf, lr = foot_f, foot_r          # 桁の穴を彫ってから、最後にほぞを足す
    arm = big(big(arm + boss_f) + boss_r)
    for v in (hole_f, hole_r, key):
        arm = big(arm - v)
    # 桁
    zf, zr = under(P["F"][1][0]), under(P["R"][1][0])
    a, b = cf(zf - 30), cr(zr - 30)
    bump = lambda w: (1 - (2 * w - 1) ** 2) ** 2
    lines = dict(side=(1, a[1], b[1], lambda w: a[0] - 3 + (b[0] - a[0] + 3) * w + 2.5 * smooth((w - .7) / .3) - 13 * bump(w), (190, 3., END_H["side"])),
                 front=(0, -a[0], a[0], lambda w: a[1] + 4 - 3 * bump(w), (250, 4.5, END_H["front"])),
                 back=(0, -b[0], b[0], lambda w: b[1] - 14 - 8 * bump(w), (190, 3.4, END_H["back"])))
    # 座板。桁は座の縁の裏の斜めの所まで立ち上げ、すき間を見せない。縁の内側 INSET だけで受ける
    s = seat()
    o = outline()
    d = np.roll(o, -1, 0) - np.roll(o, 1, 0)
    o = o + np.stack([-d[:, 1], d[:, 0]], 1) / np.linalg.norm(d, axis=1)[:, None] * INSET
    core = Solid.extrude(Face(loop(np.column_stack([o, np.full(len(o), 200.)]))), Vector(0, 0, 300))
    slide = Pos(0, 3, -.06 - P["SLOPE"] * 3)       # 奥行が伸びたときの位置
    outside = bed(1) - core
    def fit(q):
        return big(rail(*q) - outside - s - slide * s)
    side, front, back = (fit(lines[n]) for n in ("side", "front", "back"))
    box = lambda x0, x1, y0, y1, z0, z1: Pos((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2) * Box(x1 - x0, y1 - y0, z1 - z0)
    pf = box(a[0] - 22, a[0] + 12, a[1] - 3, a[1] + 9, zf - 46, zf - 4)                 # 前の桁 → 前脚（上）
    ps0 = box(a[0] - 9, a[0] + 3, a[1] - 16, a[1] + 26, zf - 81, zf - 50)               # 左右の桁 → 前脚（下）
    ps1 = box(b[0] - 6, b[0] + 6, b[1] - 26, b[1] + 14, zr - 81, zr - 41)              # 左右の桁 → 後ろ脚（下）
    pb = box(b[0] - 24, b[0] + 10, b[1] - 14, b[1] - 2, zr - 37, zr - 4)                    # 後ろの桁 → 後ろ脚（上）
    # 前後の桁が先に脚へ入り、左右の桁の角がそれをよける
    front, back = big(big(front - lf) - flip(lf)), big(big(back - lr) - flip(lr))
    # 左右の枠は横から差し込む。前の桁の端は、ほぞより下では裏の角を欠いて左右の桁を受け、すき間を前から見せない
    lap = box(a[0] - 18, a[0] + 15, a[1] - 2.5, a[1] + 40, 200, zf - 52)
    front = big(big(front - lap) - flip(lap))
    side = big(big(big(side - lf) - lr) - front)
    side = big(side - back)
    # ほぞの高さでは、前後の桁がいちばん太い所の形で、左右の桁の角を抜いておく
    for n in ("front", "back"):
        way = Solid.extrude(Face(loop(rail(*lines[n], end=True))), Vector(-26, 0, 0))
        side = big(side - (way - lap if n == "front" else way))
    side = side + (ps0 & lf) + (ps1 & lr)
    front, back = front + (pf & lf) + flip(pf & lf), back + (pb & lr) + flip(pb & lr)
    lf, lr = big(big(lf - ps0) - pf) + peg_f, big(big(lr - ps1) - pb) + peg_r
    # 座板：脚のまわりは細い目地。後ろは奥行の伸び縮みの分だけ空ける
    gf, gr = loft(leg(True, 1.5)[0]), Pos(0, -2., 0) * loft(leg(False, 2.5)[0])
    z = seat_top(b[1])                    # 後ろ脚も横から入るので、座の角を脚の前の線でまっすぐ落とす
    corner = Plane(origin=tuple(map(float, cr(z) - [0, BELLY[1] / 2 + 4.4, 0])), x_dir=(1, 0, 0), z_dir=tuple(map(float, unit(cr(z + 1) - cr(z - 1))))).location * Pos(50, 50, 0) * Box(100, 100, 90)
    for g in (gf, gr, corner):
        s = big(big(s - g) - flip(g))
    out = {"leg_front_r": big(lf), "leg_rear_r": big(lr), "rail_side_r": big(side), "arm_r": big(arm), "spline_r": key}
    out |= {n[:-1] + "l": flip(v) for n, v in list(out.items())}
    out |= {"rail_front": big(front), "rail_back": big(back), "seat": big(s), "crest": big(crest)}
    return {n: tile(v) for n, v in out.items()}
