-- ============================================================
-- staging 用のテストログインを作る（sync.sh から呼ばれる）
--   psql 変数 :'pw' にパスワードを渡す（STAGING_TEST_PASSWORD）。
--   運営 / 出品者 / 購入者 の3アカウント。メール+パスワードでログインできる。
-- ============================================================
\set ON_ERROR_STOP on

begin;

create temp table _test_users (email text, role text, name text) on commit drop;

insert into _test_users values
  ('staging-admin@staging.invalid',  'admin',  'テスト運営'),
  ('staging-seller@staging.invalid', 'seller', 'テスト材木店'),
  ('staging-buyer@staging.invalid',  'buyer',  'テスト購入者');

insert into auth.users (
  instance_id, id, aud, role, email, encrypted_password, email_confirmed_at,
  raw_app_meta_data, raw_user_meta_data, created_at, updated_at,
  confirmation_token, email_change, email_change_token_new, recovery_token
)
select
  '00000000-0000-0000-0000-000000000000', gen_random_uuid(), 'authenticated', 'authenticated',
  t.email, extensions.crypt(:'pw', extensions.gen_salt('bf')), now(),
  '{"provider":"email","providers":["email"]}'::jsonb, jsonb_build_object('name', t.name), now(), now(),
  '', '', '', ''
from _test_users t;

insert into auth.identities (id, provider_id, user_id, identity_data, provider, last_sign_in_at, created_at, updated_at)
select
  gen_random_uuid(), u.id::text, u.id,
  jsonb_build_object('sub', u.id::text, 'email', u.email, 'email_verified', true),
  'email', now(), now(), now()
from auth.users u
join _test_users t on t.email = u.email;

-- profiles は auth.users のトリガで buyer として作られるので、ロールと表示名を上書きする
update public.profiles p
set role = t.role::user_role,
    display_name = t.name,
    company_name = case when t.role = 'seller' then t.name else null end,
    short_label  = case when t.role = 'seller' then 'テス' else null end
from auth.users u
join _test_users t on t.email = u.email
where p.id = u.id;

commit;
