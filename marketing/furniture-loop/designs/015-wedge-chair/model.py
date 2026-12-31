"""楔で締める食卓椅子。左右X、前後Y（前の足先が0、後ろが+）、床Z=0。形は左右対称。"""
import math

import numpy as np
from build123d import (Axis, Box, Edge, Face, Line, Plane, Polyline, Pos, RectangleRounded, Rot, Shape, SkipClean, Solid, Spline, Vector,
                       Wire, extrude, fillet, loft, make_face, mirror)
from nanocct import TopoDS
from nanocct.BRep import BRep_Tool
from nanocct.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakeSolid, BRepBuilderAPI_MakeWire, BRepBuilderAPI_Sewing
from nanocct.BRepMesh import BRepMesh_IncrementalMesh
from nanocct.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from nanocct.Geom import Geom_BSplineSurface
from nanocct.gp import gp_Pnt
from nanocct.NCollection import NCollection_Array1, NCollection_Array2
from nanocct.ShapeFix import ShapeFix_Face
from scipy.interpolate import CubicSpline, PchipInterpolator, make_interp_spline, splev, splprep

# --- 側板（正面から見た傾きと厚み） ---
HALF_IN = 216                                         # 座の高さ420での、内側の面までの半分
LEAN = ((0, 2.5), (420, 5), (720, 6.5))               # 内への傾き（高さ, 度）
THICK = ((0, 24), (40, 24.5), (120, 27.5), (245, 34), (298, 37), (425, 37), (520, 33), (590, 32.3), (670, 32.3), (720, 26))
ROUND, ROUND_THIN = 10.5, 9                           # 縁の丸み（内の面、外の面の薄くした所）
ROUND_BACK = ((545, 10.5), (600, 6), (672, 6), (700, 10.5))      # 背柱の内の面の丸み（高さ, 半径）。背のほぞ穴の口の壁を残すために、穴のまわりだけ小さくする
# --- 側板（横から見た線） ---
FRONT = ((4, 0), (17, 110), (28.5, 230), (36, 330), (39.5, 380))
REAR = ((397, 0), (389.5, 110), (386.5, 235), (391.5, 378), (404, 520), (429, 645), (435.5, 676))
APEX, APEX_Y = 295, 226                               # 分かれ目の頂点
ARCH_F, ARCH_R = (50, 2.2), (95, 3.05)                # 前と後ろの弧（始まる高さ、張り）。前は長く流し、後ろは短く下ろす
LEG_W = ((0, 28.5), (40, 29.5), (120, 37), (245, 50)) # 脚の幅（弧をかける前）
CREST = ((40.5, 396), (45, 418), (56, 434.5), (74, 442.5), (101, 446.5), (145, 449.5), (190, 453.5), (235, 460.5), (272, 470.5), (305, 488),
         (332, 516), (351, 552), (364, 592), (378.5, 645), (386.5, 670))     # 前の丸みから背柱の前の縁まで、1本の線
TIP = (414, 683.7, 22.3, 15)                          # 背柱の先の丸み（中心 y, z、半径、傾き）
# 外の面を縁へ向けて薄くする。(縁に残す厚み, 薄くし始める幅)。None は薄くしない
THIN_LEG, THIN_APEX, THIN_TOP, THIN_NOSE, THIN_COL, THIN_REAR = (20, 12), (30, 25), (29, 30), (32, 22), (22, 15), (29, 16)
# --- 座 ---
SEAT_REF, SEAT_TILT = 405.5, 2.83                     # 中央の上の面をy=0へ延ばした高さ、後ろへの傾き（度）
SEAT_T, SEAT_END, SEAT_RISE, SEAT_LIP = 23, (54, 51), 14, 18.5   # 中央と両端（前、後ろ）の厚み、両端の持ち上がり、縁の厚み
SEAT_Y = ((49, 380), (14, 384))                       # 前後の縁（両端、中央）
# --- 背（座と同じく、中央が下がり、両端が持ち上がる） ---
BACK_Z, BACK_TILT, BACK_BOW, BACK_T = 639, 12, 14, (21, 28.5)
BACK_END, BACK_DIP = 27, (10, 20)                      # 端の高さの半分、上の線と下の線が中央で下がる量
# --- 桁 ---
RAIL_Y, RAIL_Z, RAIL_H, RAIL_T, RAIL_SAG = 340.5, 306.9, (34, 52.3), (22, 31.5), 7
# --- 楔のほぞ。(名前, y, z, 幅, 傾き, 片側の開き, 溝の長さ, 溝の口, 楔の奥と外の面の厚み, 溝の奥の空き) ---
SEAT_TENON_Y, FIT = (101, 336), .1
SLOT_IN, SLOT_R, CORNER, PARALLEL, GLUE, SOFT = 15.2, 6, 6.4, 8, .05, 1.2   # GLUE は接着の層、SOFT は出た木口の角の丸み
HEIGHT = dict(seat_f=42, seat_b=44, rail=44, back=44)       # ほぞの高さ
PROUD = dict(seat_f=3, seat_b=3, rail=3, back=2)            # 面からの出


