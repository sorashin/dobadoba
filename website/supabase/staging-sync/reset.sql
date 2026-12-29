-- ============================================================
-- staging のリセット（sync.sh から呼ばれる。staging でしか動かない）
--   public スキーマを作り直し、適用済み migration の記録とユーザーを消す。
--   このあと sync.sh が main の migration を最初から適用し直す。
-- ============================================================
\set ON_ERROR_STOP on

do $$ begin
  if to_regclass('staging_meta.marker') is null then
    raise exception 'staging_meta.marker がありません。STAGING_DB_URL が staging を指しているか確認してください（init-staging.sql 未実行の可能性）';
  end if;
end $$;

begin;

drop schema if exists public cascade;
delete from auth.users;   -- identities / sessions などは auth 側の外部キーで連鎖削除される

create schema public;
grant usage on schema public to postgres, anon, authenticated, service_role;
grant all on schema public to postgres, service_role;
alter default privileges in schema public grant all on tables    to postgres, anon, authenticated, service_role;
alter default privileges in schema public grant all on functions to postgres, anon, authenticated, service_role;
alter default privileges in schema public grant all on sequences to postgres, anon, authenticated, service_role;

do $$ begin
  if to_regclass('supabase_migrations.schema_migrations') is not null then
    truncate supabase_migrations.schema_migrations;
  end if;
end $$;

truncate staging_meta.sync_users;

commit;
