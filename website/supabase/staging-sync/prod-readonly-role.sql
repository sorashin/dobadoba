-- ============================================================
-- 本番に「同期専用の読み取り専用ロール」を作る
-- （最初に1回だけ、本番の SQL Editor で実行。テーブルを追加したら後半だけ再実行）
--
--   PROD_DB_URL にはこのロールで接続する。書き込みは DB 側で拒否されるので、
--   同期スクリプトが本番を壊すことはない。
--   パスワードは自分で決めて置き換えること（チャットや Issue には書かない）。
-- ============================================================
do $$ begin
  create role staging_sync_reader
    login
    password 'CHANGE_ME_TO_A_LONG_RANDOM_PASSWORD'
    nosuperuser nocreatedb nocreaterole noreplication;
exception when duplicate_object then null; end $$;

-- 何をしても読み取り専用のトランザクションになる
alter role staging_sync_reader set default_transaction_read_only = on;

-- public スキーマを読むだけ（auth / storage は読ませない）
grant usage on schema public to staging_sync_reader;
grant select on all tables in schema public to staging_sync_reader;
alter default privileges in schema public grant select on tables to staging_sync_reader;

-- ------------------------------------------------------------
-- RLS の付いたテーブルを全行読めるように、このロール専用の SELECT ポリシーを付ける。
-- （material_inquiries のようにポリシーが無いテーブルも読めるようにするため）
-- 新しいテーブルを足したら、ここから下をもう一度実行する。
-- ------------------------------------------------------------
do $$
declare t record;
begin
  for t in
    select tablename from pg_tables where schemaname = 'public'
  loop
    execute format('drop policy if exists staging_sync_read on public.%I', t.tablename);
    execute format(
      'create policy staging_sync_read on public.%I for select to staging_sync_reader using (true)',
      t.tablename
    );
  end loop;
end $$;
