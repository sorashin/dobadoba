# Discord から Claude にサイトを運用させる — セットアップ手順

## 全体の流れ

```
Discord  /doba 依頼:「トップのキャッチコピーを〇〇に」
  │  （discord-bridge: Cloudflare Worker。署名・サーバー・チャンネル・ロールを確認）
  ▼
GitHub Issue（ラベル claude）
  │  claude.yml（main 側の定義で動く）
  ├─ sync-staging: 本番 → staging を同期（個人情報はマスク）
  └─ Claude Code: ブランチを作って変更・確認・push → Discord に「PR を作る」リンクとコスト
  ▼
人が PR を作る
  │  pr-check.yml: 型チェック・ビルド（シークレットなし）
  │  preview.yml : staging を同期 → PR の migration を staging に適用 → Pages のプレビュー
  ▼        → PR と Discord にプレビュー URL
人が merge
  │  deploy.yml（environment: production の承認待ち）
  └─ migration（本番 DB） → Cloudflare Pages → GAS（変わったときだけ） → Discord に結果
```

Claude が触れるのは「コード」「マスク済みの staging」だけ。本番の DB・GAS・Pages に反映するのは、
人が merge して承認したあとの deploy.yml だけ。

## 公開リポジトリとして運用する

このリポジトリは public にして、鍵は environment のシークレットで守る
（GitHub の無料プランで、environment のシークレット・main 限定・承認者がすべて使えるのは public のときだけ）。
ソースコードは見られてよいが、次のことは守る。

- **Issue・コメント・Actions のログは誰でも読める**。Discord の依頼文はそのまま Issue になるので、
  個人情報・お客さんの名前・取引の金額などは書かない（Discord の返事でも注意を出している）
- **外部の人は Claude を起動できない**: ラベル付けは triage 以上が必要、`@claude` コメントはオーナー・共同作業者だけが反応する
- **フォークからの PR には鍵を渡さない**: `pr-check.yml` はシークレットを使わず、`preview.yml` はこのリポジトリのブランチからの PR でしか動かない
- Settings → Actions → General → 「Fork pull request workflows from outside collaborators」を
  **Require approval for all external contributors** にする（外部の PR は承認するまでワークフローが動かない）
- 荒らしが気になるときは Settings → Moderation options → Interaction limits で、Issue へのコメントを共同作業者に限れる（最長6ヶ月）
- public にする前に、全ブランチの履歴に鍵が無いことを確認済み（2026-12-14）。README の検証用アカウントのパスワードは、
  本番で変更・停止しておく

## 鍵の置き場所（GitHub）

鍵は environment に分けて置き、**どの environment も「main ブランチからだけ使える」設定**にする
（Settings → Environments → Deployment branches and tags → Selected branches → `main`）。
PR のブランチでワークフローを書き換えても、鍵に届かなくするため。

| 置き場所 | 名前 | 種類 | 中身 |
|---|---|---|---|
| リポジトリ | `DISCORD_WEBHOOK_URL` | secret | 通知を出すチャンネルの Webhook URL |
| リポジトリ | `DISCORD_BRIDGE_BOT` | variable | 中継用 GitHub App の bot 名（例 `dobadoba-discord[bot]`） |
| リポジトリ | `STAGING_SUPABASE_URL` | variable | staging の Project URL |
| リポジトリ | `SUPABASE_URL` / `SUPABASE_ANON_KEY` / `R2_*` | 既存 | そのまま |
| `ops` | `ANTHROPIC_FEDERATION_RULE_ID` | variable | Workload Identity Federation のルール ID（`fdrl_...`） |
| `ops` | `ANTHROPIC_ORGANIZATION_ID` | variable | Console の組織 ID（UUID） |
| `ops` | `ANTHROPIC_SERVICE_ACCOUNT_ID` | variable | サービスアカウント ID（`svac_...`） |
| `ops` | `ANTHROPIC_API_KEY` | secret | 予備。WIF が使えないときだけ入れる |
| `ops` | `STAGING_DB_URL` | secret | staging の接続 URL（postgres ロール・Session pooler） |
| `ops` | `STAGING_SUPABASE_ANON_KEY` | secret | staging の anon キー |
| `ops` | `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID` | secret | プレビューのデプロイ用 |
| `staging-sync` | `PROD_READONLY_DB_URL` | secret | 本番の接続 URL（`staging_sync_reader` ロール・Session pooler） |
| `staging-sync` | `STAGING_DB_URL` | secret | `ops` と同じ値 |
| `staging-sync` | `STAGING_TEST_PASSWORD` | secret | staging のテスト用ログインのパスワード |
| `production` | `PROD_DB_URL` | secret | 本番の接続 URL（postgres ロール・Session pooler）。migration 用 |
| `production` | `CLASPRC_JSON` | secret | clasp の認証情報（後述） |
| `production` | `GAS_SCRIPT_ID` / `GAS_DEPLOYMENT_ID` | variable | Apps Script のスクリプト ID / ウェブアプリのデプロイ ID |
| `production` | `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID` | secret | いまリポジトリにあるものを移すなら、ここと `ops` の両方に |

