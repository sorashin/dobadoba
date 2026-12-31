import math

import numpy as np
from build123d import Compound, Edge, Face, Plane, Solid, Vector, Wire, mirror
from nanocct import TopoDS
from nanocct.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from nanocct.ShapeUpgrade import ShapeUpgrade_ShapeDivideArea
from scipy.interpolate import CubicSpline, PchipInterpolator
from scipy.optimize import fsolve

# --- 変えどころ（左右X、奥行Y、床Z=0。形は左右も前後も対称） ---
SEAT_Z, DISH, SEAT_T = 410, 20, 26                    # 座の中央の高さ、くぼみ、中央の厚み（座の裏は水平）
WIDTH, FOOT_X, FOOT_Y, DEPTH = 440, 510, 370, 340     # 座の幅、足先の外側（左右、前後）、座の奥行
R_OUT, RAMP, FLARE = 50, 16, 5                        # 肩の外の半径、曲がりの立ち上がりの長さ、脚の反り（度）
FILL = 30                                             # 肩の内側の角の丸みの大きさ（最小半径は約19）
LEG_T = ((322, 40.3), (255, 36.4), (100, 28.6), (0, 24))      # 脚の厚み（高さ, 厚み）。肩の44から途切れず細くする
SHOULDER_T = 44
EDGE, EDGE30, CROWN = 18, 22, 3                       # 座の前後の縁の厚み、縁から30内側の厚み、縁の上の下がり
THIN = (65, 88)                                       # 縁を薄くする範囲（中央からの左右）、元の厚みへ戻す長さ
WAIST, WAIST_Z, KEEP_Z, TOE_OUT = 280, 220, 376, .25  # くびれの幅と高さ、幅340を守る下端、足先の開き
CROTCH, ROOT, W100, TOE, ARCH = 253, 86, 51, 34, .5   # 二股の頂点、付け根・高さ100・足先の幅、弧の張り
SOFT, SOFT_IN = 7, 10                                 # 前後の縁の丸み、二股の内の縁の丸み
BOARD = 54                                            # 板の仕上げ厚み
SLOPE, SLOPE_W = 5, 14                                # 肩と脚の前後の縁を、外と内から斜めに落とす量（厚み44の所）と幅
FOOT_R = 4                                            # 足先の底の角の丸み
TENON, TENON_Y, TENON_IN = (15, 63, 25), (-120, -40, 40, 120), 17      # 肩のほぞ（厚み、幅、片側の深さ）、位置、内側の角から
TENON_R = 6.4                                         # 肩のほぞの四隅の丸み（直径12.7の刃物で彫れる大きさ）
RAIL, RAIL_Z, RAIL_TENON = (26, 45), 325, (15, 30, 28)                 # 桁の端の断面と中心の高さ、ほぞ（厚み、高さ、深さ）
RAIL_TENON_Z, GROOVE = 322, 60                        # 桁のほぞの中心の高さ（桁の端の中心より低くして、溝の上に肉を残す）、送りほぞを引っ込める溝の長さ
RAIL_SAG, RAIL_R = (10, 5), 8                         # 桁の上と下の線が中央で下がる量（座のくぼみと同じ向き）、角の丸み
DS = .25


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)