def seat_ref(y): return SEAT_REF - math.tan(math.radians(SEAT_TILT)) * y


def seat_end(y): return np.interp(y, SEAT_TENON_Y, SEAT_END)


def _pch(t): a = np.array(t, float); return PchipInterpolator(a[:, 0], a[:, 1], extrapolate=True)


_T = CubicSpline(np.linspace(-20, 740, 20), _pch(THICK)(np.clip(np.linspace(-20, 740, 20), 0, 720)))
_g = np.linspace(-30, 760, 791)
_c = -np.concatenate([[0], np.cumsum(np.tan(np.radians((np.interp(_g, *np.array(LEAN).T)[1:] + np.interp(_g, *np.array(LEAN).T)[:-1]) / 2)))])


def thick(z): return _T(z)
def xmid(z): return np.interp(z, _g, _c) - np.interp(420, _g, _c) + HALF_IN + thick(420) / 2
def xin(z): return xmid(z) - thick(z) / 2
def xout(z): return xmid(z) + thick(z) / 2
def front(z): return float(CubicSpline(*np.array(FRONT, float).T[::-1])(z))
def rear(z): return float(CubicSpline(*np.array(REAR, float).T[::-1])(z))


def back_y(): return (rear(BACK_Z) + float(np.interp(BACK_Z, [592, 645], [364, 378.5]))) / 2


JOINTS = [("seat_f", SEAT_TENON_Y[0], None, 48, SEAT_TILT, .4, 27, 16.8, (15.4, 17.6), 7),
          ("seat_b", SEAT_TENON_Y[1], None, 48, SEAT_TILT, .4, 27, 16.8, (15.4, 17.6), 7),
          ("rail", RAIL_Y, RAIL_Z, 24, 0, .4, 27, 16.8, (15.4, 17.6), 7),
          ("back", back_y(), BACK_Z, 20, BACK_TILT, .3, 22, 16.0, (15.3, 16.6), 6.5)]
JOINTS = [(n, y, seat_ref(y) + SEAT_RISE - seat_end(y) / 2 if z is None else z, *r) for n, y, z, *r in JOINTS]


# --- 線 ---
def arch():
    w = _pch(LEG_W)
    def branch(sg, z0, n):
        zz = np.r_[np.linspace(0, z0, 20)[:-1], z0 + (APEX - z0) * np.sin(np.linspace(0, np.pi / 2, 160))]
        e = np.array([float(front(z) + w(z) if sg < 0 else rear(z) - w(z)) for z in zz])
        return np.c_[APEX_Y + (e - APEX_Y) * (1 - np.clip((zz - z0) / (APEX - z0), 0, 1) ** n) ** .5, zz]
    return np.vstack([branch(-1, *ARCH_F), branch(1, *ARCH_R)[::-1][1:]])


def outer():
    """後ろの足先から背柱の先、前の丸み、前の足先まで"""
    tip = [(TIP[0] + TIP[2] * math.cos(a), TIP[1] + TIP[2] * math.sin(a)) for a in np.radians(np.linspace(0, 180, 11) - TIP[3])]
    p = [(rear(z), z) for z in np.linspace(0, 672, 36)] + tip + [*CREST[::-1]] + [(front(z), z) for z in np.linspace(370, 0, 19)]
    p = np.array(p, float)
    t, _ = splprep(p.T, s=.02 * len(p), k=3)
    return np.array(splev(np.linspace(0, 1, 3000), t)).T


