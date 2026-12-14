#!/usr/bin/env bash
# Discord の Webhook に埋め込みメッセージを投稿する。
#
#   使い方: discord-notify.sh <タイトル> <本文> [色: ok|ng|info|warn]
#   必要な環境変数: DISCORD_WEBHOOK_URL（未設定なら何もしない）
#   任意: DISCORD_MENTION_USER_ID（依頼者へのメンション）
#
# 本文は Markdown（Discord の書式）。jq で JSON を組むので、本文に記号が入っても壊れない。
set -euo pipefail

title="${1:-}"
body="${2:-}"
kind="${3:-info}"

if [[ -z "${DISCORD_WEBHOOK_URL:-}" ]]; then
  echo "DISCORD_WEBHOOK_URL が未設定なので通知をスキップ"
  exit 0
fi

case "$kind" in
  ok)   color=3066993  ;;  # 緑
  ng)   color=15158332 ;;  # 赤
  warn) color=15844367 ;;  # 黄
  *)    color=3447003  ;;  # 青
esac

content=""
if [[ "${DISCORD_MENTION_USER_ID:-}" =~ ^[0-9]+$ ]]; then
  content="<@${DISCORD_MENTION_USER_ID}>"
fi

payload=$(jq -n \
  --arg content "$content" \
  --arg title "${title:0:250}" \
  --arg body "${body:0:4000}" \
  --argjson color "$color" \
  --arg uid "${DISCORD_MENTION_USER_ID:-}" \
  '{
     content: $content,
     embeds: [{ title: $title, description: $body, color: $color }],
     allowed_mentions: { users: (if ($uid | test("^[0-9]+$")) then [$uid] else [] end) }
   }')

curl -fsS -X POST -H 'Content-Type: application/json' -d "$payload" "$DISCORD_WEBHOOK_URL" >/dev/null