# --- 正面から見た線 ---
def outer():
    """床から肩、座の中央までの外の線。曲がりの強さを連続して変え、積分して作る"""
    s, rad = np.arange(0, 760, DS), np.radians

    def run(v):
        a, s0, lean = v
        top, foot = rad(-lean - FLARE / 2), rad(-lean + FLARE / 2)
        dish = a * 1e-3 * (1 - smooth((s - s0 + 70) / 70)) * (.55 + .45 * smooth(s / 110))
        e = s0 + (dish.sum() * DS - top) * R_OUT + RAMP
        turn = -smooth((s - s0) / RAMP) * (1 - smooth((s - e + RAMP) / RAMP)) / R_OUT
        leg = (foot - top) / 330 * smooth((s - e) / 60) * (1 - smooth((s - e - 330) / 40))
        t = np.cumsum(dish + turn + leg) * DS
        return np.cumsum(np.cos(t)) * DS, SEAT_Z + np.cumsum(np.sin(t)) * DS, t, e

    def miss(v):
        x, z, t, e = run(v)
        i = np.argmax(z)
        return z.max() - SEAT_Z - DISH, x[np.searchsorted(-z[i:], 0) + i] - FOOT_X / 2, x[s < e].max() - WIDTH / 2

    v = fsolve(miss, [1., WIDTH / 2 - 60, 84])
    x, z, t, e = run(v)
    i = np.argmax(z)
    n = np.searchsorted(-z[i:], 25) + i
    return x[:n], z[:n], t[:n], s[:n], e


OX, OZ, OT, OS, S_END = outer()
UNDER = SEAT_Z - SEAT_T


def inside():
    """内側の線。水平な座の裏と、脚の内側を、1つの丸みでつなぐ。もどり値は線と、丸める前の角"""
    m = OS > S_END
    at = lambda h: float(np.interp(-h, -OZ[m], OS[m]))
    t = PchipInterpolator([S_END - 1, *[at(h) for h, _ in LEG_T], OS[-1] + 1],
                          [SHOULDER_T, *[v for _, v in LEG_T], LEG_T[-1][1]])(OS[m])
    b = np.column_stack([OX[m] + np.sin(OT[m]) * t, OZ[m] - np.cos(OT[m]) * t])
    b = b[b[:, 1] < 360]
    d = (b[0] - b[40]) / np.linalg.norm(b[0] - b[40])
    k = b[0] + d * (UNDER - b[0][1]) / d[1]
    w = np.linspace(0, 1, 200)[:, None]
    ctrl = [k + np.array([-f * FILL, 0]) for f in (1, .62, .24)] + [k - d * f * FILL for f in (.24, .62, 1)]
    arc = sum(math.comb(5, n) * (1 - w) ** (5 - n) * w ** n * p for n, p in enumerate(ctrl))
    b = b[b[:, 1] < arc[-1][1] - .05]
    join = arc[-1] + np.linspace(0, 1, 40)[1:-1, None] * (b[0] - arc[-1])
    flat = np.arange(0, arc[0][0], .25)
    return np.vstack([np.column_stack([flat, np.full(len(flat), UNDER)]), arc, join, b]), k


IN, CORNER = inside()


def boards():
    """座板と脚板の置き方。どちらも BOARD の厚みに収まり、余りがいちばん大きい傾きを選ぶ"""
    a = np.vstack([np.column_stack([OX, OZ]), IN])
    a = a[a[:, 1] > -.5]
    top, best = SEAT_Z + DISH + .5, None
    for q in np.radians(np.arange(3, 10, .1)):
        m, down = np.array([math.cos(q), math.sin(q)]), np.array([math.sin(q), -math.cos(q)])
        b = np.array([-1, 0]) + down
        b /= np.linalg.norm(b)
        n = np.array([-b[1], b[0]]) * np.sign(np.array([-b[1], b[0]]) @ down)
        for off in np.arange(0, 4, .1) + (a[a[:, 1] < 372] @ m).max():
            c = np.array([(off - top * math.sin(q)) / math.cos(q), top])
            leg = (a - c) @ n > 0
            if off - (a[leg] @ m).max() < .3: continue
            need = max(top - a[~leg][:, 1].min(), off - (a[leg] @ m).min())
            if best is None or need < best[0]: best = need, c, b, n, m, down
    return best


NEED, CUT, INTO, NORMAL, FACE, DOWN = boards()        # 要る厚み、外の角、境の線の向き、境に直角の向き、脚板の外向き、脚の木目


