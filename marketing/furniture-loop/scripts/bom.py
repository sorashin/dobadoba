"""分解図と部材表（render_bom.png）、接合部の拡大（render_joint.png）。render.py --bom から呼ぶ。
bom.json の書き方は agents/bom.md。"""
import glob, itertools, unicodedata
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont

INK, GRAY = (52, 46, 40), (98, 89, 80)

def font(px, bold=False):
    w = "W6" if bold else "W3"
    for f in glob.glob("/System/Library/Fonts/*.ttc") + glob.glob("/usr/share/fonts/**/NotoSansCJK-*.ttc", recursive=True):
        n = unicodedata.normalize("NFC", f)
        if ("ヒラギノ角ゴシック " + w) in n or ("NotoSansCJK-" + ("Bold" if bold else "Regular")) in n:
            return ImageFont.truetype(f, px)
    raise SystemExit("日本語フォントが見つからない（ヒラギノ角ゴシックか Noto Sans CJK）")

def members(keys, names):   # "tenon_*" のように書ける
    return [n for n in names if any(n == k or (k.endswith("*") and n.startswith(k[:-1])) for k in keys)]

def place(objs, moves):
    for n, o in objs.items():
        o.location = (0, 0, 0)
        for k, v in moves.items():
            if members([k], [n]): o.location = Vector(v) / 1000
    bpy.context.view_layer.update()

def corners(objs):
    return [o.matrix_world @ v.co for o in objs for v in list(o.data.vertices)[::7]]

def shoot(cam, view, points, path, room, up=0.0):
    """points が入る位置から room 倍だけ下がって撮る。up は画面の中で上へずらす量（0〜1）"""
    v = Vector(view).normalized()
    cam.rotation_euler = (-v).to_track_quat("-Z", "Y").to_euler(); cam.data.shift_y = 0
    bpy.context.view_layer.update()
    loc, _ = cam.camera_fit_coords(bpy.context.evaluated_depsgraph_get(), [c for p in points for c in p])
    mid = sum(points, Vector()) / len(points)
    cam.location = loc + v * (room - 1) * (loc - mid).length; cam.data.shift_y = -up
    bpy.context.view_layer.update()
    bpy.context.scene.render.filepath = str(path); bpy.ops.render.render(write_still=True)

def seen(cam, o, W, H):
    """部材のうちカメラから見えている所の、画面の上でいちばん内側の点と、見えている広さ"""
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get(); eye = cam.matrix_world.translation
    u = [world_to_camera_view(sc, cam, o.matrix_world @ v.co) for v in list(o.data.vertices)[::3]]
    x0, x1, y0, y1 = (f(q[k] for q in u) for k in (0, 1) for f in (min, max)); n = 28; hit = set()
    fr = [cam.matrix_world @ c for c in cam.data.view_frame(scene=sc)]   # 右上、右下、左下、左上
    at = lambda i, j: (x0 + (x1 - x0) * (i + .5) / n, y0 + (y1 - y0) * (j + .5) / n)
    for i in range(n):
        for j in range(n):
            x, y = at(i, j); ray = fr[2] + (fr[1] - fr[2]) * x + (fr[3] - fr[2]) * y - eye
            ok, *_, ob, _ = sc.ray_cast(dg, eye, ray.normalized())
            if ok and ob.name == o.name: hit.add((i, j))
    if not hit: return None, 0
    c = [sum(a) / len(hit) for a in zip(*hit)]
    inner = {p for p in hit if all((p[0] + a, p[1] + b) in hit for a in (-1, 0, 1) for b in (-1, 0, 1))} or hit
    i, j = min(inner, key=lambda a: (a[0] - c[0]) ** 2 + (a[1] - c[1]) ** 2); x, y = at(i, j)
    return (x * W, (1 - y) * H), len(hit) * (x1 - x0) * (y1 - y0)

def swap(o, path):
    """接合の拡大だけで、部材の形を差し替える（切りそろえる前の楔など）。元の形を返す"""
    old = o.data; bpy.ops.wm.stl_import(filepath=str(path), global_scale=.001); t = bpy.context.object
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data = t.data; o.data.materials.append(old.materials[0]); bpy.data.objects.remove(t)
    return old

