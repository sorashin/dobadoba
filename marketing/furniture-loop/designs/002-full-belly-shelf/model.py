from build123d import (Align, Axis, Box, Cylinder, Plane, Pos, RectangleRounded, Rot,
                       chamfer, fillet, loft)

# --- 変えどころ ---
W = 800                           # 全幅
SHELVES = ((190, 150), (615, 120), (1010, 90))   # 下の段から（上面の高さ, 中央の厚み）
END_T = 28                        # 棚板の端の厚み（全段共通）
SIDE_D = 330                      # 側板の奥行
SIDE_T = 45                       # 側板の厚み
LIP = 40                          # 一番上の棚板より上に出す側板の高さ
SETBACK = 5                       # 棚板を側板の前後の面から控える量
LAYERS = 4                        # 棚板1枚を奥行方向に分ける層の数

CLEAR = W - 2 * SIDE_T            # 側板の内側どうしの間隔
SHELF_D = SIDE_D - 2 * SETBACK
LAYER_T = SHELF_D / LAYERS
SIDE_H = SHELVES[-1][0] + LIP

# --- 通しほぞ（棚板の端に2枚、前後に並べる） ---
TENON_Y = (-85, 85)               # ほぞの中心
TENON_W = 90
TENON_T = 20                      # 端の厚み28mmの中央に取り、上下に4mmの胴付きを残す
FLARE = 1.5                       # くさびで外側へ開く量（上下それぞれ）
DOWEL_X = (-210, 210)             # 層の位置を合わせる木ダボ
MIN = (Align.CENTER, Align.CENTER, Align.MIN)


def tenon(y):
    """右側のほぞ。内側から外側へ上下に1.5mmずつ開く。棚板の上面を Z=0 とする。
    ほぞ穴も同じ形で彫る。角のR5は、ほぞ穴を彫るビットの半径。"""
    a = Plane(origin=(CLEAR / 2, y, -END_T / 2), x_dir=(0, 1, 0), z_dir=(1, 0, 0))
    return loft([a * RectangleRounded(TENON_W, TENON_T, 5),
                 a.offset(SIDE_T) * RectangleRounded(TENON_W, TENON_T + 2 * FLARE, 5)])


def shelf(mid_t):
    """上面は水平な平面、下面は中央が一番厚い1本の円弧。上面が Z=0。"""
    sag = mid_t - END_T
    r = ((CLEAR / 2) ** 2 + sag ** 2) / (2 * sag)
    s = Pos(0, 0, -mid_t) * Box(CLEAR, SHELF_D, mid_t, align=MIN)
    s &= Pos(0, 0, r - mid_t) * Rot(90, 0, 0) * Cylinder(r, SHELF_D + 20)
    top = s.faces().sort_by(Axis.Z)[-1]
    s = chamfer(top.edges().filter_by(Axis.X), 1.5)          # 上の縁は直線を見せる
    low = [e for e in s.edges() if e.length > CLEAR and abs(e.center().Y) > SHELF_D / 2 - 1]
    s = fillet(low, 4)                                        # 弧の前後の縁
    for y in TENON_Y:
        s += tenon(y)
        s += tenon(y).mirror(Plane.YZ)
    return s


def layers(mid_t):
    """棚板を奥行方向に4層に分ける。手前から1〜4。"""
    s, out = shelf(mid_t), []
    for i in range(LAYERS):
        y = (i - (LAYERS - 1) / 2) * LAYER_T
        a = s & (Pos(0, y, 0) * Box(W + 10, LAYER_T, 400))
        for side in (-1, 1):
            if 0 <= i + side < LAYERS:
                for x in DOWEL_X:                             # 直径10mm、片側15mmのダボ穴
                    a -= Pos(x, y + side * (LAYER_T / 2 - 7.5), -30) * Rot(90, 0, 0) * Cylinder(5, 15)
        out.append(a)
    return out


def side():
    """右の側板。左はこれを左右反転する。"""
    s = Box(SIDE_T, SIDE_D, SIDE_H, align=MIN)
    s = fillet(s.edges().filter_by(Axis.Z), 3)
    s = fillet(s.faces().sort_by(Axis.Z)[-1].edges(), 2)
    s = chamfer(s.faces().sort_by(Axis.Z)[0].edges(), 2)
    s -= Box(SIDE_T + 10, SIDE_D - 140, 4, align=MIN)         # 前後の70mmずつだけを床に着ける
    s = Pos((CLEAR + SIDE_T) / 2, 0, 0) * s
    for z, _ in SHELVES:
        for y in TENON_Y:
            s -= Pos(0, 0, z) * tenon(y)
    return s


def parts():
    """部材名 -> 立体。単位mm、床がZ=0。X=幅、Y=奥行（手前がマイナス）。
    shelf_段_層。段は下から1〜3、層は手前から1〜4。"""
    r = side()
    out = {"side_l": r.mirror(Plane.YZ), "side_r": r}
    for i, (z, mid_t) in enumerate(SHELVES):
        for k, a in enumerate(layers(mid_t)):
            out[f"shelf_{i + 1}_{k + 1}"] = Pos(0, 0, z) * a
    return out
