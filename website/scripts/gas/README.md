# GAS: カートまとめ購入リクエスト受信

`cart-request.gs` は、サイトの `/api/cart-request`（`postCartRequestToWebhook`）から
POST される購入リクエストを受け取り、**スプレッドシートに蓄積**しつつ
**運営の指定アドレスへメール送信**する Google Apps Script の Web App です。

Resend やドメイン認証は不要（メールは GAS の `MailApp` が Google アカウントから送信）。

## データフロー

```
サイト /api/cart-request
   ↓ POST { token, buyerName, buyerId, items[], grandTotal, grandTotalLabel, message }
GAS Web App（doPost）
   ├─ スプレッドシートに 1材＝1行で追記
   └─ MailApp.sendEmail で運営へ通知（複数宛先可）

サイト /api/material-inquiry（欲しい材の問い合わせ）
   ↓ POST { token, type: 'material_inquiry', name, email, species, dimensions, ... }
GAS Web App（doPost）
   ├─ 別シート（既定 material_inquiries）に 1件＝1行で追記
   └─ 運営へ通知（入力されたアドレスへの自動返信はしない）
```

欲しい材の問い合わせはログインなしで送れるので、第三者のアドレスへメールを送らせる踏み台に
ならないよう自動返信を送らない。公開フォームの入力は、数式として解釈されないよう無害化してから
シートに書き込む。

## セットアップ手順

1. 蓄積したいスプレッドシートを開く → 拡張機能 → **Apps Script** でエディタを開く
   （スプレッドシートに紐づくスクリプトにすると `SpreadsheetApp.getActive()` が使える）
2. `cart-request.gs` の中身を全部貼り付ける
3. 左メニュー「プロジェクトの設定 → スクリプト プロパティ」で登録:

   | プロパティ名 | 値 | 必須 |
   |---|---|---|
   | `NOTIFY_EMAIL` | 運営の通知先メール。カンマ区切りで複数可（例 `a@x.com, b@y.com`） | 任意（未設定なら運営メールは送らず蓄積のみ） |
   | `SHARED_TOKEN` | サイトの `GAS_WEBHOOK_TOKEN` と同じ任意の文字列（簡易認証用） | 推奨 |
   | `SHEET_NAME` | 書き込み先シート名（既定 `purchase_requests`） | 任意 |
   | `INQUIRY_SHEET_NAME` | 欲しい材の問い合わせの書き込み先（既定 `material_inquiries`） | 任意 |
   | `SITE_NAME` | 購入者宛メールの差出名（既定 `伊那森林素材センター ドバドバ`） | 任意 |

   購入者宛の「リクエストを承りました」自動返信は、サイトのフォームで入力された
   購入者メール宛に送られる（`NOTIFY_EMAIL` の設定有無に依らない）。

4. 「デプロイ → 新しいデプロイ → 種類: **ウェブアプリ**」
   - 実行するユーザー: **自分**
   - アクセスできるユーザー: **全員**
     （Cloudflare Worker からの POST は Google ログイン Cookie を持たないため。
      代わりに `SHARED_TOKEN` で簡易認証する）
   - → 発行された **Web App URL** をコピー

5. Cloudflare Pages の環境変数（Settings → Variables and secrets、Type: Secret）に登録:

   | 環境変数 | 値 |
   |---|---|
   | `GAS_WEBHOOK_URL` | 手順4の Web App URL |
   | `GAS_WEBHOOK_TOKEN` | 手順3の `SHARED_TOKEN` と同じ値 |

6. 再デプロイ（main マージ or `npm run deploy`）で反映。

## 動作確認

- 環境変数 `GAS_WEBHOOK_URL` 未設定時、サイトは送信せず `console.log` スタブのみ
  （`[cart-webhook:stub] ...`）。
- 設定後、サイトのカートから購入リクエストを送ると、スプレッドシートに行が増え、
  `NOTIFY_EMAIL` 宛にメールが届く。

## コードを更新したとき

`cart-request.gs` を変更して main に merge すると、`.github/workflows/deploy.yml` が
`website/scripts/gas/deploy.sh`（clasp）で Apps Script に push し、**既存のウェブアプリのデプロイを新しいバージョンに差し替える**
（デプロイ ID が同じなので URL は変わらない）。`website/scripts/gas/` が変わったときだけ動く。

CI の設定（`CLASPRC_JSON` / `GAS_SCRIPT_ID` / `GAS_DEPLOYMENT_ID`）は
[docs/ops-agent-setup.md](../../docs/ops-agent-setup.md) の「5. GAS（clasp）」を参照。
設定する前は、これまでどおり Apps Script エディタに貼り直して、
「デプロイの管理」から既存デプロイを編集 → 新バージョンで再デプロイする。

- `appsscript.json`（マニフェスト）はリポジトリに置いていない。CI は Apps Script 側にあるものをそのまま使う
- CI は Apps Script 側のファイルをリポジトリの内容で置き換える。エディタで直接直した変更は、次の CI で消える
