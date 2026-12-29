#!/usr/bin/env bash
# ============================================================
# 本番 → staging の同期（個人情報はマスク）
#
#   1. staging をリセット（public スキーマを作り直す）
#   2. main の migration を最初から適用（= スキーマを本番と揃える）
#   3. 本番のデータを tables.conf の順に、masks.conf でマスクしながらコピー
#   4. テスト用ログイン（運営 / 出品者 / 購入者）を作る
#
# 必要な環境変数:
#   PROD_DB_URL            本番。staging_sync_reader（読み取り専用ロール）で接続する URL
#   STAGING_DB_URL         staging。postgres ロールで接続する URL
#   STAGING_TEST_PASSWORD  テスト用ログインのパスワード
# 任意:
#   MIGRATE_CMD            migration 適用コマンド（既定: supabase db push --db-url "$STAGING_DB_URL"）
#
# 安全装置:
#   - PROD_DB_URL が読み取り専用でなければ中止
#   - STAGING_DB_URL に staging_meta.marker が無ければ中止（本番をリセットしない）
#   - 本番に staging_meta.marker があれば中止（URL の取り違え）
# ============================================================
set -euo pipefail

: "${PROD_DB_URL:?PROD_DB_URL が未設定です}"
: "${STAGING_DB_URL:?STAGING_DB_URL が未設定です}"
: "${STAGING_TEST_PASSWORD:?STAGING_TEST_PASSWORD が未設定です}"

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$DIR/../.." && pwd)"
PSQL=(psql -X -q -v ON_ERROR_STOP=1)
SUMMARY="${GITHUB_STEP_SUMMARY:-/dev/null}"

log()  { echo "[sync] $*"; }
warn() { echo "::warning::$*"; echo "- ⚠️ $*" >> "$SUMMARY"; }
die()  { echo "::error::$*"; exit 1; }

prod()    { "${PSQL[@]}" "$PROD_DB_URL" "$@"; }
staging() { "${PSQL[@]}" "$STAGING_DB_URL" "$@"; }

# ---------- 安全装置 ----------
[[ "$PROD_DB_URL" != "$STAGING_DB_URL" ]] || die "PROD_DB_URL と STAGING_DB_URL が同じです"

ro=$(prod -Atc "show default_transaction_read_only")
[[ "$ro" == "on" ]] || die "PROD_DB_URL が読み取り専用ではありません（staging_sync_reader で接続してください）"

prod_has_marker=$(prod -Atc "select to_regclass('staging_meta.marker') is not null")
[[ "$prod_has_marker" == "f" ]] || die "PROD_DB_URL に staging の目印があります。URL を取り違えていないか確認してください"

staging_has_marker=$(staging -Atc "select to_regclass('staging_meta.marker') is not null")
[[ "$staging_has_marker" == "t" ]] || die "STAGING_DB_URL に staging_meta.marker がありません（init-staging.sql を staging で実行してください）"

echo "## staging 同期" >> "$SUMMARY"

# ---------- 1. リセット ----------
log "staging をリセット"
staging -f "$DIR/reset.sql"

# ---------- 2. migration ----------
log "migration を適用"
cd "$ROOT"
if [[ -n "${MIGRATE_CMD:-}" ]]; then
  eval "$MIGRATE_CMD"
else
  supabase db push --db-url "$STAGING_DB_URL"
fi
cd - >/dev/null

