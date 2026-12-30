import math

import numpy as np
from build123d import (Box, Cylinder, Edge, Face, Plane, Pos, Rot, Solid, Vector, Wire)

# --- 変えどころ ---
H = 520                              # 高さ
TOP_T, EDGE_T = 26, 8                # 天板の中央の厚みと、縁の見かけの厚み
CORNER, EDGE = 205, 144              # 天板の中心から、角までと、辺の中央まで
BEVEL = 90                           # 裏の斜め削りの幅（辺の中央で）
FOOT_R, WAIST_Z, HEAD_R = 258, 345, 113   # 足先の半径、腰の高さ、上端の半径（中心線）
OFFSET = 11.5                        # 茎の中心線を中心軸からずらす量
TILT = -12                           # 断面のひねりに合わせて接着面を回す角度（度）
TWIST = 24                           # 腰で断面をひねる角度（度）
LEAN, POWER = 23, 1.4                # 腰での鉛直からの傾き（度）と、傾きの増え方
FOOT, WAIST, HEAD = (23, 10.5, 10.5), (62, 18, 11), (27, 14, 14)  # 断面（面内の幅、外側の厚み、内側の厚み）
TOE, TIP = 272, 130                  # 足先と舌の先の、中心からの距離
DOWEL_D, DOWEL_IN, DOWEL_L = 8, 14, 16   # 木ダボの直径、相手に入る深さ、中心軸から接着面に沿った距離
DOWEL_AT = ((-16, 2), (8, -2))       # 接着面の中での位置（長手、短手）。接着面の中心から長手に±12mm
SCREW_R = (86, 107)                  # 天板を留めるねじの、中心からの距離
SCREW_IN = (16, 11)                  # ねじが天板に入る深さ
RELIEF = False                       # 受けの壁の逃がし。茎の切削データを出すときは True にする
TURN = 20                            # 画像での向き

SLOPE = (TOP_T - EDGE_T) / BEVEL / .825   # 裏の斜め削りの傾き
SEAT_Z = H - EDGE_T                  # 斜め削りの面を縁までのばした高さ


# --- 茎の中心線（1つの平面の中のゆるいS字。腰で曲がりが0になる） ---
def _half(dx, dz):
    """腰から端まで。端での傾きと長さを、端の位置から求める"""
    t = np.linspace(0, 1, 401)
    lo, hi = LEAN, 89
    for _ in range(50):
        end = (lo + hi) / 2
        a = np.radians(LEAN + (end - LEAN) * t ** POWER)
        x, z = np.trapezoid(np.sin(a), t), np.trapezoid(np.cos(a), t)
        lo, hi = (end, hi) if x / z < dx / dz else (lo, end)
    return end, dz / z


LOWER = _half(FOOT_R, WAIST_Z)
UPPER = _half(HEAD_R, SEAT_Z - SLOPE * (EDGE - HEAD_R) - WAIST_Z)


def lean(s):
    end, length = LOWER if s < 0 else UPPER
    return LEAN + (end - LEAN) * (abs(s) / length) ** POWER


def center(s):
    """腰から線に沿って s 進んだ点（中心からの距離、高さ）。s<0 が足先側"""
    u = np.linspace(0, s, 200)
    a = np.radians([lean(v) for v in u])
    return np.trapezoid(np.sin(a), u), WAIST_Z + np.trapezoid(np.cos(a), u)


def size(s):
    """断面の大きさ。腰から両端へ、止まらずに細くなる"""
    t = abs(s) / (LOWER if s < 0 else UPPER)[1]
    f = (math.exp(-2.2 * t * t) - math.exp(-2.2)) / (1 - math.exp(-2.2))
    return [a + (b - a) * f for a, b in zip(FOOT if s < 0 else HEAD, WAIST)]


def drop(w, outer, inner, n=10):
    """しずく形の断面。+w/2 の先が稜線。内側は接着面を広くとるため、ふっくらさせる"""
    m = -.12 * w                     # 最も厚い位置
    a = [math.pi / 2 * i / n for i in range(n + 1)]
    def half(e):
        front = []
        for t in a:                  # 稜線 -> 最も厚い所
            u = 1 - math.cos(t)
            front.append((w / 2 + (m - w / 2) * u, 1 - (1 - u) ** e))
        return front + [(m - (w / 2 + m) * math.sin(t), math.cos(t) if t < 1.57 else 0) for t in a[1:]]
    return [(p, y * outer) for p, y in half(1.75)] + [(p, -y * inner) for p, y in reversed(half(3)[:-1])]


