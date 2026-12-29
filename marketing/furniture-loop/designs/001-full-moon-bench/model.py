from build123d import (Align, Axis, Box, Circle, Cylinder, Plane, Pos, Rectangle, Rot,
                       chamfer, extrude, fillet)

# --- 変えどころ ---
W = 390            # 丸の幅（幅400mmの材から切り出す）
STRETCH = 70       # 丸を縦に伸ばす量。上下の半円の中心の間隔。0 で真円
LOG_X = 515        # 丸の中心位置（左右）
LAYERS = 6         # 脚1本の層の数
LAYER_T = 65       # 層の厚み（脚の奥行＝層の数×厚み）
SEAT_T = 80        # 座面の厚み
SEAT_W = 380       # 座面の奥行。脚の前後の面より5mmずつ控える
SEAT_Z0 = 305      # 座面の下端の高さ
WALL_X = 0         # 肩の内側の面の位置（丸の中心から外側へ）

FLAT = 8           # 下端を平らに落とす量（接地幅 約110mm）
GAP = 3            # 座面の端と肩の隙間
R = W / 2
CZ0 = R - FLAT     # 下の半円の中心の高さ
CZ1 = CZ0 + STRETCH
SEAT_L = 2 * (LOG_X + WALL_X - GAP)

# --- 内側の層の肉抜き（X は丸の中心から。プラスがベンチの外側） ---
SKIN = 45                                    # 外周に残す厚み
DECK = 50                                    # 座面の下に残す厚み
POCKETS = ((-200, -104), (-72, 10), (60, 200))  # 間に残る2本の柱が、座面と肩の荷重を受ける

# --- ボルトとダボ ---
BOLT_X = (-126, -50)
BOLT_LAYERS = (1, 4)                         # ボルトを通す層（手前から0, 1, ...）
DOWELS = ((-172, 200), (172, 227), (85, 400))   # 層のずれを防ぐ木ダボの位置 (X, Z)
MIN = (Align.CENTER, Align.CENTER, Align.MIN)


def oval(r):
    """上下の半円を直線でつないだ、縦長の丸。"""
    f = Pos(0, CZ0) * Circle(r) + Pos(0, CZ1) * Circle(r)
    if STRETCH:
        f += Pos(0, (CZ0 + CZ1) / 2) * Rectangle(2 * r, STRETCH)
    return f.clean()


def pocket(x0, x1):
    """外周に SKIN、座面の下に DECK を残して抜く。角はR6。"""
    top = SEAT_Z0 - DECK
    f = oval(R - SKIN) & (Pos((x0 + x1) / 2, top - 200) * Rectangle(x1 - x0, 400))
    return extrude(Plane.XZ * fillet(f.vertices(), 6), LAYER_T, both=True)


def outline():
    """正面から見た層の形。内側の上部を座面の厚みごと欠き取り、外側に肩を残す。"""
    f = oval(R) - Pos(0, -50) * Rectangle(2 * W, 100)
    f -= Pos(WALL_X - W / 2, SEAT_Z0 + W / 2) * Rectangle(W, W)

    def at(face, test):
        return [v for v in face.vertices() if test(v.X, v.Y)]
    f = fillet(at(f, lambda x, z: abs(x - WALL_X) < .01 and z > SEAT_Z0 + 1), 30)         # 肩の上の内側
    f = fillet(at(f, lambda x, z: abs(x - WALL_X) < .01 and abs(z - SEAT_Z0) < .01), 6)   # 肩の根元の隅
    return fillet(at(f, lambda x, z: x < -100 and abs(z - SEAT_Z0) < .01), 4)             # 欠き取り面の内側の縁


def layer(i):
    """右の脚の層。左はこれを左右反転する。"""
    s = Pos(0, LAYER_T / 2, 0) * extrude(Plane.XZ * outline(), LAYER_T)
    if i in (0, LAYERS - 1):
        # 前後の層は中実。外に見える縁をR4で丸める
        face = s.faces().filter_by(Axis.Y).sort_by(Axis.Y)[0 if i == 0 else -1]
        s = fillet([e for e in face.edges() if e.center().Z > 1], 4)
    else:
        for p in POCKETS:
            s -= pocket(*p)
        if i in BOLT_LAYERS:
            for x in BOLT_X:
                s -= Pos(x, 0, SEAT_Z0 - DECK - 5) * Cylinder(5.5, DECK + 10, align=MIN)  # M8 に対して遊びのある穴
                s -= Pos(x, 0, -5) * Cylinder(13, 155, align=MIN)                         # 下からレンチを入れる穴
    for side in (-1, 1):
        if 0 <= i + side < LAYERS:
            for x, z in DOWELS:   # 直径10mm、片側15mmのダボ穴
                s -= Pos(x, side * (LAYER_T / 2 - 7.5), z) * Rot(90, 0, 0) * Cylinder(5, 15)
    return Pos(0, layer_y(i), 0) * s


def layer_y(i):
    return (i - (LAYERS - 1) / 2) * LAYER_T


def seat():
    s = Box(SEAT_L, SEAT_W, SEAT_T)
    s = fillet(s.edges().filter_by(Axis.Z), 6)
    s = fillet(s.edges().group_by(Axis.Z)[-1], 4)
    s = chamfer(s.edges().group_by(Axis.Z)[0], 3)
    s = Pos(0, 0, SEAT_Z0 + SEAT_T / 2) * s
    for sign in (-1, 1):
        for x in BOLT_X:
            for i in BOLT_LAYERS:
                s -= Pos(sign * (LOG_X + x), layer_y(i), SEAT_Z0) * Cylinder(6, 35, align=MIN)  # 鬼目ナット M8 の下穴
    return s


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。X=長さ、Y=奥行（手前がマイナス）。層は手前から1〜6。"""
    out = {"seat": seat()}
    for i in range(LAYERS):
        s = Pos(LOG_X, 0, 0) * layer(i)
        out[f"log_r_{i + 1}"] = s
        out[f"log_l_{i + 1}"] = s.mirror(Plane.YZ)
    return out
