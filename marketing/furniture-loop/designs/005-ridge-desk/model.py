import math

from build123d import (Align, Axis, Box, Cylinder, Face, Plane, Polygon, Pos, RectangleRounded,
                       Rot, Shell, SkipClean, Solid, Wire, chamfer, extrude, fillet, loft)

# --- 変えどころ ---
W = 1600                    # 全幅
D = 500                     # 全体の奥行
H = 720                     # 天板の上面の高さ
TOP_T = 40                  # 天板の厚み
MT_T = 80                   # 山の板の厚み（麓）
RIDGE_T = 30                # 稜線の厚み
MT_Z0 = 600                 # 山の板の下端
LEG_T = 70                  # 脚の厚み
LEG_D = 400                 # 脚の奥行
LEG_X = 615                 # 脚の中心（左右）
LEG_BACK = 40               # 山の板の背面から脚の後ろの縁までの距離

YF, YB = -D / 2, D / 2      # 天板の前の縁、山の板の背面
YM = YB - MT_T              # 天板と山の境（山の板の前の面）
YR = YB - RIDGE_T           # 稜線の前の縁
LEG_Y1 = YB - LEG_BACK      # 脚の後ろの縁
LEG_Y0 = LEG_Y1 - LEG_D     # 脚の前の縁
Z1 = H - TOP_T              # 天板の下面＝脚の胴付き
TOE = H + 2                 # 山肌の削り始め

# --- 天板と山の板 ---
SEAM_Y = 20                 # 天板のはぎ目
TONGUE_T, TONGUE_L = 24, 20 # さねの厚みと長さ（下面は天板の下面とそろえる）
GROOVE_L = 20.5             # 溝の深さ

# --- 脚のほぞ（1枚に2本） ---
TENON_Y = (-110, 105)
TENON_W, TENON_T = 90, 34
FLARE = 1                   # くさびで開く量（左右それぞれ）
DADO_W = LEG_T + 0.2        # 山の板に彫る、脚を受ける溝の幅
SCREW_Z = (620, 648)        # 山の板を脚に引き寄せるねじの高さ

# --- 山の形（X, Z）。稜線は左端から。頂上と鞍部は丸める前の点 ---
RIDGE = [(-800, 742), (-520, 822), (-267, None), (-75, 862), (110, 778), (330, 896), (510, 806), (800, 740)]
RADII = [0, 250, 30, 250, 60, 30, 250, 0]
PEAK_Z = 1000
# 山肌の途中の点（X, Y, Z）。張り出す尾根と、へこむ谷
MID = [(-500, YB - 47, 768), (-225, YB - 68, 868), (-20, YB - 45, 768), (355, YB - 66, 806), (560, YB - 48, 758)]
MIN = (Align.CENTER, Align.CENTER, Align.MIN)


def ridge():
    """丸めた後の頂上が PEAK_Z になるように、主峰の頂点を決める。"""
    p = list(RIDGE)
    a, b, x, r = p[1], p[3], p[2][0], RADII[2]
    z = PEAK_Z
    for _ in range(50):
        s, t = math.atan2(z - a[1], x - a[0]), math.atan2(z - b[1], b[0] - x)
        half = (math.pi - s - t) / 2                 # 頂角の半分
        z = PEAK_Z + r / math.sin(half) * math.cos((s - t) / 2) - r
    p[2] = (x, z)
    return p


def skin(pts):
    """山肌。平らな三角の面をつないだ立体（背面は垂直な平面）。稜線より上は後で外形で切り落とす。"""
    R = [(x, YR, z) for x, z in pts]
    M, top, e = MID, 1100, W / 2
    T = [(x, YM, TOE) for x in (-e, -420, -160, 60, 400, e)]
    tri = [(T[0], M[0], R[0]), (R[0], M[0], R[1]), (T[0], T[1], M[0]), (R[1], M[0], R[2]),
           (M[0], M[1], R[2]), (T[1], M[1], M[0]), (T[1], T[2], M[1]), (R[2], M[1], R[3]),
           (M[1], M[2], R[3]), (T[2], M[2], M[1]), (T[2], T[3], M[2]), (R[3], M[2], R[4]),
           (R[4], M[2], T[3]), (R[4], T[3], M[3]), (T[3], T[4], M[3]), (R[4], M[3], R[5]),
           (R[5], M[3], R[6]), (M[3], M[4], R[6]), (T[4], M[4], M[3]), (T[4], T[5], M[4]),
           (R[6], M[4], R[7]), (M[4], T[5], R[7])]
    faces = list(tri)
    U = [(x, YR, top) for x, _, _ in R]
    faces += [(R[i], R[i + 1], U[i + 1], U[i]) for i in range(len(R) - 1)]
    B = [(x, YM, MT_Z0) for x, _, _ in T]
    faces += [(B[i], B[i + 1], T[i + 1], T[i]) for i in range(len(T) - 1)]
    k = [(s * e, YB, z) for s in (-1, 1) for z in (MT_Z0, top)]
    faces.append((k[0], k[1], k[3], k[2]))
    faces.append((*B, k[2], k[0]))
    faces.append((*U, k[3], k[1]))
    faces.append((B[0], T[0], R[0], U[0], k[1], k[0]))
    faces.append((B[-1], T[-1], R[-1], U[-1], k[3], k[2]))
    return Solid(Shell([Face(Wire.make_polygon(f, close=True)) for f in faces]))


