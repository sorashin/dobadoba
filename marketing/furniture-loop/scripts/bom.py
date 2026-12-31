"""分解図と部材表（render_bom.png）、接合部の拡大（render_joint.png）。render.py --bom から呼ぶ。
bom.json の書き方は agents/bom.md。"""
import glob, unicodedata
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont

INK, GRAY = (52, 46, 40), (120, 111, 101)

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
    shoot(cam, bom.get("view", (.75, -1.3, .55)), corners(objs.values()), path, 1.34, (table - 190) / 2 / H)
    marks = []
    for i, (_, m) in enumerate(rows):
        a, c = max((seen(cam, objs[n], W, H) for n in m), key=lambda x: x[1])
        if a: marks.append([i, a])
        else: print(f"注意: {rows[i][0]['name']} は分解図で見えない")
    im = read(path)
    g = head(im, design["title"], [bom["size"], f"材：{species}　仕上げ：{bom['finish']}"])
    # 番号は左右の端に縦に並べ、線で部材につなぐ
    cx = sum(a[0] for _, a in marks) / len(marks)
    for left in (True, False):
        side = sorted((m for m in marks if (m[1][0] < cx) == left), key=lambda m: m[1][1]); y = 0
        for i, (x, py) in side:
            y = max(y + 58, py - 30); bx = 74 if left else W - 74
            g.line([(bx + (20 if left else -20), y), (x, py)], INK, 2); g.ellipse([x - 5, py - 5, x + 5, py + 5], INK)
            g.ellipse([bx - 20, y - 20, bx + 20, y + 20], (250, 247, 241), INK, 2)
            g.text((bx, y), str(i + 1), INK, font(21, True), "mm")
    top = H - table - 34; f, col = font(20), (56, 100, 420, 520, 770)
    for x, t in zip(col, ("", "部材", "数", "木取り寸法 mm（長さ×幅×厚み）", "")): g.text((x, top), t, GRAY, font(17))
    for i, (it, m) in enumerate(rows):
        y = top + 34 + step * i; g.line([(56, y - 6), (W - 56, y - 6)], (176, 167, 156), 1)
        s = " × ".join(f"{v:g}" for v in design["parts"][m[0]]["size_mm"])
        for x, t in zip(col, (str(i + 1), it["name"], str(len(m)), s)): g.text((x, y + 2), t, INK, f)
        g.text((W - 56, y + 4), it.get("note", ""), GRAY, font(17), "ra")
    g.text((56, H - 40), note, GRAY, font(16)); im.save(path)
    # 2. 接合部の拡大
    for i, j in enumerate(bom.get("joints", [])):
        show = members(j["parts"], objs)
        for n, o in objs.items(): o.hide_render = n not in show
        place(objs, j["moves"])
        c, w = Vector(j["focus"]) / 1000, j["width"] / 2000
        box = [c + Vector((x, y, z)) * w for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        path = d / ("render_joint.png" if i == 0 else f"render_joint{i + 1}.png")
        shoot(cam, j["view"], box, path, 1)
        im = read(path); g = head(im, j["title"], j["text"])
        g.text((56, H - 40), note, GRAY, font(16)); im.save(path)