# --- 横から見た線 ---
_side = CubicSpline([0, WAIST_Z, KEEP_Z], [FOOT_Y / 2, WAIST / 2, DEPTH / 2], bc_type=((1, -TOE_OUT), (1, 0.)))
side = lambda z: np.where(np.asarray(z) > KEEP_Z, DEPTH / 2, _side(np.clip(z, -20, KEEP_Z)))


def arch():
    """二股の内の縁。片方の足先から頂点を通り、もう片方まで続く1本の線（奥行, 高さ）"""
    p = np.array([(FOOT_Y / 2 - TOE, 0), (float(side(100)) - W100, 100), (float(side(225)) - ROOT, 225)])
    a = np.vstack([p, [(0, CROTCH)], p[::-1] * [-1, 1]])
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(a, axis=0), axis=1) ** ARCH)]
    return CubicSpline(d, a, bc_type="natural"), d


# --- 立体 ---
def spline(p, closed=False):
    return Edge.make_spline([Vector(*map(float, v)) for v in p], periodic=closed)


def through(wires):
    b = BRepOffsetAPI_ThruSections(True, False)
    b.CheckCompatibility(False)
    for w in wires: b.AddWire(w.wrapped)
    b.Build()
    s = Solid(TopoDS.Solid(b.Shape()))
    return s if s.volume > 0 else Solid(TopoDS.Solid(b.Shape().Reversed()))


big = lambda s: s.solids().sort_by(lambda v: v.volume)[-1]


def thin(line, step):
    """曲がりの強い所を細かく、まっすぐな所を粗く取り直す"""
    d = np.diff(line, axis=0)
    l = np.linalg.norm(d, axis=1)
    keep = l > 1e-6
    line, d, l = np.vstack([line[:1], line[1:][keep]]), d[keep], l[keep]
    a = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    m = np.r_[0, np.cumsum(l / step + abs(np.diff(np.r_[a[0], a])) * 8)]
    t = np.linspace(0, m[-1], int(m[-1]) + 2)
    return np.column_stack([np.interp(t, m, line[:, k]) for k in (0, 1)])


def ribbon():
    """脚・座・脚と続く帯。前後の位置ごとの断面をつなぐ。座の前後の縁は裏から薄くし、肩と脚の縁は外と内から斜めに落とす"""
    top, low = thin(np.column_stack([OX, OZ]), 13), thin(IN, 13)
    both = lambda p: np.vstack([p[::-1] * [-1, 1], p[1:]])
    top, low = both(np.vstack([[0, SEAT_Z], top[1:]])), both(low)
    mask = lambda x: 1 - smooth((abs(x) - THIN[0]) / THIN[1])
    lift = PchipInterpolator([0, 30, 80, 200], [SEAT_T - EDGE - CROWN, SEAT_T - EDGE30 - .21 * CROWN, 0, 0])
    thick = lambda p: np.interp(np.minimum(p[:, 1], 360), [h for h, _ in LEG_T][::-1] + [360], [t for _, t in LEG_T][::-1] + [SHOULDER_T])

    def slope(p, y, sign):
        """縁から SLOPE_W の範囲だけ、線に直角に内へ寄せる。縁の外へは、ゆるく延ばす"""
        d = np.gradient(p, axis=0)
        d /= np.linalg.norm(d, axis=1)[:, None]
        m = side(p[:, 1]) - abs(y)
        c = np.where(m > 0, np.clip(1 - m / SLOPE_W, 0, 1) ** 2, 1 + 20 / SLOPE_W * (1 - np.exp(np.minimum(m, 0) / 10)))
        seat = mask(p[:, 0]) * (p[:, 1] > 340)
        return p + np.column_stack([d[:, 1], -d[:, 0]]) * (sign * SLOPE * thick(p) / SHOULDER_T * c * (1 - seat))[:, None]

    ys = np.r_[0, 30, 60, 85, 100, np.arange(110, 191, 5)]
    wires = []
    for y in np.r_[-ys[:0:-1], ys]:
        m = DEPTH / 2 - abs(y)                         # 縁からの距離。外側（負）は同じ傾きで延ばし、縁で面を折らない
        up = float(lift(max(m, 0))) + min(m, 0) * float(lift(0, 1))
        seat = lambda p: mask(p[:, 0]) * (p[:, 1] > 340)
        a, b = slope(top, y, 1), slope(low, y, -1)
        a = np.column_stack([a[:, 0], np.full(len(top), y), a[:, 1] - CROWN * smooth((45 - max(m, 0)) / 45) * seat(top)])
        b = np.column_stack([b[:, 0], np.full(len(low), y), b[:, 1] + up * seat(low)])[::-1]
        e = [spline(a), Edge.make_line(Vector(*a[-1]), Vector(*b[0])), spline(b), Edge.make_line(Vector(*b[-1]), Vector(*a[0]))]
        wires.append(Wire(e))
    return through(wires)


