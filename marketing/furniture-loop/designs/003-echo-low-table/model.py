from build123d import (Align, Axis, Box, Circle, Cylinder, Plane, Pos, Rectangle, Rot,
                       chamfer, extrude, fillet)

# --- 変えどころ（板1枚ごとに、樹種は design.json、穴の半径はここで変える） ---
W = 900                          # 幅
H = 360                          # 天面の高さ
T = 74                           # 板1枚の厚み
RADII = (280, 235, 190, 145, 100)  # 手前から奥への半円の半径。中心は床の高さ。奥まで抜ける
N = len(RADII)

# --- 接地。床に着くのは手前と奥の板の左右の端だけ ---
LIFT = 3                         # 板2〜4の下端と、板5の下端の内側を床から浮かせる量
FOOT_X = 300                     # 板5は、中心からこれより外側だけが床に着く
GRIP_X, GRIP_H = 385, 28         # 間の板の左右の端に作る手掛け（始まる位置と、床からの高さ）

# --- ボルト M10x300（背面から）と位置決めピン 直径10x40。位置は (X, Z) ---
BOLT_LOW = (360, 60)
BOLT_UP = (230, 300)
PIN = (412, 60)
D_LOW, D_UP = 12, 16             # 通し穴。上は大きくして、木の動きを逃がす
BORE_D, BORE = 35, 50            # 背面の座ぐり
NUT_D, NUT = 14, 45              # 手前の板の裏にあける、埋め込みナットの下穴（径は製品の指定に合わせる）
PIN_D, PIN_FIX = 10, 22          # ピン穴の径と深さ（手前側の板の裏。接着する側）
PIN_FREE_D, PIN_FREE = 10.2, 21  # 同（奥側の板の手前の面。差し込む側）
TOE = 2                          # 板1の手前と板5の背面の、床に接する縁の面取り


def hole(x, z, d, y0, y1):
    """奥行方向の丸穴。y は板の手前の面が0、奥の面がT。"""
    return Pos(x, (y0 + y1) / 2, z) * Rot(90, 0, 0) * Cylinder(d / 2, y1 - y0)


def outline(i):
    """正面から見た板の形。"""
    first, last = i == 0, i == N - 1
    z0 = 0 if first or last else LIFT
    f = Pos(0, (H + z0) / 2) * Rectangle(W, H - z0)
    f -= Circle(RADII[i])
    if last:
        f -= Rectangle(2 * FOOT_X, 2 * LIFT)
    if not (first or last):
        for s in (-1, 1):
            f -= Pos(s * (GRIP_X + 100), 0) * Rectangle(200, 2 * GRIP_H)

    def at(test):
        return [v for v in f.vertices() if test(abs(v.X), v.Y)]
    f = fillet(at(lambda x, z: x > W / 2 - 1 and z > H - 1), 5)                  # 天面の左右の角
    if first or last:
        f = fillet(at(lambda x, z: x > W / 2 - 1 and z < 1), 8)                  # 脚元の外の角
        if first:
            f = fillet(at(lambda x, z: x < W / 2 - 20 and z < 1), 8)             # 半円の両端の角
        else:
            f = fillet(at(lambda x, z: x < RADII[i] + 1 and z < LIFT + 1), 5)    # 同（板5）
    else:
        f = fillet(at(lambda x, z: abs(x - GRIP_X) < 1 and z > GRIP_H - 1), 10)  # 手掛けの奥の隅
        f = fillet(at(lambda x, z: x > W / 2 - 1 and z < GRIP_H + 1), 5)
        f = fillet(at(lambda x, z: x < GRIP_X - 5 and z < LIFT + 1), 5)          # 半円の両端の角
    return f


def board(i):
    first, last = i == 0, i == N - 1
    s = Pos(0, T, 0) * extrude(Plane.XZ * outline(i), T)
    front, back = (s.faces().filter_by(Axis.Y).sort_by(Axis.Y)[k] for k in (0, -1))

    def on_arc(e):
        p = e.position_at(.5)
        return abs((p.X**2 + p.Z**2) ** .5 - RADII[i]) < .1

    def outer(face):
        """天面と左右の側面に沿う縁。"""
        return [e for e in face.edges() if not on_arc(e)
                and (e.center().Z > H - 6 or (abs(e.center().X) > W / 2 - 6 and e.center().Z > 1))]
    # 半円の縁と、その両端の丸めた角
    arc = [e for e in front.edges() if on_arc(e) or (RADII[i] - 1 < abs(e.center().X) < RADII[i] + 9
                                                     and 1 < e.center().Z < 9 and e.length < 20)]
    f_edges = outer(front)
    b_edges = [e for e in back.edges() if e.center().Z > 1] if last else outer(back)
    s = fillet(arc, 3)
    s = fillet(f_edges, 4) if first else chamfer(f_edges, 2)
    s = fillet(b_edges, 4) if last else chamfer(b_edges, 2)

    if first or last:   # 床に接する縁の面取り。断面が2mmの直角三角形の棒を引く
        y = 0 if first else T
        s -= Pos(0, y, 0) * Rot(45, 0, 0) * Box(W, TOE * 2**.5, TOE * 2**.5)

    for k in (-1, 1):
        for (x, z), d in ((BOLT_LOW, D_LOW), (BOLT_UP, D_UP)):
            if first:
                s -= hole(k * x, z, NUT_D, T - NUT, T)
            else:
                s -= hole(k * x, z, d, 0, T)
            if last:
                s -= hole(k * x, z, BORE_D, T - BORE, T)
        if not first:
            s -= hole(k * PIN[0], PIN[1], PIN_FREE_D, 0, PIN_FREE)
        if not last:
            s -= hole(k * PIN[0], PIN[1], PIN_D, T - PIN_FIX, T)
    return Pos(0, (i - N / 2) * T, 0) * s


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。X=幅、Y=奥行（手前がマイナス）。板は手前から1〜5。"""
    return {f"board_{i + 1}": board(i) for i in range(N)}