def mountain():
    pts = ridge()
    f = Polygon(*[(-W / 2, MT_Z0), (W / 2, MT_Z0)], *reversed(pts), align=None)
    for (x, z), r in zip(pts, RADII):
        if r:
            f = fillet([v for v in f.vertices() if abs(v.X - x) < .01 and abs(v.Y - z) < .01], r)
    s = Pos(0, YB, 0) * extrude(Plane.XZ * f, MT_T)
    s = s & skin(pts)
    back = [e for e in s.edges() if all(abs((e @ t).Y - YB) < .01 and (e @ t).Z > H for t in (0, .5, 1))]
    s = fillet([e for e in back if abs((e @ .5).X) < W / 2 - 1], 4)         # 稜線の後ろの縁。前の縁のR3は省く
    s -= Pos(0, YM + GROOVE_L / 2, Z1) * Box(W + 10, GROOVE_L, TONGUE_T, align=MIN)
    for x in (-LEG_X, LEG_X):
        d = LEG_Y1 - YM
        s -= Pos(x, YM + d / 2, MT_Z0) * Box(DADO_W, d, Z1 - MT_Z0, align=MIN)
        for z in SCREW_Z:
            low = z == SCREW_Z[0]
            for dz in ((-1, 1) if low else (0,)):                           # 下の穴だけ上下10mmの長穴
                s -= Pos(x, YB - 20, z + dz) * Rot(90, 0, 0) * Cylinder(4, 60)
            if low:
                s -= Pos(x, YB - 20, z) * Box(8, 60, 2)
            s -= Pos(x, YB - 7.5, z) * Rot(90, 0, 0) * Cylinder(11 if low else 9.5, 15)   # 頭と座金を沈める穴
    return s


def tenon(x, y):
    """天板の上面へ向けて左右に1mmずつ開くほぞ。ほぞ穴も同じ形。角のR5はビットの半径。"""
    a = Plane(origin=(x, y, Z1), x_dir=(1, 0, 0), z_dir=(0, 0, 1))
    return loft([a * RectangleRounded(TENON_T, TENON_W, 5),
                 a.offset(TOP_T) * RectangleRounded(TENON_T + 2 * FLARE, TENON_W, 5)])


def top():
    y1 = YM + TONGUE_L
    s = Pos(0, (YF + YM) / 2, Z1) * Box(W, YM - YF, TOP_T, align=MIN)
    s = fillet(s.edges().filter_by(Axis.X).group_by(Axis.Y)[0], 4)          # 前の縁
    s += Pos(0, (YM + y1) / 2, Z1) * Box(W, y1 - YM, TONGUE_T, align=MIN)
    for x in (-LEG_X, LEG_X):
        for y in TENON_Y:
            s -= tenon(x, y)
    return s


def leg(x):
    s = Box(LEG_T, LEG_D, Z1, align=MIN)
    s = fillet(s.edges().filter_by(Axis.Z).group_by(Axis.Y)[0], 4)          # 前の縦の縁
    s = chamfer(s.faces().sort_by(Axis.Z)[0].edges(), 2)
    s -= Box(LEG_T + 10, LEG_D - 140, 4, align=MIN)                         # 前後の70mmずつだけを床に着ける
    s = Pos(x, (LEG_Y0 + LEG_Y1) / 2, 0) * s
    for z in SCREW_Z:
        s -= Pos(x, LEG_Y1 - 32.5, z) * Rot(90, 0, 0) * Cylinder(2.25, 65)  # ねじの下穴
    for y in TENON_Y:
        s += tenon(x, y)
    return s


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。X=幅、Y=奥行（手前がマイナス）。"""
    t = top()
    half = Pos(0, SEAM_Y - 500, 0) * Box(W + 10, 1000, 2000)
    back, right = t - half, Pos(W / 2, 0, 0) * Box(W, 2000, 2000)
    with SkipClean():       # 面を中央で分けておく。1枚の大きな面だと、描画の縁の面取りが崩れて溝に見える
        back = (back - right) + (back & right)
    return {"mountain": mountain(), "top_front": t & half, "top_back": back,
            "leg_l": leg(-LEG_X), "leg_r": leg(LEG_X)}
