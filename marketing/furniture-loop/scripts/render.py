"""python scripts/render.py designs/<id> [--final] [--back]  -> render_main.png, render_front.png
先に evaluate.py を実行しておくこと。--final は投稿用の画質（1080x1350）。
--back を付けると、斜め後ろからの render_back.png も作る。"""
import json, sys
from pathlib import Path
import bpy, yaml
from mathutils import Matrix, Vector

ROOT = Path(__file__).resolve().parent.parent
d = Path(sys.argv[1]).resolve()
final = "--final" in sys.argv
back = "--back" in sys.argv
info = json.loads((d / "design.json").read_text(encoding="utf-8"))["parts"]
species = yaml.safe_load(open(ROOT / "config/species.yaml", encoding="utf-8"))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

def rgb(h):  # sRGB -> linear
    return tuple(((c / 12.92) if c <= .04045 else ((c + .055) / 1.055) ** 2.4)
                 for c in (int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))) + (1,)

def material(name, base, rough=.9):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = base; b.inputs["Roughness"].default_value = rough
    return m, b

def wood(name, colors, grain, width, seed, direction=None, joint=None):
    """grain 方向に伸びた木目。width 方向に約90mmごとに色が変わり、巾接ぎの継ぎ目に見える。
    direction を渡すと、木目を軸ではなくその向きに合わせる。
    joint を渡すと、90mmごとではなく、指定した面の位置だけで色が変わる。"""
    m, bsdf = material(name, (1, 1, 1, 1), .55)
    t = m.node_tree; N, link = t.nodes.new, t.links.new
    def math_(op, a, b=0.0):
        n = N("ShaderNodeMath"); n.operation = op
        for s, v in zip(n.inputs, (a, b)):
            if isinstance(v, (int, float)): s.default_value = v
            else: link(v, s)
        return n.outputs[0]
    sep = N("ShaderNodeSeparateXYZ"); co = N("ShaderNodeTexCoord").outputs["Object"]
    if direction is None: link(co, sep.inputs[0])
    else:
        axis = Vector([float(k == grain) for k in range(3)])
        rot = Vector(direction).normalized().rotation_difference(axis).to_matrix()
        c = N("ShaderNodeCombineXYZ"); link(c.outputs[0], sep.inputs[0])
        for k in range(3):   # 木目の向きが grain の軸に重なるように、座標を回す
            dot = N("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
            link(co, dot.inputs[0]); dot.inputs[1].default_value = rot[k]; link(dot.outputs["Value"], c.inputs[k])
    thick = ({0, 1, 2} - {grain, width}).pop()
    g, w, h = (sep.outputs[i] for i in (grain, width, thick))
    strip = math_("FLOOR", math_("DIVIDE", math_("ADD", w, 5.013), .09))
    if joint:   # 座標と向きの内積が at（mm）を超えるごとに、次の板になる
        dot = N("ShaderNodeVectorMath"); dot.operation = "DOT_PRODUCT"
        link(co, dot.inputs[0]); dot.inputs[1].default_value = joint["normal"]
        strip = 0
        for a in joint["at"]: strip = math_("ADD", strip, math_("GREATER_THAN", dot.outputs["Value"], a / 1000))
    rnd = N("ShaderNodeTexWhiteNoise"); rnd.noise_dimensions = "1D"
    link(math_("ADD", strip, seed * 17.3), rnd.inputs["W"])
    def noise(sg, sw, detail, dist):
        c = N("ShaderNodeCombineXYZ")
        link(math_("ADD", math_("MULTIPLY", g, sg), math_("MULTIPLY", rnd.outputs["Value"], 40)), c.inputs[0])
        link(math_("MULTIPLY", w, sw), c.inputs[1]); link(math_("MULTIPLY", h, sw), c.inputs[2])
        n = N("ShaderNodeTexNoise"); link(c.outputs[0], n.inputs["Vector"])
        n.inputs["Scale"].default_value = 1; n.inputs["Detail"].default_value = detail
        n.inputs["Distortion"].default_value = dist
        return n.outputs[0]
    rings = math_("PINGPONG", math_("MULTIPLY", noise(.9, 9, 2, .3), 9), 1)   # 年輪
    fiber = noise(6, 420, 3, 0)                                               # 細かい繊維
    mix = math_("ADD", math_("MULTIPLY", rings, .5), math_("MULTIPLY", fiber, .35))
    mix = math_("ADD", mix, math_("MULTIPLY", math_("SUBTRACT", rnd.outputs["Value"], .5), .3))
    ramp = N("ShaderNodeValToRGB"); link(mix, ramp.inputs[0])
    e = ramp.color_ramp.elements
    e[0].position, e[0].color, e[1].position, e[1].color = .1, rgb(colors[0]), .95, rgb(colors[1])
    link(ramp.outputs[0], bsdf.inputs["Base Color"])
    bump = N("ShaderNodeBump"); bump.inputs["Strength"].default_value = .08; bump.inputs["Distance"].default_value = .001
    link(fiber, bump.inputs["Height"]); link(bump.outputs[0], bsdf.inputs["Normal"])
    return m

pts = []
for i, (n, p) in enumerate(info.items()):
    bpy.ops.wm.stl_import(filepath=str(d / ".parts" / f"{n}.stl"), global_scale=.001)
    o = bpy.context.object
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)  # 座標をメートルに
    size = [max(v.co[k] for v in o.data.vertices) - min(v.co[k] for v in o.data.vertices) for k in range(3)]
    L, W, _ = (x / 1000 for x in p["size_mm"])
    # 木目の向き。斜めの部材は design.json の "grain": "x" などで指定できる。
    # はぎ目の位置を決めた部材は "glue_line": {"normal": [x, y, z], "at": [mm, ...]} を足す（描画にだけ使う）
    # 軸からずれるときは "grain_dir": [x, y, z] で実際の木取りの向きを足す（描画にだけ使う）
    grain = "xyz".index(p["grain"]) if "grain" in p else min(range(3), key=lambda k: abs(size[k] - L))
    width = min((k for k in range(3) if k != grain), key=lambda k: abs(size[k] - W))
    o.data.materials.append(wood(n, species[p["species"]]["colors"], grain, width, i + 1, p.get("grain_dir"), p.get("glue_line")))
    b = o.modifiers.new("edge", "BEVEL"); b.width = .0015; b.segments = 2; b.limit_method = "ANGLE"
    pts += [o.matrix_world @ v.co for v in o.data.vertices]
