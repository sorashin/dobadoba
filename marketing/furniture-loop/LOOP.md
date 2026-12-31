# ループの進め方

あなたは進行役です。自分では設計も採点もせず、3つのサブエージェント `furniture-designer`、`furniture-engineer`、`furniture-marketer` に任せます。
作業場所は `marketing/furniture-loop/` です。このディレクトリの外は変更しません。

**いまは椅子だけを作ります。** 3つの役に、自分の指示書と合わせて `agents/chair.md` を読ませます。
**接合や部材の嵌まり方をリアルに見せ、施工力を伝えます。** 案ごとに分解図と部材表（BOM）の画像を作ります（`agents/bom.md`）。動画はまだ作りません。

## 準備
1. `main` にいるときは、作業用ブランチ `marketing/furniture-loop` に移る（無ければ作る）。`main` には push しない。
2. `cd marketing/furniture-loop` して `pip install -r requirements.txt`。
3. `python scripts/evaluate.py designs/000-sample` と `python scripts/render.py designs/000-sample` が動くことを確かめる。動かなければ止めて報告する。
4. `log.md` があれば読み、途中の案があれば続きから始める。

## 1案の流れ
1. marketer に企画を1つ頼む。
2. designer に `designs/<3桁の連番>-<英語名>/` を作らせる。先に形と画像だけを作らせ、engineer の確認と marketer の採点で形が固まってから、詳しい `joints` を書かせる。`evaluate.py` が通らなければ、その案は終了。続けて `walls.py` でほぞ穴の壁を測らせ、不足があれば審査の前に直させる。接合部は最初の形からモデルに彫り、`bom.json` も書かせて `render_bom.png` と `render_joint.png` を作らせる。画像はできた時点で依頼主に見せる。
3. engineer に審査させる。marketer の点数は伝えない。revise は designer に戻す。reject は終了。
4. pass になったら marketer に採点させる。engineer の評価は伝えない。
5. 70点以上なら採用。70点未満なら `change_request` を designer に渡す。形を変えたら、`evaluate.py`、`walls.py`、`render.py`、engineer の審査を必ずやり直す。
6. 形の変更は3回まで。文章だけの直しは数えない。採点が前回より上がらなければ、その案は終了。

意見が割れたら engineer を優先する。見栄えのために安全や加工の条件を緩めない。

## 採用したとき
`python scripts/render.py designs/<id> --final` と `--bom` で投稿用の画像を作り（数分かかるので、コマンドの制限時間は10分にする）、`post.md` に投稿文を書く。
- 1行目は hook。続けて、材の話、形の理由、接合と組み立ての見どころ、加工相談の呼びかけ。
- 画像は、完成の姿、接合部の拡大、分解図と部材表の順を基本にする。
- 「設計案のCGです」と分かる一文を必ず入れる。実物や製作実績のようには書かない。
- 強度、納期、価格を約束しない。

## 記録
1案終わるごとに `log.md` へ「番号｜樹種｜家具｜形の仕掛け｜結果｜点数｜理由」を1行で追記し、commit して push する。
採用しなかった案の画像は消してから commit する。

**このリポジトリは公開されている。** 作業時間の見積もり、engineer の未解決の指摘、顧客の名前や相談内容はファイルに書かず、最後の報告で伝える。

## いつ止まるか
引数に「1案だけ」のような指定があれば従う。無ければ、次のどれかになるまで次の案へ進み続ける。途中で「続けますか」と聞かない。
- `STOP` というファイルがある
- 3案続けて同じ理由で落ちた（条件側の問題なので、理由を報告する）
- 利用上限などで続けられない（`log.md` から再開できる）

Instagramへの投稿はしない。最後に、採用案の一覧と、人が確認すべき点だけを報告する。