def owners(cam, objs, W, H, step=6):
    """画面を step ごとに区切り、そこに写っている部材の名前を返す"""
    sc = bpy.context.scene; dg = bpy.context.evaluated_depsgraph_get(); eye = cam.matrix_world.translation
    fr = [cam.matrix_world @ c for c in cam.data.view_frame(scene=sc)]; grid = {}
    for i in range(W // step):
        for j in range(H // step):
            ray = fr[3] + (fr[0] - fr[3]) * ((i + .5) * step / W) + (fr[2] - fr[3]) * ((j + .5) * step / H) - eye
            ok, *_, ob, _ = sc.ray_cast(dg, eye, ray.normalized())
            if ok and ob.name in objs: grid[i, j] = ob.name
    return grid

def head(im, title, lines):
    g = ImageDraw.Draw(im)
    g.text((56, 52), title, INK, font(40, True))
    for i, t in enumerate(lines): g.text((56, 112 + 30 * i), t, GRAY, font(20))
    return g

def sheet(d, design, bom, objs, cam, draft=False):
    sc = bpy.context.scene; sc.render.resolution_x, sc.render.resolution_y = 1080, 1350
    W, H = 1080, 1350
    if draft: sc.render.resolution_percentage, sc.cycles.samples = 50, 8
    read = lambda p: Image.open(p).convert("RGB").resize((W, H))
    species = "、".join(dict.fromkeys(p["species"] for p in design["parts"].values()))
    note = "設計案のCGです。実物の写真ではありません。"
    # 1. 分解図と部材表
    place(objs, bom["moves"])
    rows = [(it, members(it["parts"], objs)) for it in bom["items"]]
    lost = set(objs) - {n for _, m in rows for n in m}
    if lost: raise SystemExit(f"bom.json の items に無い部材: {sorted(lost)}")
    step = 40; table = 60 + step * (len(rows) + 1); path = d / "render_bom.png"
    shoot(cam, bom.get("view", (.75, -1.3, .55)), corners(objs.values()), path, 1.34, (table - 160) / 2 / H)
    marks, area = [], {}
    for i, (_, m) in enumerate(rows):
        a, c = max((seen(cam, objs[n], W, H) for n in m), key=lambda x: x[1])
        if a: marks.append((i, a)); area[i] = c * W * H / 28 ** 2   # 見えている広さ（画素）
        else: print(f"注意: {rows[i][0]['name']} は分解図で見えない")
    im = read(path)
    g = head(im, design["title"], [bom["size"], f"材：{species}　仕上げ：{bom['finish']}"])
    # 番号は左右の端に縦に並べ、線で部材につなぐ。左右の分け方と高さは、線がほかの部材を横切る長さがいちばん短いものを選ぶ
    grid = owners(cam, objs, W, H)
    def cross(i, p, q):
        n = 60; own = rows[i][1]
        hit = (grid.get((int((p[0] + (q[0] - p[0]) * t / n) // 6), int((p[1] + (q[1] - p[1]) * t / n) // 6))) for t in range(n))
        return sum(h is not None and h not in own for h in hit) / n * abs(q[0] - p[0])
    best = None
    for lefts in itertools.product((True, False), repeat=len(marks)):
        for rise in (-150, -110, -70, -30, 10, 50, 90):
            put, cost = [], 0
            for left in (True, False):
                y = 150 if left else 0   # 左上は題名の場所
                for (i, a), l in sorted(zip(marks, lefts), key=lambda m: m[0][1][1]):
                    if l != left: continue
                    y = max(y + 58, a[1] + rise); bx = 74 if left else W - 74
                    cost += cross(i, (bx, y), a) + .05 * abs(a[0] - bx) + .1 * abs(a[1] - y) + 1e4 * (y > H - table - 70)
                    put.append((i, a, left, bx, y))
            if best is None or cost < best[0]: best = cost, put
    for i, (x, py), left, bx, y in best[1]:
        if area[i] < 1500:   # 小さい部材は点で隠さず、線を手前で止める
            far = ((bx - x) ** 2 + (y - py) ** 2) ** .5; gap = area[i] ** .5 * .7 + 6
            x, py = x + (bx - x) / far * gap, py + (y - py) / far * gap
        else: g.ellipse([x - 5, py - 5, x + 5, py + 5], INK)
        g.line([(bx + (20 if left else -20), y), (x, py)], INK, 2)
        g.ellipse([bx - 20, y - 20, bx + 20, y + 20], (250, 247, 241), INK, 2)
        g.text((bx, y), str(i + 1), INK, font(21, True), "mm")
    top = H - table - 34; f, col = font(20), (56, 100, 420, 520, 770)
    for x, t in zip(col, ("", "部材", "数", "木取り寸法 mm（長さ×幅×厚み）", "")): g.text((x, top), t, GRAY, font(17))
    for i, (it, m) in enumerate(rows):
        y = top + 34 + step * i; g.line([(56, y - 6), (W - 56, y - 6)], (176, 167, 156), 1)
        s = " × ".join(f"{v:g}" for v in it.get("size", design["parts"][m[0]]["size_mm"]))
        for x, t in zip(col, (str(i + 1), it["name"], str(len(m)), s)): g.text((x, y + 2), t, INK, f)
        g.text((W - 56, y + 4), it.get("note", ""), GRAY, font(17), "ra")
    g.text((56, H - 40), note, GRAY, font(16)); im.save(path)
    # 2. 接合部の拡大
    for i, j in enumerate(bom.get("joints", [])):
        show = members(j["parts"], objs)
        for n, o in objs.items(): o.hide_render = n not in show
        place(objs, j["moves"]); old = {n: swap(objs[n], d / p) for n, p in j.get("swap", {}).items()}
        c, w = Vector(j["focus"]) / 1000, j["width"] / 2000
        box = [c + Vector((x, y, z)) * w for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        path = d / ("render_joint.png" if i == 0 else f"render_joint{i + 1}.png")
        shoot(cam, j["view"], box, path, 1)
        for n, m in old.items(): objs[n].data = m
        im = read(path); g = head(im, j["title"], j["text"])
        for a in j.get("arrows", []):   # 差し込む向きの矢印
            (ax, ay), (qx, qy) = ((q.x * W, (1 - q.y) * H) for q in (world_to_camera_view(sc, cam, Vector(p) / 1000) for p in a[:2]))
            n = ((qx - ax) ** 2 + (qy - ay) ** 2) ** .5; ux, uy = (qx - ax) / n, (qy - ay) / n
            g.line([(ax, ay), (qx - ux * 14, qy - uy * 14)], INK, 4)
            if len(a) > 2: g.text(((ax + qx) / 2, max(ay, qy) + 14), a[2], INK, font(22), "ma")
            g.polygon([(qx, qy), (qx - ux * 22 - uy * 9, qy - uy * 22 + ux * 9), (qx - ux * 22 + uy * 9, qy - uy * 22 - ux * 9)], INK)
        g.text((56, H - 40), note, GRAY, font(16)); im.save(path)