lo = Vector(min(p[k] for p in pts) for k in range(3)); hi = Vector(max(p[k] for p in pts) for k in range(3))
mid, R = (lo + hi) / 2, (hi - lo).length

# 床と壁
floor, _ = material("floor", rgb("#cfc8bc")); wall, _ = material("wall", rgb("#e4dfd5"))
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, lo.z)); bpy.context.object.data.materials.append(floor)
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, hi.y + .45 * R, 0), rotation=(1.5708, 0, 0)); bpy.context.object.data.materials.append(wall)
backdrop = [bpy.context.object]
# 左の窓からの光と、弱い環境光
bpy.ops.object.light_add(type="AREA", location=mid + Vector((-1.5, -1.1, 1.5)) * R)
l = bpy.context.object; backdrop.append(l); l.data.size = 1.0 * R; l.data.energy = 95 * R * R; l.data.color = (1, .95, .88)
l.rotation_euler = (mid - l.location).to_track_quat("-Z", "Y").to_euler()
sc.world = bpy.data.worlds.new("w"); sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (.8, .87, 1, 1)
sc.world.node_tree.nodes["Background"].inputs[1].default_value = .35

sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"
sc.cycles.samples = 64 if final else 32; sc.cycles.use_denoising = True
sc.render.resolution_x, sc.render.resolution_y = (1080, 1350) if final else (720, 900)
sc.view_settings.view_transform = "AgX"; sc.view_settings.look = "AgX - Medium High Contrast"
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.lens = 60
views = {"main": (.75, -1.3, .55), "front": (0, -1, .1)}
if back: views["back"] = (.95, 1.2, .5)
for name, v in views.items():
    if name == "back":   # 壁と光を家具のまわりで半回転させ、前からと同じ写り方にする
        bpy.context.view_layer.update()
        turn = Matrix.Translation(mid) @ Matrix.Rotation(3.14159265, 4, "Z") @ Matrix.Translation(-mid)
        for o in backdrop: o.matrix_world = turn @ o.matrix_world
    v = Vector(v).normalized()
    cam.rotation_euler = (-v).to_track_quat("-Z", "Y").to_euler(); bpy.context.view_layer.update()
    loc, _ = cam.camera_fit_coords(bpy.context.evaluated_depsgraph_get(), [c for p in pts for c in p])
    cam.location = loc + v * .22 * (loc - mid).length
    sc.render.filepath = str(d / f"render_{name}.png"); bpy.ops.render.render(write_still=True)
