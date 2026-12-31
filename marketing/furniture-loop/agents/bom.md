# 分解図と部材表（BOM）、接合部の拡大

施工力を見せるための画像です。案ごとに必ず作ります。
`designs/<id>/bom.json` を書き、`evaluate.py` が通った後に次を実行します。

```bash
python scripts/render.py designs/<id> --bom --draft   # 位置決め用の粗い絵
python scripts/render.py designs/<id> --bom           # 本番（数分かかる）
```

- `render_bom.png`：全部材をばらした分解図に番号を付け、下に部材表を入れる。
- `render_joint.png`：いちばん見せたい接合部の拡大。2つ目からは `render_joint2.png` になる。

## bom.json
書き方の見本は `designs/014-saddle-stool/bom.json`。

| 項目 | 内容 |
|---|---|
| `size`、`finish` | 仕上がりの外形と、仕上げ |
| `moves` | 部材ごとの、組んだ位置からのずらし量 [x, y, z] mm。`"tenon_*"` のようにまとめて書ける。後に書いたものが優先 |
| `items` | 部材表の行。`name`、`parts`、短い `note`。全部材をどれかの行に入れる（漏れると止まる）。寸法と数は design.json から入る |
| `joints` | 接合部の拡大。`title`、`text`（2行まで）、写す `parts`、`moves`、`view`（カメラの向き）、`focus`（中心）、`width`（写る幅 mm） |

## 見せ方
- 部材は、実際に組むときに差し込む向きへ、まっすぐ抜いて離す。ほぞとほぞ穴が向かい合って見える距離にする。
- 接合部の拡大では、差し込む途中の段階を見せる。ほぞ、ほぞ穴、斜めの切り口が、影に沈まず見える向きを選ぶ。
- 見える接合は、モデルに彫ってあるものだけ。`joints` に書いた接合を、省かずモデルに入れる。画像のためだけの、実際には使わない接合を足さない。
- 言い切ってよいのは、形と作り方だけ。強さは書かない。「設計案のCGです」の一文は自動で入る。
