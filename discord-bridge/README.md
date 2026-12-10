# discord-bridge

Discord のスラッシュコマンドを受けて GitHub に Issue を作る Cloudflare Worker。
Claude API のクレジット残量（概算）も毎朝 Discord に投稿する。

- `/doba 依頼:<内容>` → Issue（ラベル `claude`）→ `.github/workflows/claude.yml` が動く
- `/doba-credit show | set | add` → クレジット残量

セットアップは [docs/ops-agent-setup.md](../docs/ops-agent-setup.md) の「6. Discord 中継」を参照。

```bash
npm ci
npm run typecheck
npm test          # fetch をモックしたテスト（署名検証・JWT・Issue 作成・権限・残量計算）
npx wrangler deploy
```

## 安全のための決まりごと

- Discord からのリクエストは Ed25519 署名を確かめ、決めたサーバー・チャンネル・ロール以外は断る
- GitHub は App のインストールトークン（このリポジトリの Issues 書き込みだけ・1時間で失効）で操作する
- Bot Token は Worker に入れない（コマンド登録のときに手元で使うだけ）
- Admin API キーは残量の計算にだけ使う。GitHub には置かない