def thin_out(p, most=14, least=4, turn=5):
    """曲がりのきつい所だけ細かく、点を選び直す"""
    d = np.diff(p, axis=0); l = np.hypot(*d.T); a = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    k = np.convolve(np.abs(np.gradient(a)) / np.maximum(l, 1e-6), np.ones(9) / 9, "same")
    c = np.r_[0, np.cumsum(np.clip(np.degrees(k) / turn, 1 / most, 1 / least) * l)]
    n = int(math.ceil(c[-1]))
    return np.stack([np.interp(np.linspace(0, c[-1], n + 1), c, p[:, i]) for i in (0, 1)], 1)


def outline(): return np.vstack([arch(), outer()])


# --- 立体の道具 ---
XZ = Plane(origin=(0, -40, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0))
YZ = lambda x: Plane(origin=(x, 0, 0), x_dir=(0, 1, 0), z_dir=(1, 0, 0))


def between(fa, fb):
    """左右の位置が fa(z) から fb(z) までの、前後に長い立体"""
    zs = np.linspace(-40, 740, 53)
    a, b = (Spline(*[Vector(float(f(z)), z) for z in zs]) for f in (fa, fb))
    return extrude(XZ * make_face([a, Line(a @ 1, b @ 1), b, Line(b @ 0, a @ 0)]), -540)


def rings_loft(rings):
    """断面の輪を順につないだ立体。輪の点の間隔は、全部の輪の平均に合わせる"""
    G = np.array(rings).transpose(1, 0, 2); close = np.concatenate([G, G[:1]])
    l = np.linalg.norm(np.diff(close, axis=0), axis=2); u = np.r_[0, np.cumsum((l / l.sum(0)).mean(1))]
    x = G[0, :, 0]; f = skin(G, u, 3, np.linspace(0, len(G), 5).round().astype(int), (x - x[0]) / (x[-1] - x[0]))
    ends = [Face(Wire([e for g in f for e in g.edges() if abs((e @ .5).X - k) < 1e-6 and abs((e @ 0).X - (e @ 1).X) < 1e-6])) for k in (x[0], x[-1])]
    return solid(f + [e if e.normal_at().X * e.center().X > 0 else -e for e in ends])


def solid(faces):
    sew = BRepBuilderAPI_Sewing(.05)
    for f in faces: sew.Add(f.wrapped)
    sew.Perform(); s = Solid(BRepBuilderAPI_MakeSolid(Shape.cast(sew.SewedShape()).shells()[0].wrapped).Solid())
    return s if s.volume > 0 else Solid(TopoDS.Solid(s.wrapped.Reversed()))


def even(q, n=56, sharp=2.2):
    """輪の点を、角の丸い所ほど細かく置き直す"""
    q = np.vstack([q, q[:1]]); d = np.diff(q, axis=0); l = np.hypot(*d.T); a = np.unwrap(np.arctan2(d[:, 1], d[:, 0]))
    w = l / l.sum() + sharp * np.abs(np.r_[a[1:] - a[:-1], 0]) / (2 * np.pi); w = np.convolve(np.r_[w[-4:], w, w[:4]], np.ones(9) / 9, "valid")
    c = np.r_[0, np.cumsum(w)]; t = np.linspace(0, c[-1], n + 1)[:-1]
    return np.stack([np.interp(t, c, q[:, i]) for i in (0, 1)], 1)


def prism(secs, w):
    """高さが途中から広がる角柱。上下の面は平らなまま、四隅を丸める"""
    up = [(x, h / 2) for x, h in secs]
    body = bar(up + [(x, -h) for x, h in up[::-1]], w)
    return body & extrude(YZ(secs[0][0]) * RectangleRounded(w, max(h for _, h in secs), CORNER), secs[-1][0] - secs[0][0])