`production` には **Required reviewers（承認者）** を設定する。merge しても、承認するまで本番に出ない。

> 接続 URL は Supabase の Connect → **Session pooler** のものを使う（GitHub Actions は IPv6 の直接接続に届かないため）。
> ユーザー名は `ロール名.プロジェクトref` の形になる（例 `staging_sync_reader.abcdefghijklmnopqrst`）。

## 手順

### 1. Claude API（Anthropic Console）

1. Console で組織を作る（Admin API は個人アカウントでは使えない）
2. Settings → Workspaces で「dobadoba」workspace を作り、**月の利用上限（spend limit）** を設定
3. Settings → Workload identity → Connect workload → **GitHub Actions** で、鍵を保存しない接続を作る
   - 組織 `sorashin`（数値 ID `8075240`）、リポジトリ `dobadoba`、ref `refs/heads/main`
   - 詳細な一致オプションの subject: `repo:sorashin/dobadoba:environment:ops`
   - workspace は dobadoba だけ、新しいサービスアカウントを作る
   - 最後のテスト画面は「完了」でよい。代わりに、出てきた3つの ID を `ops` の変数に入れて
     Actions → **Claude API connection test** を手動実行する（返事が出れば OK）
4. Billing で **auto-reload をオフ** にして、クレジットを購入（前払い。残高がゼロになると止まる）
   - クレジットは購入から1年で失効し、返金できない。数ヶ月分ずつ買うのがおすすめ
5. Settings → Admin keys で Admin API キーを作る → 中継 Worker の `ANTHROPIC_ADMIN_KEY`（残量の計算用。GitHub には置かない）
6. Claude の GitHub App をこのリポジトリにインストールする（`claude` → `/install-github-app`、または https://github.com/apps/claude ）

### 2. Supabase staging

1. 本番と同じリージョン（東京）で新しいプロジェクトを作る
2. SQL Editor で `website/supabase/staging-sync/init-staging.sql` を実行（「ここは staging」の目印。**本番では実行しない**）
3. Authentication → URL Configuration の Redirect URLs に `https://*.zaimoku-center.pages.dev/**` を追加
4. Connect → Session pooler の URL（postgres ロール）→ `STAGING_DB_URL`、Project URL → `STAGING_SUPABASE_URL`、
   anon キー → `STAGING_SUPABASE_ANON_KEY`
5. テスト用ログインのパスワードを決める → `STAGING_TEST_PASSWORD`

### 3. Supabase 本番

1. `website/supabase/staging-sync/prod-readonly-role.sql` のパスワードを書き換えて、本番の SQL Editor で実行
   （同期専用の読み取り専用ロール。書き込みは DB 側で拒否される）
2. Session pooler の URL をこのロールで作る → `staging-sync` の `PROD_READONLY_DB_URL`
3. postgres ロールの Session pooler URL → `production` の `PROD_DB_URL`（merge 後の migration 用）
4. 最初の1回は Actions → **Sync staging** → Run workflow で同期を試す（Summary に各テーブルの件数と、本番との乖離の警告が出る）

テーブルを足したら、手順 1 の SQL の後半（ポリシーを付ける部分）をもう一度実行する。

### 4. Cloudflare Pages（プレビューの環境変数）

Pages → zaimoku-center → Settings → Variables and secrets で **Preview** 環境に設定する（Production はそのまま）。

| 変数 | 値 |
|---|---|
| `DATA_MODE` | `supabase` |
| `SUPABASE_URL` / `SUPABASE_ANON_KEY` / `SUPABASE_SERVICE_ROLE_KEY` | **staging** のもの |
| `GAS_WEBHOOK_URL` | **空のまま**（プレビューから本物の通知メールが飛ばないように） |
| `R2_*` | アップロード先を分けたいときは staging 用のバケットとトークン |

### 5. GAS（clasp）

1. 手元で `npx @google/clasp@2.4.2 login` → できた `~/.clasprc.json` の中身 → `production` の `CLASPRC_JSON`
   - これは Google アカウントの Apps Script を操作できる強い権限。できれば GAS 専用の Google アカウントで