# ---------- 3. データのコピー ----------
# マスク定義を読み込む（"テーブル.列" → 式）
declare -A MASK=()
while IFS='|' read -r t c expr; do
  [[ -z "$t" || "$t" == \#* ]] && continue
  MASK["$t.$c"]="$expr"
done < "$DIR/masks.conf"

mapfile -t TABLES < <(grep -v -E '^\s*(#|$)' "$DIR/tables.conf" | tr -d '[:blank:]')

# 列一覧（生成列は除く）
cols_of() { # $1=prod|staging $2=table
  "$1" -Atc "select column_name from information_schema.columns
             where table_schema = 'public' and table_name = '$2' and is_generated = 'NEVER'
             order by ordinal_position"
}

# 3-1. ダミーの auth.users（profiles の外部キー用。ログインはできない）
log "ダミーユーザーを作成"
prod -c "\copy (select id from public.profiles) to stdout with (format csv)" \
  | staging -c "\copy staging_meta.sync_users (id) from stdin with (format csv)"
staging <<'SQL'
begin;
insert into auth.users (
  instance_id, id, aud, role, email, encrypted_password, email_confirmed_at,
  raw_app_meta_data, raw_user_meta_data, created_at, updated_at,
  confirmation_token, email_change, email_change_token_new, recovery_token
)
select
  '00000000-0000-0000-0000-000000000000', id, 'authenticated', 'authenticated',
  'user-' || left(id::text, 8) || '@staging.invalid', '', now(),
  '{"provider":"email","providers":["email"]}'::jsonb, '{}'::jsonb, now(), now(),
  '', '', '', ''
from staging_meta.sync_users;
-- auth.users のトリガで自動作成された profiles は消して、本番からのコピーで置き換える
delete from public.profiles;
commit;
SQL

# 3-2. テーブルごとにコピー
for t in "${TABLES[@]}"; do
  mapfile -t s_cols < <(cols_of staging "$t")
  mapfile -t p_cols < <(cols_of prod "$t")

  if [[ ${#s_cols[@]} -eq 0 ]]; then
    warn "staging に public.$t がありません（tables.conf が古い可能性）。スキップします"
    continue
  fi
  if [[ ${#p_cols[@]} -eq 0 ]]; then
    warn "本番に public.$t がありません（本番に migration が未適用の可能性）。スキップします"
    continue
  fi

  # 本番と staging の列の差 = スキーマの乖離
  declare -A in_prod=() in_staging=()
  for c in "${p_cols[@]}"; do in_prod["$c"]=1; done
  for c in "${s_cols[@]}"; do in_staging["$c"]=1; done
  for c in "${s_cols[@]}"; do
    [[ -n "${in_prod[$c]:-}" ]] || warn "乖離: $t.$c は main の migration にあるが本番に無い（本番に未適用の migration がある？）"
  done
  for c in "${p_cols[@]}"; do
    [[ -n "${in_staging[$c]:-}" ]] || warn "乖離: $t.$c は本番にあるが main の migration に無い（ダッシュボードで直接変更された？）"
  done

  select_list=(); insert_list=()
  for c in "${s_cols[@]}"; do
    [[ -n "${in_prod[$c]:-}" ]] || continue
    key="$t.$c"
    if [[ -n "${MASK[$key]:-}" ]]; then
      select_list+=("(${MASK[$key]}) as \"$c\"")
    else
      select_list+=("\"$c\"")
    fi
    insert_list+=("\"$c\"")
  done
  unset in_prod in_staging

  sel=$(IFS=,; echo "${select_list[*]}")
  ins=$(IFS=,; echo "${insert_list[*]}")

  prod -c "\copy (select $sel from public.\"$t\") to stdout with (format csv)" \
    | staging -c "\copy public.\"$t\" ($ins) from stdin with (format csv)"

  n=$(staging -Atc "select count(*) from public.\"$t\"")
  log "$t: $n 行"
  echo "- $t: $n 行" >> "$SUMMARY"
done

# コピー対象外のテーブルを知らせる（新しいテーブルを tables.conf に足し忘れていないか）
mapfile -t all_tables < <(staging -Atc "select tablename from pg_tables where schemaname = 'public' order by 1")
for t in "${all_tables[@]}"; do
  printf '%s\n' "${TABLES[@]}" | grep -qx "$t" || warn "public.$t は tables.conf に無いのでコピーしていません（必要なら tables.conf と masks.conf に追加）"
done

# ---------- 4. テストログイン ----------
log "テスト用ログインを作成"
staging -v pw="$STAGING_TEST_PASSWORD" -f "$DIR/test-users.sql"
echo "- テストログイン: staging-admin / staging-seller / staging-buyer @staging.invalid" >> "$SUMMARY"

log "完了"