def bar(poly, w): return extrude(Plane(origin=(0, w / 2, 0), x_dir=(1, 0, 0), z_dir=(0, -1, 0)) * make_face(Polyline(*poly, close=True)), w)
def put(j, s): return Pos(0, j[1], j[2]) * Rot(X=-j[4]) * s


def hole(j):
    n, y, z, w, tilt, op, sl, mouth, wt, gap = j; a, b = float(xin(z)), float(xout(z)); h = HEIGHT[n] + 2 * FIT
    k = 2 * (op - FIT) / (b - a - PARALLEL)
    return put(j, prism([(a - 12, h), (a + PARALLEL, h), (b + 6, h + k * (b + 6 - a - PARALLEL))], w + 2 * FIT))


def tenon(j, opened=1.0):
    """opened=0 は組む前、1 は楔を打って先が開いた後"""
    n, y, z, w, tilt, op, sl, mouth, wt, gap = j; a, b = float(xin(z)), float(xout(z)); r = b - sl; e = b + 5
    k = 2 * op * opened / sl; t = prism([(a - 2, HEIGHT[n]), (r, HEIGHT[n]), (e, HEIGHT[n] + (k - 2 * GLUE * opened / sl) * (e - r))], w)
    m = lambda x: (SLOT_IN + ((mouth - SLOT_IN) / sl + k) * (x - r)) / 2 + GLUE / 2 * opened
    c = bar([(r, -m(r)), (e + 5, -m(e + 5)), (e + 5, m(e + 5)), (r, m(r))], w + 20)
    return put(j, t - fillet(c.edges().filter_by(Axis.Y).group_by(Axis.X)[0], SLOT_R))


def wedge(j):
    n, y, z, w, tilt, op, sl, mouth, (t0, t1), gap = j; b = float(xout(z)); a = b - sl + gap; e = b + 9
    m = lambda x: (t0 + (t1 - t0) * (x - a) / (b - a)) / 2
    return put(j, bar([(a, -m(a)), (e, -m(e)), (e, m(e)), (a, m(a))], w))


# --- 部材 ---
def rim_thin(p, inner):
    """縁の各点で、外の面をどれだけ薄くするか。(残す厚み, 始める幅, 丸み) を、線に沿ってなめらかに変える"""
    out = []
    for y, z in p:
        T = float(thick(z)); full = (T, 12 if z < 300 else 20)
        if inner:
            leg = np.interp(z, [40, 62, 225, 262], [0, 1, 1, 0]); top = np.interp(z, [225, 262], [0, 1])
            a = [(full, 1 - leg - top), (THIN_LEG, leg), (THIN_APEX, top)]
        else:
            leg = np.interp(z, [40, 62, 240, 300], [0, 1, 1, 0]); col = np.interp(z, [445, 575 if y < 385 and z < 575 else 485, 588, 606], [0, 1, 1, 0]); end = np.interp(z, [588, 606], [0, 1])
            back_side = np.interp(y, [330, 380], [0, 1]) if z > 380 else float(y > 200)
            mid = max(0, 1 - leg - col - end - np.interp(z, [40, 62], [1, 0])); nose = np.interp(y, [70, 110], [1, 0]) * (1 - back_side)
            a = [(full, end + np.interp(z, [40, 62], [1, 0])), (THIN_LEG, leg), (THIN_COL, col), (THIN_REAR, mid * back_side), (THIN_NOSE, mid * (1 - back_side) * nose), (THIN_TOP, mid * (1 - back_side) * (1 - nose))]
        k = sum(w for _, w in a); te, s = (sum(v[i] * w for v, w in a) / k for i in (0, 1))
        out.append((min(te, T), s, np.interp(te, [22, 26], [ROUND_THIN, ROUND])))
    out = np.array(out); n = len(out); g = np.exp(-.5 * (np.arange(-4, 5) / 1.8) ** 2); g /= g.sum()
    return np.stack([np.convolve(np.pad(out[:, i], 4, "edge"), g, "valid") for i in range(3)], 1)