2. Apps Script のプロジェクトの設定 → スクリプト ID → `GAS_SCRIPT_ID`
3. デプロイ → デプロイを管理 → ウェブアプリのデプロイ ID → `GAS_DEPLOYMENT_ID`
4. **最初の CI 実行の前に**、Apps Script 側のコードがリポジトリの `website/scripts/gas/cart-request.gs` と同じか確認する
   （CI は Apps Script 側のファイルをリポジトリの内容で置き換える）
5. 動作確認したいときは Actions → Deploy to production → Run workflow で「GAS も更新する」にチェック

### 6. Discord 中継（discord-bridge）

**GitHub App（Issue を作る係）**

1. GitHub → Settings → Developer settings → GitHub Apps → New。Webhook はオフ
2. 権限は **Repository permissions → Issues: Read and write** だけ
3. 作ったら「Only on this account」でこのリポジトリにだけインストール
4. App ID、秘密鍵（Generate a private key で落ちてくる .pem）、Installation ID（インストール後の URL の末尾の数字）を控える
5. bot 名（`アプリのslug[bot]`）→ リポジトリ変数 `DISCORD_BRIDGE_BOT`
6. リポジトリにラベル `claude` を作っておく

**Discord**

1. https://discord.com/developers/applications で New Application → Application ID と Public Key を控える
2. Bot タブで Bot Token を発行（コマンド登録にだけ使う。Worker には入れない）
3. OAuth2 → URL Generator で `applications.commands` を選んでサーバーに追加
4. 通知用チャンネルの設定 → 連携サービス → ウェブフックを作る → URL を `DISCORD_WEBHOOK_URL`（GitHub と Worker の両方）
5. 開発者モードをオンにして、サーバー・チャンネル・ロールの ID をコピー

**Worker をデプロイ**

```bash
cd discord-bridge
npm ci
npx wrangler kv namespace create CREDIT_KV     # 出てきた id を wrangler.toml に書く
# wrangler.toml の [vars] に サーバー / チャンネル / ロールの ID を書く
npx wrangler secret put DISCORD_PUBLIC_KEY
npx wrangler secret put DISCORD_APP_ID
npx wrangler secret put DISCORD_WEBHOOK_URL
npx wrangler secret put GITHUB_APP_ID
npx wrangler secret put GITHUB_INSTALLATION_ID
npx wrangler secret put GITHUB_APP_PRIVATE_KEY < ~/Downloads/xxxx.private-key.pem
npx wrangler secret put ANTHROPIC_ADMIN_KEY
npx wrangler deploy                             # 出てきた URL を控える

DISCORD_APP_ID=... DISCORD_BOT_TOKEN=... DISCORD_GUILD_ID=... npm run register-commands
```

最後に Discord の Developer Portal → General Information → **Interactions Endpoint URL** に Worker の URL を入れて保存
（Discord が署名付きの確認を送ってくるので、通れば保存できる）。

### 7. main のブランチ保護

Settings → Branches（または Rules）で main に

- PR を必須にする（直接 push させない）
- ステータスチェック `check`（PR check）を必須にする

### 8. 試運転

1. Discord で `/doba-credit set 金額:<Console の Billing に出ている残高>` → 基準を登録
2. `/doba-credit show` → 残量が出ることを確認（毎朝 8:00 にも投稿される）
3. `/doba 依頼:README の誤字を直して` のような小さい依頼で、Issue → 作業 → PR → プレビュー → merge → 承認 → 本番 の一周を確認

## 使い方（チーム向け）

- `/doba 依頼:<内容>` … 変更の依頼。終わると Discord に「PR を作る」リンクが来る
- PR を作るとプレビュー URL が来る。直してほしいところは PR に `@claude 〇〇を直して` とコメント
- merge して承認すると本番に出る
- `/doba-credit show` … API クレジットの残量（概算）。買い足したら管理者が `/doba-credit add 金額:<USD>`

## 制約

- staging は1つなので、作業とプレビューは1本ずつ順番に動く。待ちが重なると古い待ちが GitHub に取り消されることがあり、
  そのときは Discord に「再依頼してください」と出る（Issue に `@claude` とコメントすれば再実行）
- 同期のたびに staging は作り直されるので、まだ merge していない PR の migration は消える（その PR のプレビューは、
  PR に push し直すと作り直される）
- クレジット残量は「基準残高 + 購入 − 利用額」の概算。日単位で集計するため少なめに出る。正確な額は Console の Billing で
- プレビューのジョブでは PR のコードをビルドする。PR を作る前に、変更内容（特に `package.json` やスクリプト）を一度見ておく
