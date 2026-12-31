"""ほぞ穴や溝のまわりに残る木の厚み（壁）を、部材の3Dデータから測る。evaluate.py の後に使う。
使い方: python scripts/walls.py designs/<id> [--all]
穴の内側の面だけを見る（面の向こうに、入っているほぞをはさんで、同じ部材の面が向かい合っている所）。
その面から木の中へまっすぐ進み、外へ抜けるまでの長さを壁とする。口の縁の丸みで薄くなる分は「最小」に、広い範囲の厚みは「下位1割」に出る。
判定は下位1割で行う。穴の底の残り、斜めの角、貼り合わせの面は見ていないので、断面図でも確かめる。"""
import json, math, pathlib, sys
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

NEAR, AREA = .6, 4        # 触れているとみなす距離（mm）、測る点1つあたりの面積（mm2）
d = pathlib.Path(sys.argv[1]); parts = json.loads((d / "design.json").read_text(encoding="utf-8"))["parts"]

mesh = {}
for n in parts:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.stl_import(filepath=str(d / ".parts" / f"{n}.stl")); m = bpy.context.object.data
    vs = [v.co.copy() for v in m.vertices]; fs = [tuple(p.vertices) for p in m.polygons]
    lo = [min(v[k] for v in vs) for k in range(3)]; hi = [max(v[k] for v in vs) for k in range(3)]
    mesh[n] = (vs, fs, BVHTree.FromPolygons(vs, fs), lo, hi)

def grain(n):
    p = parts[n]; lo, hi = mesh[n][3:]
    if p.get("board"): return Vector(p["board"]["along"]).normalized()
    if p.get("grain_dir"): return Vector(p["grain_dir"]).normalized()
    k = "xyz".index(p["grain"]) if "grain" in p else min(range(3), key=lambda i: abs(hi[i] - lo[i] - p["size_mm"][0]))
    return Vector([float(i == k) for i in range(3)])

def touch(b, p, nor):     # 点pが、部材bの向かい合う面に触れているか
    q, qn, _, _ = mesh[b][2].find_nearest(p, NEAR)
    return q is not None and qn.dot(nor) < -.8

bad = 0
for a in parts:
    vs, fs, tree, lo, hi = mesh[a]; g = grain(a); found = {}; rest = 0
    near = [b for b in parts if b != a and all(mesh[b][3][k] - NEAR < hi[k] and mesh[b][4][k] + NEAR > lo[k] for k in range(3))]
    for f in fs:
        A, B, C = (vs[i] for i in f); nor = (B - A).cross(C - A); area = nor.length / 2
        if area < 1e-6: continue
        nor.normalize(); mid = (A + B + C) / 3; r = max((v - mid).length for v in (A, B, C)) + NEAR
        hits = [b for b in near if all(mesh[b][3][k] - r < mid[k] < mesh[b][4][k] + r for k in range(3))]
        if not hits: continue
        rest += area; k = int(math.sqrt(rest / AREA))    # 細かい網では間引き、大きい三角形では中を分ける
        if not k: continue
        rest = 0; w = area / (k * k)
        for i in range(k):
            for j in range(k - i):
                p = A + (B - A) * ((i + 1 / 3) / k) + (C - A) * ((j + 1 / 3) / k)
                b = next((b for b in hits if touch(b, p, nor)), None)
                if not b: continue
                o, on, _, t = tree.ray_cast(p + nor * .05, nor, 160)     # 向かい側も同じ穴の面か
                if o is None or on.dot(nor) > -.7 or not (touch(b, o, on) or t < 1.5): continue
                e, en, _, t = tree.ray_cast(p - nor * .05, -nor)
                if e is None: continue
                other = next((c for c in near if c != b and touch(c, e, en)), None)
                kind = "穴どうし" if other else "木口まで" if abs(nor.dot(g)) > .7 else "壁"
                found.setdefault((b, kind, other), []).append((t, tuple(round(x) for x in p)))
    for (b, kind, other), w in sorted(found.items(), key=str):
        w.sort(); L = parts[a]["size_mm"][2]; low = w[len(w) // 10][0]
        need = {"木口まで": 12, "穴どうし": 5}.get(kind) or (max(9.5, .3 * L) if L < 35 else 11)
        if low < need or "--all" in sys.argv:
            bad += low < need
            print(f"{'不足' if low < need else ' 可 '} {a} の {b} の穴：{kind} 下位1割 {low:.1f}／最小 {w[0][0]:.1f}（下限 {need:.1f}）位置 {w[len(w) // 10][1]}" + (f" 相手 {other}" if other else ""))
print("合格" if not bad else f"{bad} か所が下限に足りない")