def ring():
    """側板の輪郭を、足先を床の下で丸くつないだ、ひと回りの点にする。それぞれの点の (残す厚み, 始める幅, 丸み) も返す"""
    p, q = thin_out(arch()), thin_out(outer()); a = np.radians(np.arange(180, 361, 20))
    def toe(m, n): c, r = (m + n) / 2, abs(m[0] - n[0]) / 2; return np.c_[c[0] - r * np.cos(a + np.pi), c[1] - 3 + r * np.sin(a)]
    r, f = toe(p[-1], q[0]), toe(q[-1], p[0]); bare = lambda t: np.array([(float(thick(0)), 12, ROUND)] * len(t))
    return np.vstack([p, r, q, f]), np.vstack([rim_thin(p, True), bare(r), rim_thin(q, False), bare(f)])


def skin(grid, u, deg, cuts, v=None):
    """点の格子を通る曲面。長い方向(u)はひと回りつながり、cuts で面を分ける"""
    n = len(grid); g = np.concatenate([grid, grid[:1]]); v = np.linspace(0, 1, g.shape[1]) if v is None else v
    k = 5; wrap = np.concatenate([g[-1 - k:-1], g, g[1:1 + k]]); uu = np.r_[u[-1 - k:-1] - u[-1], u, u[1:1 + k] + u[-1]]
    su = make_interp_spline(uu, wrap, 3); sv = make_interp_spline(v, np.moveaxis(su.c, 1, 0), deg); C = np.moveaxis(sv.c, 0, 1)
    P = NCollection_Array2[gp_Pnt](1, C.shape[0], 1, C.shape[1])
    for a in range(C.shape[0]):
        for b in range(C.shape[1]): P.SetValue(a + 1, b + 1, gp_Pnt(*map(float, C[a, b])))
    K, M = [], []
    for t in (su.t, sv.t):
        x, c = np.unique(t, return_counts=True); kk, mm = NCollection_Array1[float](1, len(x)), NCollection_Array1[int](1, len(x))
        for i, (a, b) in enumerate(zip(x, c)): kk.SetValue(i + 1, float(a)); mm.SetValue(i + 1, int(b))
        K.append(kk); M.append(mm)
    f = Geom_BSplineSurface(P, *K, *M, 3, deg)
    return [Face(BRepBuilderAPI_MakeFace(Geom_BSplineSurface(f), float(u[a]), float(u[b]), 0., 1., 1e-6).Face()) for a, b in zip(cuts, cuts[1:])]


def cap(face, faces):
    """内と外の平らな面。縁の面の端の線で囲む"""
    es = [min(f.edges(), key=lambda e: max(abs((e @ t).X - face((e @ t).Z)) + abs(e.length < 20) * 99 for t in (.1, .5, .9))) for f in faces]
    w = BRepBuilderAPI_MakeWire()
    for e in es: w.Add(e.wrapped)
    zs = np.linspace(-40, 740, 53); base = Edge.make_spline([Vector(float(face(z)), -60, float(z)) for z in zs])
    s = BRep_Tool.Surface_s(Face.extrude(base, Vector(0, 560, 0)).wrapped)
    fix = ShapeFix_Face(BRepBuilderAPI_MakeFace(s, w.Wire(), True).Face()); fix.Perform(); fix.FixOrientation(); return Face(fix.Face())


