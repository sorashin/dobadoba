# 伊那森林素材センター ドバドバ（dobadoba.jp）

地域材・不採算木材を3Dスキャンで「一本ずつの価値」として可視化し、取引につなげるマーケットプレイス。
出品者（材木屋・製材所・森林組合）が回せる3Dモデルと写真で在庫を出品し、買い手（木工職人・家具作家・建築家・DIYユーザー）が探して購入リクエストを送る。

- **一覧** `/` — カードグリッド＋マップ、絞り込み・ソート。地図には地域材を使った場所のピンも表示
- **詳細** `/items/[id]` — 3Dビューア、スペック表、出品者カード、所在地ミニマップ、関連在庫、購入リクエスト
- **出品** `/sell` — 出品フォーム（3Dモデル任意・写真3枠）
- **出品管理** `/sell/manage`・`/sell/edit/[id]` — 在庫の更新・ステータス変更・編集・複製・削除
- **事業者情報** `/sell/profile` — 屋号・所在地・紹介文などの編集
- **運営用** `/admin/sellers`・`/admin/places`
- **欲しい材の問い合わせ** `/wanted`
- **お気に入り** `/favorites`、**ログイン** `/login`

## ローカルで動かす

DB を使わない mock モードで動きます（データはメモリ上だけ）。

```bash
yarn install
cp .env.example .env   # DATA_MODE=mock のまま
yarn seed:images       # 木目調のプレースホルダ画像を生成（初回のみ）
yarn dev               # http://localhost:4321
```

`/login` で、買い手・出品者・運営のデモユーザーを切り替えられます。

```bash
yarn check   # 型チェック
yarn build   # ビルド
```

## 変更の依頼

チームは Discord の `/doba` で変更を依頼できます。仕組みとセットアップは [docs/ops-agent-setup.md](docs/ops-agent-setup.md)、
Claude の作業ルールは [CLAUDE.md](CLAUDE.md)。