def silhouette():
    """横から見た輪郭を左右へ押し出した形"""
    z = np.r_[np.linspace(-14, KEEP_Z, 40), np.arange(KEEP_Z + 10, 461, 10)]
    r = np.column_stack([np.full(len(z), -300.), side(z), z])
    l = r * [1, -1, 1]
    line = lambda a, b: Edge.make_line(Vector(*map(float, a)), Vector(*map(float, b)))
    f, d = arch()
    q = np.linspace(0, d[-1], 45)
    w = f(q)
    slope = f(0, 1) / f(0, 1)[1]
    w = np.vstack([w[0] - slope * 14, w, (w[0] - slope * 14) * [-1, 1]])
    w = np.column_stack([np.full(len(w), -300.), w])
    return Solid.extrude(Face(Wire([spline(r), line(r[-1], l[-1]), spline(l[::-1]), line(l[0], w[-1]), spline(w[::-1]), line(w[0], r[0])])), Vector(600, 0, 0))


def body():
    s = big(ribbon() & silhouette())
    # 二股の内の縁を先に、次に脚・座・脚と続く前後の縁を丸める
    s = big(s.fillet(SOFT_IN, [e for e in s.edges() if 0 < e.bounding_box().max.Z < CROTCH + 5]))
    s = big(s.fillet(SOFT, [e for e in s.edges() if e.length > 1000]))
    s = big(s - Solid.make_box(1200, 1200, 100, Plane((-600, -600, -100))))
    return big(s.fillet(FOOT_R, [e for e in s.edges() if e.bounding_box().max.Z < .01]))


def block(c, u, v, w, size, r):
    """中心 c、向き u・v・w、大きさ size の直方体。u に平行な角を r で丸める（刃物の太さに合わせたほぞとほぞ穴）"""
    o = np.asarray(c, float) - sum(np.asarray(a, float) * l / 2 for a, l in zip((u, v, w), size))
    b = Solid.make_box(*size, Plane(origin=Vector(*o), x_dir=Vector(*u), z_dir=Vector(*w)))
    d = Vector(*u)
    return b.fillet(r, [e for e in b.edges() if abs(e.tangent_at(.5).dot(d)) > .99])


def rail(half):
    """桁。上下の線とも、座のくぼみと同じ向きに反る。中央が細く、両端で元の高さへ広がる。角は丸い"""
    w, h = RAIL[0] / 2, RAIL[1] / 2
    line = lambda p, q: Edge.make_line(Vector(*map(float, p)), Vector(*map(float, q)))
    x = np.linspace(-half, half, 41)
    sag = 1 - (x / 180) ** 2
    top, low = (np.column_stack([x, np.full(41, -w), RAIL_Z + k * h - d * sag]) for k, d in zip((1, -1), RAIL_SAG))
    s = Solid.extrude(Face(Wire([spline(low), line(low[-1], top[-1]), spline(top[::-1]), line(top[0], low[0])])), Vector(0, 2 * w, 0))
    return big(s.fillet(RAIL_R, [e for e in s.edges() if e.bounding_box().size.X > half]))