def side_r():
    p, rim = ring(); u = np.r_[0, np.cumsum(np.hypot(*np.diff(np.vstack([p, p[:1]]), axis=0).T))]
    t = CubicSpline(u, np.vstack([p, p[:1]]), bc_type="periodic")(u[:-1], 1); nrm = np.c_[-t[:, 1], t[:, 0]] / np.hypot(*t.T)[:, None]     # 材の側（線の左）
    A, B = [], []
    for (y, z), n, (te, s, R) in zip(p, nrm, rim):
        T = float(thick(np.clip(z, 0, 720))); s = s if te < T - .05 else R + .5; fall = lambda d: (T - te) * np.maximum(1 - d / s, 0) ** 1.6
        d = np.linspace(0, R, 2000); lift = fall(d) + np.sqrt(np.maximum(R * R - (R - d) ** 2, 0)); m, hc = d[np.argmax(lift)], lift.max()      # 傾いた面に、半径Rの丸みが接する位置
        at = lambda dd, x: np.stack([x, y + n[0] * dd, z + n[1] * dd], -1)
        x = np.r_[R * (1 - np.cos(np.linspace(0, np.pi / 2, 200))), np.linspace(R, s, 60)[1:]]
        h = np.where(x <= m, hc - np.sqrt(np.maximum(R * R - (R - np.minimum(x, R)) ** 2, 0)), fall(x))
        L = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(h)))]; i = np.linspace(0, L[-1], 21); x, h = np.interp(i, L, x), np.interp(i, L, h); h[-1] = 0; x[0] = 0
        B.append(at(x, np.array([float(xout(c)) for c in z + n[1] * x]) - h))
        g = np.linspace(0, np.pi / 2, 9); q = float(_pch(ROUND_BACK)(np.clip(z, 545, 700))); x, h = q * (1 - np.cos(g)), q * (1 - np.sin(g)); A.append(at(x, np.array([float(xin(c)) for c in z + n[1] * x]) + h))
    A, B = np.array(A), np.array(B); C = np.stack([A[:, 0], B[:, 0]], 1); cuts = np.linspace(0, len(p), 13).round().astype(int)
    a, b, c = skin(A, u, 3, cuts), skin(B, u, 3, cuts), skin(C, u, 1, cuts)
    body = solid(a + b + c + [cap(xin, a), cap(xout, b)])
    with SkipClean():                                      # 面をまとめ直すと、ひと回りの曲面が壊れる
        for c in [Pos(240, 200, -50) * Box(200, 600, 100)] + [hole(j) for j in JOINTS]: body = (body - c).solids()[0]
    return body


def mesh(s, fine=.02, angle=.06):
    """描画用の細かい網を先に作っておく。外形を測ると網が消えて粗く作り直されるので、外形は先に測って覚えさせる。
    粗い網のままだと、座の前の縁などが、割れや削り残しのように荒れて見える"""
    box = s.bounding_box(); s.bounding_box = lambda *a, **k: box
    BRepMesh_IncrementalMesh(s.wrapped, fine, False, angle, True); return s


US = np.linspace(-1.025, 1.025, 30)                     # 断面を置く位置。側板の内の面が±1で、少し外まで作ってから切る


def seat_body():
    rings = []; tan = math.tan(math.radians(SEAT_TILT))
    for u in US:
        a = abs(u); e = (1 - a * a) ** 1.0; T = lambda y: SEAT_T + (seat_end(y) - SEAT_T) * a ** 5
        y0, y1 = (SEAT_Y[0][i] + (SEAT_Y[1][i] - SEAT_Y[0][i]) * e for i in (0, 1))
        lf, lr = (SEAT_LIP + (T(y) - SEAT_LIP) * min(a, 1) ** k for y, k in ((y0, 6), (y1, 5)))                          # 前後の縁の厚み。端では、丸い小口へふくらむ
        cf, cr = 6 + 15 * a ** 5, 6 + 3 * a ** 4; f, r = 80 - 34 * a ** 4, 70 - 36 * a ** 4                     # 縁の丸みと、裏を削る幅（前、後ろ）
        near = lambda n: (1 - np.cos(np.pi * np.linspace(0, 1, n))) / 2                    # 両端ほど細かい間隔
        top = near(19) * (y1 - y0 - cf - cr) + y0 + cf
        g = np.linspace(0, 1, 9)
        bot = np.r_[y0 + cf + g * (f - cf), (y0 + f + near(13) * (y1 - r - y0 - f))[1:-1], (y1 - cr - g * (r - cr))[::-1]]
        zt = lambda y: seat_ref(y) + SEAT_RISE * a ** 3.2 - 3.5 * np.clip(1 - (y - y0) / 60, 0, 1) ** 2 * (1 - .5 * a)
        smooth = lambda d, w, c: (1 - np.cos(np.pi * np.clip((d - c) / (w - c), 0, 1))) / 2
        zb = lambda y: zt(y) - T(y) + (T(y) - lf) * (1 - smooth(y - y0, f, cf)) + (T(y) - lr) * (1 - smooth(y1 - y, r, cr))
        th = np.radians([-68, -45, -22, 0, 22, 45, 68])
        def cap(y, sg, c):
            m, h = (zt(y) + zb(y)) / 2, (zt(y) - zb(y)) / 2
            return np.c_[y + sg * c * np.cos(th) ** (.8 + .1 * a), m + h * np.sin(th)]
        q = np.vstack([np.c_[bot, zb(bot)], cap(y1 - cr, 1, cr), np.c_[top, zt(top)][::-1], cap(y0 + cf, -1, cf)[::-1]])
        rings.append(np.c_[np.full(len(q), u * (HALF_IN + 3)), q])
    return rings_loft(rings)


