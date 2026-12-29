"""python scripts/evaluate.py designs/<id>  -> report.json、model.step、描画用の .parts/ を出力。不合格なら終了コード1。"""
import importlib.util, itertools, json, math, sys
from pathlib import Path
import yaml
from build123d import Compound, export_step, export_stl

ROOT = Path(__file__).resolve().parent.parent
d = Path(sys.argv[1]).resolve()
shop = yaml.safe_load(open(ROOT / "config/shop.yaml", encoding="utf-8"))
species = yaml.safe_load(open(ROOT / "config/species.yaml", encoding="utf-8"))
meta = json.loads((d / "design.json").read_text(encoding="utf-8"))
spec = importlib.util.spec_from_file_location("model", d / "model.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
solids = m.parts()
info = meta["parts"]
fails, notes = [], []
if set(solids) != set(info):
    sys.exit(f"model.py と design.json の部材名が違います: {sorted(set(solids) ^ set(info))}")

# 1. 部材が巾接ぎ材と機械に収まるか。材料費と重量も出す
mass, moment, yen, used = 0.0, [0.0, 0.0, 0.0], 0.0, {}
pan = shop["panel"]
for n, p in info.items():
    s = species.get(p["species"])
    if s is None:
        sys.exit(f"{n}: 樹種 {p['species']} が species.yaml にありません")
    L, W, T = p["size_mm"]  # 長さ（繊維方向）・幅・厚み
    bb = solids[n].bounding_box().size
    got, want = sorted([bb.X, bb.Y, bb.Z]), sorted([L, W, T])
    if not p.get("angled") and any(abs(a - b) > 1 for a, b in zip(got, want)):
        fails.append(f"{n}: モデルの寸法 {[round(x) for x in got]} と部材表 {want} が不一致")
    if solids[n].volume > L * W * T * 1.001:
        fails.append(f"{n}: 体積が部材表の寸法を超える")
    if L > pan["max_length_mm"] or W > pan["max_width_mm"] or T > pan["max_thickness_mm"]:
        fails.append(f"{n}: {L}x{W}x{T}mm は巾接ぎ材1枚から取れない")
    if T < shop["min_thickness_mm"]:
        fails.append(f"{n}: 厚み {T}mm は薄すぎる")
    if W < pan["min_width_mm"]:
        notes.append(f"{n}: 幅 {W}mm は広い材からの挽き割り")
    if p.get("cnc") and shop["cnc_max_mm"] and any(a > b for a, b in zip((L, W, T), shop["cnc_max_mm"])):
        fails.append(f"{n}: CNCの加工範囲を超える")
    rough = math.prod(a + b for a, b in zip((L, W, T), shop["allowance_mm"])) / 1e9
    yen += rough * s["yen_per_m3"]
    used[p["species"]] = round(used.get(p["species"], 0) + rough, 4)
    kg = solids[n].volume / 1000 * s["density"] / 1000
    c = solids[n].center(); mass += kg
    for i, v in enumerate((c.X, c.Y, c.Z)): moment[i] += v * kg
    # 2. たわみ（両端支持・等分布荷重の概算）
    if "load_kg" in p:
        span, w = p["span_mm"], p["load_kg"] * 9.81 / p["span_mm"]
        defl = 5 * w * span**4 / (384 * s["E"] * 1000 * W * T**3 / 12)
        lim = span / shop["deflection_ratio"]
        notes.append(f"{n}: たわみ {defl:.2f}mm / 許容 {lim:.2f}mm")
        if defl > lim: fails.append(f"{n}: たわみ超過 {defl:.2f}mm > {lim:.2f}mm")

# 3. 部材どうしの干渉
for a, b in itertools.combinations(solids, 2):
    x = solids[a] & solids[b]
    v = sum(s.volume for s in x.solids()) if x else 0
    if v > 1: fails.append(f"干渉: {a} と {b}（{v:.0f}mm3）")

# 4. 転倒（床に接する部材の外形と重心から）
boxes = [s.bounding_box() for s in solids.values()]
z0 = min(b.min.Z for b in boxes); foot = [b for b in boxes if b.min.Z < z0 + 1]
cg = [v / mass for v in moment]
edge = min(cg[0] - min(b.min.X for b in foot), max(b.max.X for b in foot) - cg[0],
           cg[1] - min(b.min.Y for b in foot), max(b.max.Y for b in foot) - cg[1])
tip = math.degrees(math.atan2(edge, cg[2] - z0))
if tip < shop["min_tip_angle_deg"]: fails.append(f"転倒しやすい（{tip:.1f}度）")

yen = round(yen)
if shop["max_material_yen"] and yen > shop["max_material_yen"]: fails.append(f"材料費 {yen}円 が上限超過")
if shop["max_mass_kg"] and mass > shop["max_mass_kg"]: fails.append(f"重量 {mass:.1f}kg が上限超過")

# 5. 書き出し（描画は render.py）
export_step(Compound(children=list(solids.values())), str(d / "model.step"))
out = d / ".parts"; out.mkdir(exist_ok=True)
for f in out.glob("*.stl"): f.unlink()
for n, s in solids.items(): export_stl(s, str(out / f"{n}.stl"), tolerance=0.1)

rep = {"pass": not fails, "fails": fails, "notes": notes, "tip_angle_deg": round(tip, 1),
       "mass_kg": round(mass, 1), "material_yen": yen, "wood_m3": used}
(d / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps(rep, ensure_ascii=False, indent=2))
sys.exit(bool(fails))
