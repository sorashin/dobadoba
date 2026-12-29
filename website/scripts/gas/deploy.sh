#!/usr/bin/env bash
# ============================================================
# GAS（Apps Script）を CI から更新する（.github/workflows/deploy.yml から呼ばれる）
#
#   1. clasp で website/scripts/gas のコードを Apps Script プロジェクトに push
#   2. 既存のウェブアプリのデプロイを新しいバージョンに差し替え（URL は変わらない）
#
# 必要な環境変数:
#   CLASPRC_JSON   clasp login で作られる ~/.clasprc.json の中身
#   SCRIPT_ID      Apps Script のスクリプト ID
#   DEPLOYMENT_ID  ウェブアプリのデプロイ ID（AKfycb... で始まる）
#
# appsscript.json（マニフェスト）がリポジトリに無いときは、いま Apps Script 側にある
# マニフェストを取ってきてそのまま使う（ウェブアプリの公開設定などを壊さないため）。
# ============================================================
set -euo pipefail

: "${CLASPRC_JSON:?CLASPRC_JSON が未設定です}"
: "${SCRIPT_ID:?SCRIPT_ID が未設定です}"
: "${DEPLOYMENT_ID:?DEPLOYMENT_ID が未設定です}"
desc="${1:-Deploy from CI}"

CLASP_VERSION="2.4.2"
CLASP=(npx -y "@google/clasp@${CLASP_VERSION}")
GAS_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

umask 077
printf '%s' "$CLASPRC_JSON" > "$HOME/.clasprc.json"
trap 'rm -f "$HOME/.clasprc.json"' EXIT

work="$(mktemp -d)"
cp "$GAS_DIR"/*.gs "$work"/
printf '{"scriptId":"%s","rootDir":"."}\n' "$SCRIPT_ID" > "$work/.clasp.json"

if [[ -f "$GAS_DIR/appsscript.json" ]]; then
  cp "$GAS_DIR/appsscript.json" "$work/"
else
  echo "appsscript.json がリポジトリに無いので、Apps Script 側のものを使う"
  remote="$(mktemp -d)"
  cp "$work/.clasp.json" "$remote/"
  (cd "$remote" && "${CLASP[@]}" pull >/dev/null)
  cp "$remote/appsscript.json" "$work/"
fi

cd "$work"
echo "push するファイル:"; ls -1
"${CLASP[@]}" push --force
"${CLASP[@]}" deploy --deploymentId "$DEPLOYMENT_ID" --description "$desc"
echo "GAS を更新しました（デプロイ ID は同じなので Web App の URL は変わりません）"
