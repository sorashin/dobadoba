from math import radians, tan

from build123d import (Axis, Box, BuildLine, BuildSketch, CenterArc, Cylinder, EllipticalCenterArc, Face,
                       Line, Plane, Polyline, Pos, Rectangle, Rot, Solid, Vector, chamfer, extrude, fillet, loft, make_face)
from scipy.interpolate import CubicSpline

# --- 変えどころ（段数は座と背の高さ、W は幅。樹種の順は design.json で変える） ---
W, D, T = 720, 580, 85          # 幅、奥行、1段の厚み
N = 6                           # 段数。下の3段が座、上の3段が肘と背
R_BACK, R_FRONT = 190, 180      # 外側の縦の角の丸み（後ろ、前）。上から見た形
H_BOWL = 425                    # これより下で、外側がお椀のようにすぼまる
TAPER_X, TAPER_F, TAPER_B = 80, 60, 0  # 床の高さで引っ込む量（左右それぞれ、前、後ろ）
ARM, BACK = 102, 105            # 上面を削る前の壁の厚み。肘は高さ5T、背は高さ6Tで測る
ARM_DEG, BACK_DEG = 10, 14      # 肘の内側と、背の内側の傾き（鉛直から）
BACK_DEPTH = 190                # えぐりの奥の半楕円の奥行
NOSE = 60                       # 肘の先端の内側の丸み。R_FRONT と合わせて先端が半円に近くなる
FLOOR_FRONT, FLOOR_LOW, LOW_Y = 233, 223, 40  # 座面の高さ。前の端、一番低い所、その奥行の位置
R_IN = 50                       # 座面と壁のつなぎの丸み。えぐりの最小の凹半径

# --- 背の頂部から肘の先端まで続く上面。高さは RIDGE(y) - x*x / (2 * ARCH) ---
RIDGE = ((-310, 335), (-260, 382), (-180, 416), (-90, 438), (0, 468), (90, 496), (180, 508), (330, 511))
RIDGE_END = (1.0, 0.0)          # 両端の傾き
ARCH = 1000                     # 左右への下がり方。小さいほど丸い山になる
RIM, FRONT_EDGE, FOOT_EDGE = 38, 36, 5        # 上面のまわりの縁、座面の前から肘の先端の縁、床際の縁の丸み
BACK_Y = -40                    # 6段目の材の前の端の位置（上面を削る前）

# --- 段ごとの矧ぎ目（前と後ろの材の境の Y）。6段目は1枚 ---
SEAMS = (-60, 55, -100, 20, -100, None)

# --- 底のくぼみと接地 ---
CAV = (410, -60, 215, 30, 90)   # くぼみの幅、前と後ろの Y、隅の丸み（前、後ろ）。1〜2段目を貫く
LIFT = 3                        # 四隅の間を床から浮かせる量
LIFT_X, LIFT_Y = 220, (-60, 145)  # 浮かせる範囲。前後の辺の幅と、左右の辺の Y
GRIP_W, GRIP_H = 140, 28        # 左右の手掛けの幅と高さ
GRIP_Y = 50                     # 手掛けの中心の Y。重心の近くに置く
GRIP_R = 24                     # 手掛けの上の隅の丸み。割れの起点にならないよう大きくする
GRIP_EDGE = 4                   # 手掛けの外側と、くぼみ側の縁の面取り

# --- 位置決めの木ダボ 直径12x40。穴は両側とも深さ22 ---
DOWEL_D, DOWEL_H = 12, 22
DOWELS = tuple(((x, -160), (x, 75)) for x in (250, 255, 300, 285)) + (((200, 180),),)  # 下の境目から順に。X は左右対称


def rounded(w, d, r_front, r_back):
    f = Rectangle(w, d)
    f = fillet([v for v in f.vertices() if v.Y > 0], r_back)
    return fillet([v for v in f.vertices() if v.Y < 1 - d / 2], r_front)


def bowl(z0, z1):
    """外側の立体。H_BOWL より下は、床へ向かってすぼまる一続きの曲面。"""
    def ring(z):
        t = max(0, 1 - z / H_BOWL) ** 2.5
        w, y0, y1 = W - 2 * TAPER_X * t, -D / 2 + TAPER_F * t, D / 2 - TAPER_B * t
        return Pos(0, (y0 + y1) / 2, z) * rounded(w, y1 - y0, R_FRONT * w / W, R_BACK * w / W)
    low = loft([ring(H_BOWL * i / 7) for i in range(8)])
    s = low + Pos(0, 0, H_BOWL) * extrude(rounded(W, D, R_FRONT, R_BACK), N * T - H_BOWL) if z1 > H_BOWL else low
    return s & Pos(0, 0, (z0 + z1) / 2) * Box(2 * W, 2 * D, z1 - z0)


def section(z):
    """高さ z でのえぐりの形。奥が半楕円で、前へ開いたU字。"""
    a = W / 2 - ARM + (z - 5 * T) * tan(radians(ARM_DEG))
    yc = D / 2 - BACK + (z - N * T) * tan(radians(BACK_DEG)) - BACK_DEPTH
    yf = -D / 2 - 1
    with BuildSketch(Plane.XY.offset(z)) as sk:
        with BuildLine():
            EllipticalCenterArc((0, yc), a, BACK_DEPTH, start_angle=0, arc_size=180)
            Line((-a, yc), (-a, yf + NOSE))
            CenterArc((-a - NOSE, yf + NOSE), NOSE, 270, 90)
            Polyline((-a - NOSE, yf), (-600, yf), (-600, -500), (600, -500), (600, yf), (a + NOSE, yf))
            CenterArc((a + NOSE, yf + NOSE), NOSE, 180, 90)
            Line((a, yf + NOSE), (a, yc))
        make_face()
    return sk.sketch


