-- ============================================================
-- 材木屋さんのプロフィール項目を追加（キャッチコピー・業種・地域材への思い・営業時間・Web/SNS）。
--
--   ※ 列の追加のみ。既存の列・行は変更しない。すべて任意（null 可）。
-- ============================================================

alter table public.profiles
  add column if not exists catch_copy     text,
  add column if not exists trade          text,
  add column if not exists local_wood     text,
  add column if not exists business_hours text,
  add column if not exists website_url    text,
  add column if not exists instagram_url  text,
  add column if not exists facebook_url   text;
