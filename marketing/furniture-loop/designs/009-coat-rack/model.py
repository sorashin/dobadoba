import math

import numpy as np
from build123d import Axis, Box, Compound, Cylinder, Edge, Face, Plane, Pos, Solid, Vector, Wire
from nanocct import TopoDS
from nanocct.BRepOffsetAPI import BRepOffsetAPI_ThruSections
from nanocct.ShapeUpgrade import ShapeUpgrade_ShapeDivideArea
from scipy.interpolate import PchipInterpolator
from scipy.optimize import least_squares

# --- 変えどころ ---
W, Z_HIGH, Z_LOW = 1300, 1395, 1175  # 足先の間隔、高い水平部と低い水平部の線の高さ
SLOPE = 41                           # 坂のいちばん急な所の角度
SHOULDER = (215, 215)                # 肩が曲がり切るまでの線の長さ（左、右）
KICK, SWELL, CROWN = 6, 2, 2         # 正面で見た足先の開き、肩の下の張り出し、水平部の弓なり（度）
RATIO = .62                          # 水平部のうち、高い側の割合
FORWARD = 42                         # 足先が前へ出る量
H = dict(foot=28, knee=41, shoulder=64, bar=47, slope=68)   # 正面で見た太さ
Y = dict(foot=15, knee=19, shoulder=28, bar=15.5, slope=18.5)   # 奥行の半分
EGG = .22                            # 断面の、外の線の側を細くする度合い
INWARD = .25                         # 太くなる分を内側へ寄せる割合
GRAIN = 18                           # 竿の木目の傾き（右下がり）
TONGUE, LAP, SEAM = 12, 140, (68, 72)  # 舌の厚みの半分と長さ、継ぎ目の位置（鉛直から何度曲がった所か。左、右）
SCARF = 130                          # 腕の根元が、舌の先より下で脚の背に重なる長さ
WALL, BEND, STEM = 250, 275, -20     # 竿の中心から壁まで、腕の曲がりの長さ、曲がる前の長さ
ARM = ((48, 42), (38, 44), (56, 72)) # 腕の太さ（左右、曲がりの面の中）：根元、中ほど、壁に当たる所
PEG = (8, 10, (62, 112))             # 木だぼの半径、前の頬への深さ、継ぎ目からの位置
NOTCH = (5, 70, 4, 4)                 # 坂の上の浅いくぼみ：数、間隔、幅の目安、深さ


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * t * (t * (6 * t - 15) + 10)


def ease(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def line(n=6001):
    """左の足先から右の足先までの1本の線。向きの角度を、ゆるやかな段の足し算で決めるので、曲がり方が途切れない"""
    a, b = SHOULDER
    def draw(v):
        left, right, s, flat = v
        f = (flat * RATIO, flat * (1 - RATIO))
        k = np.cumsum([0, left, a, f[0], s, s, f[1], b, right])
        turn = [(0, left * .9, KICK + SWELL), (k[1], a, CROWN - 90 - SWELL), (k[2], f[0], -CROWN), (k[3], s, -SLOPE), (k[4], s, SLOPE + CROWN),
                (k[5], f[1], -CROWN), (k[6], b, -90 - SWELL), (k[7] + right * .1, right * .9, KICK + SWELL)]
        q = np.linspace(0, k[-1], n)
        th = np.radians(90 - KICK + sum(d * ease((q - o) / l) for o, l, d in turn))
        step = lambda g: np.concatenate([[0], np.cumsum((g[1:] + g[:-1]) / 2 * np.diff(q))])
        return q, step(np.cos(th)) - W / 2, step(np.sin(th)), th, k
    def miss(v):
        q, x, z, th, k = draw(v)
        return x[-1] - W / 2, z[-1], np.interp((k[2] + k[3]) / 2, q, z) - Z_HIGH, np.interp((k[5] + k[6]) / 2, q, z) - Z_LOW
    return draw(least_squares(miss, [Z_HIGH - 150, Z_LOW - 150, 400, 200], x_scale=100).x)


Q, X, Z, TH, K = line()
turn = lambda s: float(np.interp(s, Q, TH))


def flow(pts, soft=70):
    """太さの変化。通る点を決めて、角が残らないようにならす"""
    p = np.array(pts, float)
    v = PchipInterpolator(p[:, 0], p[:, 1])(np.clip(np.arange(-3 * soft, Q[-1] + 3 * soft + 1), p[0, 0], p[-1, 0]))
    g = np.exp(-np.linspace(-3, 3, 6 * soft + 1) ** 2 / 2)
    v = np.convolve(v, g / g.sum(), "valid")
    return lambda s: float(np.interp(s, np.arange(len(v)), v))


SH = (K[1] + SHOULDER[0] * .4, K[7] - SHOULDER[1] * .4)
BAR = ((K[2] + K[3]) / 2, (K[5] + K[6]) / 2)


def sizes(d, wide):
    knee = ((K[1] * .5, d["knee"]), ((K[7] + K[8]) / 2, d["knee"]))
    return [(0, d["foot"]), knee[0], (SH[0] - 45 - wide, d["shoulder"]), (SH[0] + 15 - wide, d["shoulder"]), (BAR[0] - 40 - wide, d["bar"]), (BAR[0] + 40, d["bar"]),
            (K[4], d["slope"]), (BAR[1] - 30, d["bar"]), (BAR[1] + 20 + wide, d["bar"]), (SH[1] - 15 + wide, d["shoulder"]), (SH[1] + 45 + wide, d["shoulder"]),
            knee[1], (K[8], d["foot"])]


height, depth = flow(sizes(H, 0), 55), flow(sizes(Y, 30), 45)


def lean(s):
    """足先が前へ出る線"""
    k = 1 - s / K[1] if s < K[1] else (s - K[7]) / (K[8] - K[7]) if s > K[7] else 0
    return -FORWARD * float(np.clip(k, 0, 1.1)) ** 2.2


def at(s):
    """断面の中心。太くなる分を内側へ多めに振り、外の線を素直に通す"""
    return np.array([np.interp(s, Q, X), lean(s), np.interp(s, Q, Z)]) - frame(s) * (height(s) - H["bar"]) * INWARD


def loop(pts):
    """閉じた輪。どの断面も同じ刻みにそろえる"""
    return Wire([Edge.make_spline([Vector(*p) for p in pts], periodic=True, parameters=np.linspace(0, 1, len(pts) + 1).tolist())])


def loft(wires):
    b = BRepOffsetAPI_ThruSections(True, False)
    b.CheckCompatibility(False)
    for w in wires:
        b.AddWire(w.wrapped)
    b.Build()
    return Solid(TopoDS.Solid(b.Shape()))


def even(p, n=44):
    """輪郭の点を等間隔に取り直し、角を小さな丸みにする"""
    q = np.vstack([p, p[:1]])
    l = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(q, axis=0), axis=1))])
    t = np.linspace(0, l[-1], n + 1)[:-1]
    return np.stack([np.interp(t, l, q[:, k]) for k in range(q.shape[1])], 1)


