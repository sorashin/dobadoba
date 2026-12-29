-- ============================================================
-- 地図に載せる場所（places）と欲しい材の問い合わせ（material_inquiries）を追加。
-- あわせて最小取引単位の既定表記を「枚」に統一する。
--
--   ※ 列削除・型変更・行削除はしない。
--     既存データの変更は、製材品の min_unit_label の既定文言の置換のみ。
-- ============================================================

-- ---------- places ----------
-- 地域材が使われている店舗・建物や、家具職人など。運営が管理する。
create table if not exists public.places (
  id             uuid primary key default gen_random_uuid(),
  name           text not null,
  kind           text not null default 'shop'
                   check (kind in ('shop', 'building', 'maker', 'other')),
  description    text,
  location_label text,
  lat            double precision not null,
  lng            double precision not null,
  url            text,
  published      boolean not null default true,
  created_at     timestamptz not null default now()
);

create index if not exists places_published_idx on public.places(published);

-- 書き込みはサーバー（service_role）のみ。公開分だけ誰でも読める。
alter table public.places enable row level security;

drop policy if exists "places_select_published" on public.places;
create policy "places_select_published" on public.places
  for select using (published);

-- ---------- material_inquiries ----------
-- 欲しい材の問い合わせ。ログインなしでも送れるので user_id は任意。
create table if not exists public.material_inquiries (
  id         uuid primary key default gen_random_uuid(),
  name       text not null,
  email      text not null,
  company    text,
  species    text,
  dimensions text,
  quantity   text,
  timing     text,
  details    text,
  user_id    uuid references public.profiles(id) on delete set null,
  status     request_status not null default 'open',
  created_at timestamptz not null default now()
);

create index if not exists material_inquiries_created_idx
  on public.material_inquiries(created_at desc);

-- 個人情報を含むのでポリシーは作らない（service_role のみ読み書きできる）。
alter table public.material_inquiries enable row level security;

-- ---------- 最小取引単位の表記を「枚」に統一 ----------
-- 既定文言のままの製材品だけ置換する（出品者が書き換えた文言と、不定形材は触らない）。
alter table public.listings alter column min_unit_label set default '1枚からOK';
update public.listings
set min_unit_label = '1枚からOK'
where min_unit_label = '1本からOK' and shape = 'sawn';