def loop(ha, hb, p, n=160):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False); C, S = np.cos(t), np.sin(t)
    return np.sign(C) * abs(C) ** p * ha, np.sign(S) * abs(S) ** p * hb


def back_body():
    rings = []; t = math.radians(BACK_TILT); half = float(xin(BACK_Z))
    for u in US:
        a = abs(u); e = (1 - a * a); lo = -BACK_END - BACK_DIP[1] * np.sign(e) * abs(e) ** 1.6; hi = BACK_END - BACK_DIP[0] * (1 - a ** 3.2)
        T = BACK_T[0] + (BACK_T[1] - BACK_T[0]) * a ** 3; c, h = loop(1, (hi - lo) / 2, .62 - .36 * a ** 4)          # 端は、ほぞのまわりに肩が残るように角を張らせる
        c = c * T / 2 * (1 - .16 * e * h / ((hi - lo) / 2)); h = h + (hi + lo) / 2          # 上の縁ほど薄く
        q = even(np.c_[c, h], 48)
        y = back_y() + BACK_BOW * e + q[:, 0] * math.cos(t) + q[:, 1] * math.sin(t)
        rings.append(np.c_[np.full(48, u * (half + 3)), y, BACK_Z - q[:, 0] * math.sin(t) + q[:, 1] * math.cos(t)])
    return rings_loft(rings)


def rail_body():
    rings = []; half = float(xin(RAIL_Z))
    for u in US:
        a = abs(u); h = RAIL_H[0] + (RAIL_H[1] - RAIL_H[0]) * a ** 3; T = RAIL_T[0] + (RAIL_T[1] - RAIL_T[0]) * a ** 3
        q = even(np.stack(loop(T / 2, h / 2, .5 - .22 * a ** 4), 1), 48)
        rings.append(np.c_[np.full(48, u * (half + 3)), RAIL_Y + q[:, 0], RAIL_Z - RAIL_SAG * (1 - a * a) + q[:, 1]])
    return rings_loft(rings)


def soften(s, j):
    """出た木口のまわりの角を丸める"""
    y, z = j[1], j[2]; f = [q for q in s.faces() if abs(q.center().Y - y) < 40 and abs(q.center().Z - z) < 40 and abs(q.normal_at().X) > .9]
    x = max(q.center().X for q in f); e = [e for q in f if q.center().X > x - .6 for e in q.edges()]
    return fillet(e, SOFT)


def crosspiece(body, names, opened=1.0):
    """左右の側板の間で切り、両端にほぞを付ける"""
    with SkipClean():
        out = body & between(lambda z: -xin(z) + GLUE, lambda z: xin(z) - GLUE)
        for j in JOINTS:
            if j[0] in names:
                t = tenon(j, opened) & between(lambda z: 0 * z, lambda z: xout(z) + PROUD[j[0]])
                t = soften(t.solids()[0], j); out = out + t + mirror(t, about=Plane.YZ)
    return out.solids()[0]


def parts():
    r = side_r(); out = {"side_r": r, "side_l": mirror(r, about=Plane.YZ)}
    out["seat"] = crosspiece(seat_body(), ("seat_f", "seat_b")); out["back"] = crosspiece(back_body(), ("back",)); out["rail"] = crosspiece(rail_body(), ("rail",))
    for j in JOINTS:
        w = soften((wedge(j) & between(lambda z: 0 * z, lambda z: xout(z) + PROUD[j[0]])).solids()[0], j)
        out[f"wedge_{j[0]}_r"] = w; out[f"wedge_{j[0]}_l"] = mirror(w, about=Plane.YZ)
    for s in out.values(): mesh(s)
    return out