def section(s):
    """線に沿って s の所の断面。腰では、稜線を内へ倒して隣の茎の下へもぐらせる"""
    t = -math.radians(TWIST) * math.exp(-(s / 130) ** 2)
    c, d = math.cos(t), math.sin(t)
    return [(p * c - q * d, p * d + q * c) for p, q in drop(*size(s))]


def ring(s):
    """中心線に沿って s の所の、断面の輪"""
    (r, z), t = center(s), math.radians(lean(s))
    return Wire([Edge.make_spline([Vector(r - p * math.cos(t), OFFSET + q, z + p * math.sin(t))
                                   for p, q in section(s)])])


def stem_blank():
    """足先の下から天板の上まで通した茎。約10mmおきの断面をつなぐ（曲線とのずれは0.05mm未満）。
    断面を細かく並べるのは、描画の網目をそろえ、面のムラを減らすため"""
    a, b, c = LOWER[1] + 45, UPPER[1] + 60, 150
    low = Solid.loft([ring(s) for s in np.linspace(-a, c, 64)], True)
    end = Solid.loft([ring(s) for s in np.linspace(c, b, 5)])      # 舌の先は、縁を丸めるので1枚の面に
    return (low + end).solids()[0]


ALIGN = math.degrees(math.atan2(OFFSET, FOOT_R))   # 足先が中心線のずれの分だけ回る角度


def seat():
    """天板の裏の、斜め削りの面。原点は辺の中央の縁、z が上向きの法線"""
    a = math.atan(SLOPE)
    return Rot(0, 0, -ALIGN) * Plane(origin=(EDGE, 0, SEAT_Z), x_dir=(math.cos(a), 0, math.sin(a)),
                                     z_dir=(-math.sin(a), 0, math.cos(a)))


def rim(x, radius, z0, z1, top=0):
    """端を上から見て丸く切り落とす刃。top は残る側の上の角の丸み"""
    sg, c = (1 if x > 0 else -1), Cylinder(radius, z1 - z0)
    if top:
        c = c.fillet(top, [e for e in c.edges() if e.geom_type.name == "CIRCLE" and e.center().Z > 0])
    at = Pos(x - sg * radius, OFFSET, (z0 + z1) / 2)
    return at * Pos(sg * 50, 0, 0) * Box(100, 100, z1 - z0 + 60) - at * c


def stem():
    s = stem_blank() - Pos(0, 0, -100) * Box(900, 900, 200)                   # 床に当たる面だけ水平に
    s = s - seat() * Pos(0, 0, 99.9) * Box(900, 900, 200)                     # 上端を天板の裏の傾きでそぐ
    s = (s - rim(-TOE, 13, -20, 13, 6) - rim(TIP, 18, 440, 540)).solids()[0]  # 足先と、舌の先
    s = s.fillet(4, [e for e in s.edges() if e.bounding_box().min.X > HEAD_R and e.bounding_box().max.Z < 507.5])
    return s


# --- 腰 ---
def _dir(k):                         # 茎 k の、面外（外向き）と中心線の向き
    a, t = math.radians(120 * k), math.radians(LEAN)
    return (np.array([-math.sin(a), math.cos(a), 0]),
            np.array([math.sin(t) * math.cos(a), math.sin(t) * math.sin(a), math.cos(t)]))


def joint(k, j):
    """茎 k と j の接着面。z が k から j へ向く。原点はダボの中心"""
    (ek, uk), (ej, uj) = _dir(k), _dir(j)
    n = np.cross(uk, uj)
    n = n / np.linalg.norm(n) * (1 if n @ (ej - ek) > 0 else -1)
    m = (uk + uj) / np.linalg.norm(uk + uj)
    out = np.cross(n, m)
    side = 1 if out @ (ek + ej) > 0 else -1
    # 断面のひねりに合わせて、接着面も m のまわりに少し回す
    a = math.radians(TILT) * (1 if (j - k) % 3 == 1 else -1) * side
    n, out = n * math.cos(a) + out * math.sin(a), (out * math.cos(a) - n * math.sin(a)) * side
    return Plane(origin=tuple(np.array([0, 0, WAIST_Z]) + out * DOWEL_L), x_dir=tuple(m), z_dir=tuple(n))


def housed(x, whole, k):
    """茎 k から、ほかの2本に重なる分を、接着面を境に欠き取る（浅い受け）。
    RELIEF=True では、3本を外から水平に寄せられるように、受けの壁を寄せる向きに逃がす。
    False は、逃がした隙間を同じ材で埋めた、仕上がりの姿"""
    half = Pos(0, 0, 150) * Box(300, 300, 300)
    for j in ((k + 1) % 3, (k + 2) % 3):
        far, d = joint(k, j) * half, _dir(j)[0] - _dir(k)[0]
        for t in np.arange(0, 7.6, .5).tolist() if RELIEF else (0,):
            x = x - (Pos(*(d * t)) * whole[j] & far)
    return x