A = np.linspace(0, 2 * math.pi, 2881)[:-1] + .9       # 輪の始まりを、舌の先を丸く削る所から外す
sup = lambda v, e: np.sign(v) * np.abs(v) ** e
def oval(egg=0):
    return np.stack([sup(np.cos(A), .84), sup(np.sin(A), .8) * (1 - egg * np.cos(A))], 1)      # 太さ方向、奥行方向


def frame(s):
    th = turn(s)
    return np.array([-math.sin(th), 0, math.cos(th)])


def ring(s):
    n = frame(s)
    if s < 0 or s > K[8]:                          # 床の下へ、まっすぐ延ばす
        e = 0 if s < 0 else K[8]
        c = at(e) + (s - e) * (at(e + .5) - at(e - .5))
    else:
        c = at(s)
    pts, h = even(oval(EGG) * [height(s) / 2, depth(s)]), height(s) / 2
    d = dent(s)
    return loop([c + n * (p - d * max(p / h, 0) ** 3) + np.array([0, 1, 0]) * q for p, q in pts])


def dent(s):
    """坂の上のくぼみの深さ。ハンガーが1段ずつ止まる"""
    u = s - K[4] + (NOTCH[0] - 1) / 2 * NOTCH[1]
    k = np.clip(round(u / NOTCH[1]), 0, NOTCH[0] - 1)
    return NOTCH[3] * math.exp(-((u - k * NOTCH[1]) / NOTCH[2]) ** 2 / 2)


def arm_line(end, n=30):
    """壁への腕の線と太さ。脚の背から離れ、肩と同じ調子で後ろへ曲がり、壁に向かって朝顔形に開く"""
    s0 = low(end) - (SCARF if end == 0 else -SCARF)
    c, top = at(s0), at(low(end))
    u = np.linspace(0, 700, 1401)
    th = math.pi / 2 * ease((u - STEM - SCARF + 90) / BEND)
    y = np.concatenate([[0], np.cumsum((np.sin(th[1:]) + np.sin(th[:-1])) / 4)]) + depth(s0) - ARM[0][1] / 2 - 4
    z = np.concatenate([[0], np.cumsum((np.cos(th[1:]) + np.cos(th[:-1])) / 4)])
    stop, out = float(np.interp(WALL, y, u)), []
    for v in np.linspace(0, stop, n):
        a, rise = float(np.interp(v, u, th)), float(np.interp(v, u, z))
        k = min(rise / (top[2] - c[2]), 1)
        f, g = float(smooth((v - 60) / (stop - 160))), max(1 - (stop - v) / 85, 0) ** 2.2
        w, t = (ARM[0][i] + (ARM[1][i] - ARM[0][i]) * f + (ARM[2][i] - ARM[1][i]) * g for i in (0, 1))
        out.append((np.array([c[0] + (top[0] - c[0]) * k, np.interp(v, u, y), c[2] + rise]), a, w, t))
    return out