def meshed(s, t=.1):
    """三角形から測った体積。大きな曲面のままだと、もとの体積の計算が合わないことがある"""
    v, f = s.tessellate(t)
    v, f = np.array([tuple(p) for p in v]), np.array(f)
    return abs(np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum()) / 6


def tile(s, areas):
    """形は変えずに、大きな曲面を小さな面に分ける。体積の計算が正しくなり、画像用の三角形もそろう"""
    ref = meshed(s)
    for area in areas:
        d = ShapeUpgrade_ShapeDivideArea(s.wrapped)
        d.SetMaxArea(area)
        d.Perform()
        t = Compound.cast(d.Result()).solids()[0].fix()
        if t.is_valid and abs(t.volume / ref - 1) < 2e-3 and abs(meshed(t) / ref - 1) < 2e-3: return t
    return s


def pieces():
    """部材と、組み立ての確認に使う寸法"""
    flip = lambda s: mirror(s, about=Plane.YZ)
    d3 = lambda v: np.array([v[0], 0, v[1]])
    s = body()
    # 境の面。外の角 CUT を通り、内側の角へ向かう
    p = [CUT - INTO * 60, CUT + INTO * 420, CUT + INTO * 420 + NORMAL * 700, CUT - INTO * 60 + NORMAL * 700]
    half = Solid.extrude(Face(Wire.make_polygon([Vector(float(a), -300, float(b)) for a, b in p], close=True)), Vector(0, 600, 0))
    leg = big(s & half)
    seat = big(big(s - half) - flip(half))
    mid = CUT + INTO * ((CORNER - CUT) @ INTO - TENON_IN)
    out = {}
    for i, y in enumerate(TENON_Y):
        t = block((mid[0], y, mid[1]), d3(NORMAL), (0, 1, 0), np.cross(d3(NORMAL), (0, 1, 0)), (2 * TENON[2], TENON[1], TENON[0]), TENON_R)
        seat, leg = big(big(seat - t) - flip(t)), big(leg - t)
        out |= {f"tenon_r{i + 1}": t, f"tenon_l{i + 1}": flip(t)}
    face = float(np.interp(-RAIL_Z, -IN[:, 1], IN[:, 0]))
    r = rail(face + 12)
    r = big(big(r - leg) - flip(leg))
    w, h, d = RAIL_TENON
    tenon = big(block((face, 0, RAIL_TENON_Z), (1, 0, 0), (0, 1, 0), (0, 0, 1), (2 * d, w, h), 1) & leg)      # 脚に入る所
    leg = big(leg - tenon)
    # 桁の右の端の、下に開いた溝。脚の側の d に送りほぞの段（桁の下面まで届く）、残りに埋め木が入る
    slot = lambda a, b: Solid.make_box(b - a, w, 100, Plane((a, -w / 2, RAIL_TENON_Z + h / 2 - 100)))
    key = big(big(r & slot(face - d, face + 12)) + tenon)
    plug = big(r & slot(face - GROOVE, face - d))
    r = big(big(r - slot(face - GROOVE, face + 12)) + flip(tenon))
    return {"seat": seat, "leg_r": leg, "leg_l": flip(leg), "rail": r, "rail_key": key, "rail_plug": plug} | out


def parts(raw=False):
    """部材名 -> 立体。単位mm、床がZ=0。桁の右の溝は、送りほぞと埋め木を入れた後の形"""
    p = pieces()
    if raw: return p
    cut = {"seat": (400, 460, 900), "leg_r": (300, 600, 1500), "rail": (60, 300, 1500)}
    p |= {n: tile(p[n], a) for n, a in cut.items()}
    return p | {"leg_l": mirror(p["leg_r"], about=Plane.YZ)}
