-- ============================================================
-- staging プロジェクトの初期化（最初に1回だけ、staging の SQL Editor で実行）
--
--   staging_meta.marker は「ここは staging です」という目印。
--   sync.sh はこの目印が無い DB をリセットしない。本番では絶対に実行しないこと。
-- ============================================================
create schema if not exists staging_meta;

create table if not exists staging_meta.marker (
  note       text not null,
  created_at timestamptz not null default now()
);

insert into staging_meta.marker (note)
select 'this database is STAGING for dobadoba.jp'
where not exists (select 1 from staging_meta.marker);

-- 同期中に使う作業テーブル（本番の profiles の id を一時的に受け取る）
create table if not exists staging_meta.sync_users (
  id uuid primary key
);

-- Data API（anon / authenticated）からは見せない
revoke all on schema staging_meta from anon, authenticated;