def arm(end):
    line_ = arm_line(end)
    return loft([loop([o + np.array([1, 0, 0]) * p + np.array([0, math.cos(a), -math.sin(a)]) * q for p, q in even(oval() * [w / 2, t / 2])])
                 for o, a, w, t in line_]), line_[-1][0]


def where(angle, a, b):
    s = np.linspace(a, b, 2001)
    return float(s[np.argmin(abs(np.interp(s, Q, TH) - math.radians(angle)))])


seams = (where(90 - SEAM[0], K[1], K[2]), where(SEAM[1] - 90, K[6], K[7]))
low = lambda end: seams[end] + (-LAP if end == 0 else LAP)       # 舌の先


def under(end, down=0):
    """継ぎ目から線に沿って down だけ下りた所の、線に直角な面。z が足先を向く"""
    s = seams[end] - (down if end == 0 else -down)
    t = np.array([math.cos(turn(s)), 0, math.sin(turn(s))]) * (-1 if end == 0 else 1)
    return Plane(origin=tuple(map(float, at(s))), x_dir=(0, 1, 0), z_dir=tuple(map(float, t)))


def tile(s, area=500):
    """形は変えずに、大きな曲面を小さな面に分ける。画像用の三角形が細かくそろう"""
    d = ShapeUpgrade_ShapeDivideArea(s.wrapped)
    d.SetMaxArea(area)
    d.Perform()
    return Compound.cast(d.Result()).solids()[0].fix()


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。"""
    big = lambda s: s.solids().sort_by(lambda v: v.volume)[-1]
    out = {}
    rail = loft([ring(s) for s in np.unique(np.concatenate([np.linspace(low(0), low(1), 90), K[4] + np.linspace(-1, 1, 131) * (NOTCH[1] * NOTCH[0] / 2 - 10)]))])
    for e, name in enumerate("lr"):
        below = under(e) * Pos(0, 0, 1000) * Box(1000, 3000, 2000)       # 継ぎ目から脚の側
        s0, foot = low(e), -25 if e == 0 else K[8] + 25
        whole = loft([ring(s) for s in np.linspace(foot, seams[e] + (25 if e == 0 else -25), 56)]) & below
        side = lambda y0, y1: Pos(0, (y0 + y1) / 2, 700) * Box(3000, y1 - y0, 2000)
        # 脚の上端は溝にして舌を受け、舌の先から下は、背を斜めに落として腕の根元を重ねる
        p = under(e, LAP)
        t, o = np.array([*p.z_dir]), np.array([*p.origin])
        q = o + t * SCARF
        d = np.array([0, TONGUE - Y["shoulder"] - 4, 0]) - t * SCARF
        cut = Plane(origin=(q[0], Y["shoulder"] + 4, q[2]), x_dir=(1, 0, 0), z_dir=tuple(np.cross([1, 0, 0], d)))
        cut = cut if cut.z_dir.Y > 0 else -cut
        back = (cut * Pos(0, 0, 150) * Box(600, 1600, 300) & side(TONGUE, 400)) & (under(e, LAP) * Pos(0, 0, 200) * Box(800, 400, 400))
        above = under(e, LAP) * Pos(0, 0, -300) * Box(400, 800, 600)
        tongue = above & side(-TONGUE, TONGUE)
        pegs = [big(whole) & Pos(0, 100 - TONGUE - PEG[1], 700) * Box(3000, 200, 2000) & Plane(origin=tuple(under(e, v).origin), x_dir=(1, 0, 0), z_dir=(0, 1, 0)) * Cylinder(PEG[0], 80) for v in PEG[2]]
        leg = big(big(whole) - tongue) - back
        root = big(whole) & back
        body, end = arm(e)
        near = under(e) * Pos(0, 0, 150) * Box(400, 400, 300)
        hook = (body & side(TONGUE, 400)) - big(leg) - (loft([ring(s) for s in np.linspace(seams[e], seams[e] + (90 if e == 0 else -90), 12)]))
        hook = hook & (cut * Pos(0, 0, 400) * Box(900, 1600, 800))
        hook = big(hook + root) - Pos(*map(float, end)) * Cylinder(6, 90, rotation=(90, 0, 0))
        rail = rail - (near & side(-200, -TONGUE)) - (near & side(TONGUE, 200))
        for i, v in enumerate(pegs):
            v = big(v)
            rail, leg = rail - v, leg - v
            out[f"peg_{name}{i + 1}"] = v
        out[f"leg_{name}"] = big(leg - Pos(0, 0, -100) * Box(3000, 3000, 200))
        out[f"arm_{name}"] = big(hook)
    out["rail"] = big(rail)
    return {n: v if n.startswith("peg") else tile(v) for n, v in out.items()}
