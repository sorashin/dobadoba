# 家具案ループ

ドバドバの加工相談を増やすために、Instagram に載せる家具案を作り続けるエージェントです。

| 役 | 担当 | 指示 |
|---|---|---|
| designer | 巾接ぎ材で家具をモデリングし、指摘を直す | `agents/designer.md` |
| engineer | 接合、木の動き、加工、組立を審査する | `agents/engineer.md` |
| marketer | 企画を出し、画像だけを見て採点する | `agents/marketer.md` |

進め方は `LOOP.md`、材料と加工の条件は `config/` にあります。

## 使い方
リポジトリのルートで Claude Code を開き、次を実行します。

```
/furniture-loop 1案だけ
/furniture-loop
/furniture-loop クリの厚板を使った玄関の家具
```

止めるときは `marketing/furniture-loop/STOP` を作ります。次に実行すると `log.md` の続きから始まります。

## 手元で1案だけ確かめる
```bash
cd marketing/furniture-loop
pip install -r requirements.txt
python scripts/evaluate.py designs/000-sample
python scripts/render.py designs/000-sample --final
```

## 注意
- 強度は概算で、接合部は計算していません。受注の前に人が確認してください。
- このリポジトリは公開されています。採用前の案も、push した時点で誰でも見られます。
- 投稿後は `results/instagram.csv` に数字を書くと、次の企画に反映されます。顧客の名前や相談内容は書かないでください。
