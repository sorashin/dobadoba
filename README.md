# ドバドバ（dobadoba.jp）

| ディレクトリ | 内容 |
|---|---|
| [`website/`](website/README.md) | サイト本体（Astro + Supabase + Cloudflare Pages）、GAS |
| [`marketing/furniture-loop/`](marketing/furniture-loop/README.md) | Instagram 用の家具案を作り続けるエージェント |
| [`discord-bridge/`](discord-bridge/README.md) | Discord からの依頼を GitHub Issue にする Worker |
| [`docs/`](docs/ops-agent-setup.md) | 運用の手順書 |

サイトを動かすときは `website/` に移動します。

```bash
cd website
yarn install
yarn dev
```

`main` に merge すると、`website/` に変更があるときだけ本番に反映されます。