def screw_at(r):
    """中心から r の所で、舌の中央に立てたねじの位置。z は天板へ向く"""
    at = seat() * Pos((math.hypot(r, OFFSET) - EDGE) / math.cos(math.atan(SLOPE)), 0, 0)
    return Pos(0, OFFSET - at.position.Y, 0) * at


def screw_holes(k):
    """ねじの通し穴。茎 a は丸穴、b と c は、天板の繊維と直交する向きの長穴。
    頭と座金を沈める穴は木栓で面までふさぐので、舌に残す 8mm の分だけを彫り、残りは省く"""
    cut = []
    for r in SCREW_R:
        c = Pos(0, 0, -3) * Cylinder(2.75, 10)
        if k:
            c = Rot(0, 0, 90 - 120 * k) * (Pos(-1.5, 0, 0) * c + Pos(1.5, 0, 0) * c + Pos(0, 0, -3) * Box(3, 5.5, 10))
        cut.append(screw_at(r) * c)
    return cut


# --- 天板 ---
def outline(c, e, z, n=60):
    """丸い三角形。曲率半径が、角から辺へなめらかに変わる。c=角まで、e=辺の中央まで"""
    N = 720
    th = 2 * np.pi * np.arange(N) / N
    k = np.arange(N // 2 + 1)
    F = np.fft.rfft(((1 - np.cos(3 * th)) / 2) ** 4)
    F = np.where(k == 1, 0, F / np.where(k == 1, 1, 1 - k ** 2.0))
    G, D = np.fft.irfft(F, N), np.fft.irfft(1j * k * F, N)
    b = (c - e) / (G[0] - G[N // 2])
    h, d = c - b * G[0] + b * G, b * D
    return Wire([Edge.make_spline([Vector(h[i] * math.cos(th[i]) - d[i] * math.sin(th[i]),
                                          h[i] * math.sin(th[i]) + d[i] * math.cos(th[i]), z)
                                   for i in range(0, N, N // n)], periodic=True)])


def top():
    """縁の丸みから裏の斜め削りまで、縮んでいく輪郭を重ねた1枚の面。角は +X"""
    rows = [(2.5 - 2.5 * math.sin(t), 0, 2.5 - 2.5 * math.cos(t)) for t in np.radians((0, 30, 60, 90))]
    for t in (.2, .4, .6, .8, 1):    # 縁の下側。13mmかけて斜め削りの線へつなぐ
        rows.append((0, 13 * t * t / BEVEL,
                     (1 - t) ** 2 * 2.5 + 2 * t * (1 - t) * EDGE_T + t * t * (EDGE_T + SLOPE * 13)))
    for u in (.27, .4, .52, .65, .75, .85, .93, 1):   # 65% までは平ら、そこから中央へなだらかに
        rows.append((0, u, EDGE_T + SLOPE * BEVEL * (u if u <= .65 else u - (u - .65) ** 2 / .7)))
    return Solid.loft([outline(CORNER - d - u * 135, EDGE - d - u * BEVEL, H - t) for d, u, t in rows])


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。"""
    s, t = stem(), Rot(0, 0, 180 - ALIGN) * top()
    whole = [Rot(0, 0, 120 * k) * s for k in range(3)]
    out = {}
    for k in range(3):
        a, b = (k + 1) % 3, (k + 2) % 3
        x = housed(whole[k], whole, k)
        for u, v in DOWEL_AT:
            pin = Pos(u, v, DOWEL_IN / 2) * Cylinder(DOWEL_D / 2, DOWEL_IN)
            x = x - joint(b, k) * pin + joint(k, a) * pin   # 受ける側の穴と、差す側のダボ（一体で表す）
        for c in screw_holes(k):
            x = x - Rot(0, 0, 120 * k) * c
        out["stem_" + "abc"[k]] = Rot(0, 0, TURN) * x.solids().sort_by(lambda v: v.volume)[-1]
        for i, r in enumerate(SCREW_R):   # 天板の下穴
            t = t - Rot(0, 0, 120 * k) * screw_at(r) * Pos(0, 0, SCREW_IN[i] / 2) * Cylinder(1.75, SCREW_IN[i])
    out["top"] = Rot(0, 0, TURN) * t
    return out