def hollow():
    """えぐりの立体。底は前後にゆるく反る面で、壁とは R_IN でつなぐ。"""
    top = N * T + 20
    dip = FLOOR_FRONT - FLOOR_LOW
    r = ((LOW_Y + D / 2) ** 2 + dip ** 2) / (2 * dip)
    c = loft([section(150), section(top)], ruled=True)
    c &= Pos(0, LOW_Y, FLOOR_LOW + r) * Rot(0, 90, 0) * Cylinder(r, 1400)
    floor = min(c.faces(), key=lambda f: f.center().Z)
    return fillet([e for e in floor.edges() if e.center().Y > -300 and abs(e.center().X) < 320], R_IN)


def above():
    """上面より上の、削り取る部分。"""
    ridge = CubicSpline(*zip(*RIDGE), bc_type=((1, RIDGE_END[0]), (1, RIDGE_END[1])))
    ys = [RIDGE[0][0] + i * (RIDGE[-1][0] - RIDGE[0][0]) / 24 for i in range(25)]
    xs = [60 * i for i in range(-7, 8)]
    top = Face.make_surface_from_array_of_points(
        [[Vector(x, y, float(ridge(y)) - x * x / (2 * ARCH)) for y in ys] for x in xs], tol=.05)
    return Solid.extrude(top, Vector(0, 0, 500))


def front_of(y):
    return Pos(0, y - 1000, 0) * Box(2000, 2000, 2000)


def level(s, z):
    """高さ z にある水平な縁。"""
    return [e for e in s.edges() if abs(e.bounding_box().min.Z - z) < .01 and abs(e.bounding_box().max.Z - z) < .01]


def upper(s):
    """斜めに削った上面。"""
    return max(s.faces(), key=lambda f: f.normal_at(f.center()).Z * (f.center().Z > 4 * T) * f.area)


def sharp(s, e):
    """縁の両側の面が、角をなしているか。"""
    p = e.center()
    a, b = sorted(s.faces(), key=lambda f: f.distance_to(p))[:2]
    return a.normal_at(p).dot(b.normal_at(p)) < .9


def bottom_layer(i):
    """1〜2段目。まわりの壁だけを残した枠。"""
    s = outer = bowl(i * T, (i + 1) * T)
    w, y0, y1, r_front, r_back = CAV
    s -= Pos(0, (y0 + y1) / 2, 0) * extrude(rounded(w, y1 - y0, r_front, r_back), 2 * T)
    if i == 0:
        # 左右の手掛け。縁は、外側もくぼみ側も面取りする
        grip = fillet(Rectangle(GRIP_W, 2 * GRIP_H).vertices(), GRIP_R)
        s = (s - extrude(Plane.YZ * Pos(GRIP_Y, 0) * grip, W, both=True)).solid()
        s = s.chamfer(GRIP_EDGE, None, [e for e in s.edges() if abs(e.center().X) > 150 and e.bounding_box().size.X < 25
                                        and abs(e.center().Y - GRIP_Y) < GRIP_W / 2 + 1 and .1 < e.center().Z < GRIP_H + 1])
        # 床際の外側の縁を丸め、四隅だけを床に着ける。前後の辺、左右の辺の順に、間を浮かせる
        s &= fillet(level(outer, 0), FOOT_EDGE).solid()
        s -= Box(LIFT_X, 2 * D, 2 * LIFT)
        s -= Pos(0, sum(LIFT_Y) / 2, 0) * Box(2 * W, LIFT_Y[1] - LIFT_Y[0], 2 * LIFT)
    return s


def layers():
    """段ごとの形（矧ぎ合わせた状態）。下から順。"""
    c = hollow()
    out = [bottom_layer(i) for i in (0, 1)]

    # 3〜6段目は、1つの塊としてえぐりと上面を削り、縁を丸めてから、段に分ける
    body = (bowl(2 * T, N * T) - c - above()).solid()
    rim = upper(body).edges()
    front = [e for e in body.edges() if e.center().Y < -225 and 210 < e.center().Z < 350
             and all((e.center() - r.center()).length > .01 for r in rim) and sharp(body, e)]
    body = body.fillet(FRONT_EDGE, front)       # 座面の前の縁から、肘の先端の内側まで
    body = body.fillet(RIM, upper(body).edges())
    out += [body & Pos(0, 0, (i + .5) * T) * Box(2 * W, 2 * D, T) for i in range(2, N)]

    for i in range(N - 1):      # 段と段の間のダボ穴
        for x, y in DOWELS[i]:
            for k in (-1, 1):
                pin = Pos(k * x, y, (i + 1) * T) * Cylinder(DOWEL_D / 2, 2 * DOWEL_H)
                out[i] -= pin
                out[i + 1] -= pin
    return out


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。X=幅（木目の向き）、Y=奥行（手前がマイナス）。t1〜t6 は下からの段。"""
    out = {}
    for i, s in enumerate(layers()):
        if SEAMS[i] is None:
            out[f"t{i + 1}_back"] = s
            continue
        front = (s & front_of(SEAMS[i])).solids().sort_by(Axis.X)
        out[f"t{i + 1}_rear"] = (s - front_of(SEAMS[i])).solid()
        if len(front) == 1:
            out[f"t{i + 1}_front"] = front[0]
        else:                   # 4〜5段目の前は、左右の肘に分かれる
            out[f"t{i + 1}_arm_l"], out[f"t{i + 1}_arm_r"] = front
    return out
