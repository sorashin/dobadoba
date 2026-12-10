import { createClient, type SupabaseClient } from '@supabase/supabase-js';
import type {
  Listing,
  ListingPhoto,
  ListingVariant,
  ListingWithSeller,
  MaterialInquiry,
  Place,
  PlaceInput,
  PlaceKind,
  PurchaseRequest,
  Seller,
  SellerAccount,
  SellerProfileInput,
  Shape,
  ListingStatus,
  PriceUnit,
  ModelFormat,
} from '@/lib/types';
import { normalizeOrientation } from '@/lib/modelOrientation';
import { mirrorFromVariants } from '@/lib/format';
import {
  DataConflictError,
  type DataLayer,
  type CreateListingInput,
  type UpdateListingInput,
  type CreatePurchaseRequestInput,
} from './types';
import type { RuntimeEnv } from './index';

// ===== Supabase データ層（本実装） =====
// ※ アカウント未作成のため未検証。スキーマは supabase/migrations/0001_init.sql に対応。
// サーバー側からは service_role キーで読み書きする（RLS をバイパスし、所有チェックは
// API 層 + アプリロジックで担保。お気に入り・リクエストは userId を明示指定）。
//
// 秘匿値（SERVICE_ROLE_KEY）はビルド時バンドルへの焼き込みを避けるため、runtime env
// のみから読む（import.meta.env フォールバックを使わない）。ローカル dev でも
// platformProxy 経由で .env 値が runtime env に入る。SUPABASE_URL は公開可なので
// フォールバック可。

/**
 * runtime env から service_role の admin クライアントを生成する。
 * env はリクエストごとに渡されるため、モジュールスコープではキャッシュしない。
 */
function createAdminClient(env?: RuntimeEnv): SupabaseClient {
  const url = env?.SUPABASE_URL ?? import.meta.env.SUPABASE_URL;
  // 秘匿: フォールバックなし（焼き込み防止）。
  const serviceKey = env?.SUPABASE_SERVICE_ROLE_KEY;
  if (!url || !serviceKey) {
    throw new Error('SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY が未設定です。');
  }
  return createClient(url, serviceKey, { auth: { persistSession: false } });
}

// ===== 行 → ドメイン型マッピング =====

interface ProfileRow {
  id: string;
  company_name: string | null;
  short_label: string | null;
  avatar_color: string | null;
  location_label: string | null;
  lat: number | null;
  lng: number | null;
  bio: string | null;
  // 0006 で追加した列。未適用の環境では行に含まれないので任意にしておく。
  catch_copy?: string | null;
  trade?: string | null;
  local_wood?: string | null;
  business_hours?: string | null;
  website_url?: string | null;
  instagram_url?: string | null;
  facebook_url?: string | null;
  display_name: string | null;
  contact_email?: string | null;
}

interface PlaceRow {
  id: string;
  name: string;
  kind: PlaceKind;
  description: string | null;
  location_label: string | null;
  lat: number;
  lng: number;
  url: string | null;
  published: boolean;
}

interface ListingRow {
  id: string;
  seller_id: string;
  title: string;
  species: string;
  shape: Shape;
  length_mm: number | null;
  width_mm: number | null;
  thickness_mm: number | null;
  stock: number;
  price: number;
  price_unit: PriceUnit;
  min_unit_label: string;
  status: ListingStatus;
  description: string | null;
  moisture: string | null;
  dryness: string | null;
  heartwood: string | null;
  knots: string | null;
  model_url: string | null;
  model_format: string | null;
  model_poster_url: string | null;
  model_orientation: string | null;
  posted_at: string;
  listing_photos?: { url: string; is_main: boolean; sort: number }[];
  listing_variants?: ListingVariantRow[];
}

interface ListingVariantRow {
  id: string;
  length_mm: number | null;
  width_mm: number | null;
  thickness_mm: number | null;
  stock: number;
  price: number;
  price_unit: PriceUnit;
  label: string | null;
  sort: number;
}

function toSeller(row: ProfileRow): Seller {
  return {
    id: row.id,
    companyName: row.company_name ?? row.display_name ?? '出品者',
    shortLabel: row.short_label ?? (row.company_name ?? '出品').slice(0, 2),
    avatarColor: row.avatar_color ?? '#6b4a2e',
    locationLabel: row.location_label ?? '',
    lat: row.lat ?? 0,
    lng: row.lng ?? 0,
    bio: row.bio ?? undefined,
    catchCopy: row.catch_copy ?? undefined,
    trade: row.trade ?? undefined,
    localWood: row.local_wood ?? undefined,
    businessHours: row.business_hours ?? undefined,
    websiteUrl: row.website_url ?? undefined,
    instagramUrl: row.instagram_url ?? undefined,
    facebookUrl: row.facebook_url ?? undefined,
  };
}

function toSellerAccount(row: ProfileRow): SellerAccount {
  return { ...toSeller(row), contactEmail: row.contact_email ?? '' };
}

function toPlace(row: PlaceRow): Place {
  return {
    id: row.id,
    name: row.name,
    kind: row.kind,
    description: row.description ?? undefined,
    locationLabel: row.location_label ?? undefined,
    lat: row.lat,
    lng: row.lng,
    url: row.url ?? undefined,
    published: row.published,
  };
}

function placeColumns(input: PlaceInput): Record<string, unknown> {
  return {
    name: input.name,
    kind: input.kind,
    description: input.description ?? null,
    location_label: input.locationLabel ?? null,
    lat: input.lat,
    lng: input.lng,
    url: input.url ?? null,
    published: input.published,
  };
}

/** 出品者プロフィールの列（role はここでは変更しない）。 */
function sellerColumns(input: SellerProfileInput): Record<string, unknown> {
  return {
    company_name: input.companyName,
    short_label: input.shortLabel,
    avatar_color: input.avatarColor,
    location_label: input.locationLabel,
    lat: input.lat,
    lng: input.lng,
    bio: input.bio ?? null,
    catch_copy: input.catchCopy ?? null,
    trade: input.trade ?? null,
    local_wood: input.localWood ?? null,
    business_hours: input.businessHours ?? null,
    website_url: input.websiteUrl ?? null,
    instagram_url: input.instagramUrl ?? null,
    facebook_url: input.facebookUrl ?? null,
    contact_email: input.contactEmail,
  };
}

/** auth.users をメールアドレスで引く（管理 API に検索が無いのでページを順に見る）。 */
async function findAuthUserIdByEmail(
  client: SupabaseClient,
  email: string
): Promise<string | null> {
  const perPage = 1000;
  for (let page = 1; ; page++) {
    const { data, error } = await client.auth.admin.listUsers({ page, perPage });
    if (error) throw new Error(`auth ユーザー取得失敗: ${error.message}`);
    const hit = data.users.find((u) => u.email?.toLowerCase() === email);
    if (hit) return hit.id;
    if (data.users.length < perPage) return null;
  }
}

function toPhotos(rows?: { url: string; is_main: boolean; sort: number }[]): ListingPhoto[] {
  if (!rows) return [];
  return [...rows]
    .sort((a, b) => Number(b.is_main) - Number(a.is_main) || a.sort - b.sort)
    .map((p) => ({ url: p.url, isMain: p.is_main }));
}

function toVariant(row: ListingVariantRow): ListingVariant {
  return {
    id: row.id,
    lengthMm: row.length_mm ?? 0,
    widthMm: row.width_mm ?? 0,
    thicknessMm: row.thickness_mm ?? 0,
    stock: row.stock,
    price: row.price,
    priceUnit: row.price_unit,
    label: row.label ?? undefined,
    sort: row.sort,
  };
}

function toVariants(rows?: ListingVariantRow[]): ListingVariant[] {
  if (!rows) return [];
  return [...rows].sort((a, b) => a.sort - b.sort).map(toVariant);
}

function toListing(row: ListingRow): Listing {
  return {
    id: row.id,
    sellerId: row.seller_id,
    title: row.title,
    species: row.species,
    shape: row.shape,
    lengthMm: row.length_mm ?? undefined,
    widthMm: row.width_mm ?? undefined,
    thicknessMm: row.thickness_mm ?? undefined,
    stock: row.stock,
    price: row.price,
    priceUnit: row.price_unit,
    variants: toVariants(row.listing_variants),
    minUnitLabel: row.min_unit_label,
    status: row.status,
    description: row.description ?? undefined,
    moisture: row.moisture ?? undefined,
    dryness: row.dryness ?? undefined,
    heartwood: row.heartwood ?? undefined,
    knots: row.knots ?? undefined,
    modelUrl: row.model_url ?? undefined,
    modelFormat: (row.model_format as ModelFormat | null) ?? undefined,
    modelPosterUrl: row.model_poster_url ?? undefined,
    modelOrientation: row.model_url ? normalizeOrientation(row.model_orientation) : undefined,
    photos: toPhotos(row.listing_photos),
    postedAt: row.posted_at,
  };
}

const LISTING_SELECT =
  '*, listing_photos(url, is_main, sort), listing_variants(id, length_mm, width_mm, thickness_mm, stock, price, price_unit, label, sort)';

// 出品者情報をまとめて引いて結合（N+1 回避）。
async function attachSellers(
  client: SupabaseClient,
  listings: Listing[]
): Promise<ListingWithSeller[]> {
  const ids = [...new Set(listings.map((l) => l.sellerId))];
  if (ids.length === 0) return [];
  const { data, error } = await client.from('profiles').select('*').in('id', ids);
  if (error) throw new Error(`profiles 取得失敗: ${error.message}`);
  const map = new Map<string, Seller>((data as ProfileRow[]).map((r) => [r.id, toSeller(r)]));
  return listings
    .map((l) => {
      const seller = map.get(l.sellerId);
      return seller ? { ...l, seller } : null;
    })
    .filter((x): x is ListingWithSeller => x !== null);
}

/**
 * runtime env を注入して Supabase データ層を生成するファクトリ。
 * リクエストごとに呼び、env から admin クライアントを構築する。
 */
export function createSupabaseDataLayer(env?: RuntimeEnv): DataLayer {
  const client = createAdminClient(env);
  const layer: DataLayer = {
  async getSellers() {
    const { data, error } = await client
      .from('profiles')
      .select('*')
      .eq('role', 'seller');
    if (error) throw new Error(error.message);
    return (data as ProfileRow[]).map(toSeller);
  },

  async getSeller(id) {
    const { data, error } = await client.from('profiles').select('*').eq('id', id).maybeSingle();
    if (error) throw new Error(error.message);
    return data ? toSeller(data as ProfileRow) : null;
  },

  async getSellerAccounts() {
    const { data, error } = await client
      .from('profiles')
      .select('*')
      .eq('role', 'seller')
      .order('created_at', { ascending: true });
    if (error) throw new Error(error.message);
    return (data as ProfileRow[]).map(toSellerAccount);
  },

  async getSellerAccount(id) {
    const { data, error } = await client
      .from('profiles')
      .select('*')
      .eq('id', id)
      .eq('role', 'seller')
      .maybeSingle();
    if (error) throw new Error(error.message);
    return data ? toSellerAccount(data as ProfileRow) : null;
  },

  async createSeller(input) {
    const email = input.contactEmail.toLowerCase();
    // 既存アカウントがあれば流用する。無ければ作る（作成時の trigger が profiles 行を用意する）。
    // パスワードは設定しない。本人は Google ログインかパスワード再設定で入れる。
    let userId = await findAuthUserIdByEmail(client, email);
    if (!userId) {
      const { data, error } = await client.auth.admin.createUser({ email, email_confirm: true });
      if (error) throw new Error(`アカウント作成失敗: ${error.message}`);
      userId = data.user.id;
    }

    const { data: profile, error: profileError } = await client
      .from('profiles')
      .select('role')
      .eq('id', userId)
      .maybeSingle();
    if (profileError) throw new Error(profileError.message);
    const role = (profile as { role: string } | null)?.role;
    if (role === 'seller') {
      throw new DataConflictError('このメールアドレスの事業者は既に登録されています。');
    }
    if (role === 'admin') {
      throw new DataConflictError('このメールアドレスは管理者のため事業者にできません。');
    }

    const { data, error } = await client
      .from('profiles')
      .update({ ...sellerColumns(input), role: 'seller' })
      .eq('id', userId)
      .select('*')
      .single();
    if (error) throw new Error(error.message);
    return toSellerAccount(data as ProfileRow);
  },

  async updateSeller(id, input) {
    const { data, error } = await client
      .from('profiles')
      .update(sellerColumns(input))
      .eq('id', id)
      .eq('role', 'seller')
      .select('*')
      .maybeSingle();
    if (error) throw new Error(error.message);
    return data ? toSellerAccount(data as ProfileRow) : null;
  },

  async getListings(filter, sort) {
    let q = client.from('listings').select(LISTING_SELECT);
    q = q.eq('status', filter?.status ?? 'published');
    if (filter?.sellerId) q = q.eq('seller_id', filter.sellerId);
    if (filter?.sawnOnly && !filter.irregularOnly) q = q.eq('shape', 'sawn');
    if (filter?.irregularOnly && !filter.sawnOnly) q = q.eq('shape', 'irregular');
    if (sort === 'price_asc') q = q.order('price', { ascending: true });
    else q = q.order('posted_at', { ascending: false });

    const { data, error } = await q;
    if (error) throw new Error(error.message);
    let listings = (data as ListingRow[]).map(toListing);
    // query（タイトル・樹種テキスト）はクライアント絞込のためサーバーでは厳密適用しない。
    if (filter?.query) {
      const qq = filter.query.trim().toLowerCase();
      if (qq) {
        listings = listings.filter((l) => `${l.title} ${l.species}`.toLowerCase().includes(qq));
      }
    }
    return attachSellers(client, listings);
  },

  async getListing(id) {
    const { data, error } = await client
      .from('listings')
      .select(LISTING_SELECT)
      .eq('id', id)
      .maybeSingle();
    if (error) throw new Error(error.message);
    if (!data) return null;
    const listing = toListing(data as ListingRow);
    const withSeller = await attachSellers(client, [listing]);
    return withSeller[0] ?? null;
  },

  async getSellerListings(sellerId, includeAll = false) {
    let q = client
      .from('listings')
      .select(LISTING_SELECT)
      .eq('seller_id', sellerId)
      .order('posted_at', { ascending: false });
    if (!includeAll) q = q.eq('status', 'published');
    const { data, error } = await q;
    if (error) throw new Error(error.message);
    const listings = (data as ListingRow[]).map(toListing);
    return attachSellers(client, listings);
  },

  async getAllListings() {
    // 全出品者・全ステータス（admin 管理画面用）。service_role で RLS をバイパス。
    const { data, error } = await client
      .from('listings')
      .select(LISTING_SELECT)
      .order('posted_at', { ascending: false });
    if (error) throw new Error(error.message);
    const listings = (data as ListingRow[]).map(toListing);
    return attachSellers(client, listings);
  },

  async getRelatedListings(listing, limit = 6) {
    const { data, error } = await client
      .from('listings')
      .select(LISTING_SELECT)
      .eq('status', 'published')
      .neq('id', listing.id)
      .or(`seller_id.eq.${listing.sellerId},species.eq.${listing.species}`)
      .limit(limit);
    if (error) throw new Error(error.message);
    const listings = (data as ListingRow[]).map(toListing);
    // 同出品者を優先して並べ替え。
    listings.sort((a, b) => {
      const aw = a.sellerId === listing.sellerId ? 0 : 1;
      const bw = b.sellerId === listing.sellerId ? 0 : 1;
      return aw - bw;
    });
    return attachSellers(client, listings.slice(0, limit));
  },

  async createListing(input) {
    // sawn は variants からミラー値（先頭寸法・在庫合計・最安価格）を算出して listings 本体へ反映。
    const variants = input.variants ?? [];
    const mirror = input.shape === 'sawn' ? mirrorFromVariants(variants) : null;
    const { data, error } = await client
      .from('listings')
      .insert({
        seller_id: input.sellerId,
        title: input.title,
        species: input.species,
        shape: input.shape,
        length_mm: input.lengthMm ?? null,
        width_mm: input.widthMm ?? null,
        thickness_mm: input.thicknessMm ?? null,
        stock: input.stock,
        price: input.price,
        price_unit: input.priceUnit,
        // sawn はミラー列で上書き（snake_case）。irregular は上の単一値のまま。
        ...mirrorColumns(mirror),
        min_unit_label: input.minUnitLabel,
        status: input.status,
        description: input.description ?? null,
        moisture: input.moisture ?? null,
        dryness: input.dryness ?? null,
        heartwood: input.heartwood ?? null,
        knots: input.knots ?? null,
        model_url: input.modelUrl ?? null,
        model_format: input.modelFormat ?? null,
        model_poster_url: input.modelPosterUrl ?? null,
        model_orientation: input.modelOrientation ?? 'default',
      })
      .select('id')
      .single();
    if (error) throw new Error(error.message);
    const id = (data as { id: string }).id;
    await replacePhotos(client, id, input.photos);
    await replaceVariants(client, id, variants);
    const result = await layer.getListing(id);
    if (!result) throw new Error('作成後の取得に失敗しました。');
    return result;
  },

  async updateListing(id, patch) {
    const row: Record<string, unknown> = {};
    if (patch.title !== undefined) row.title = patch.title;
    if (patch.species !== undefined) row.species = patch.species;
    if (patch.shape !== undefined) row.shape = patch.shape;
    if (patch.lengthMm !== undefined) row.length_mm = patch.lengthMm ?? null;
    if (patch.widthMm !== undefined) row.width_mm = patch.widthMm ?? null;
    if (patch.thicknessMm !== undefined) row.thickness_mm = patch.thicknessMm ?? null;
    if (patch.stock !== undefined) row.stock = patch.stock;
    if (patch.price !== undefined) row.price = patch.price;
    if (patch.priceUnit !== undefined) row.price_unit = patch.priceUnit;
    // variants が来たら listings 側のミラー値（先頭寸法・在庫合計・最安価格）も更新する。
    if (patch.variants !== undefined) {
      Object.assign(row, mirrorColumns(mirrorFromVariants(patch.variants)));
    }
    if (patch.minUnitLabel !== undefined) row.min_unit_label = patch.minUnitLabel;
    if (patch.status !== undefined) row.status = patch.status;
    if (patch.description !== undefined) row.description = patch.description ?? null;
    if (patch.moisture !== undefined) row.moisture = patch.moisture ?? null;
    if (patch.dryness !== undefined) row.dryness = patch.dryness ?? null;
    if (patch.heartwood !== undefined) row.heartwood = patch.heartwood ?? null;
    if (patch.knots !== undefined) row.knots = patch.knots ?? null;
    if (patch.modelUrl !== undefined) row.model_url = patch.modelUrl ?? null;
    if (patch.modelFormat !== undefined) row.model_format = patch.modelFormat ?? null;
    if (patch.modelPosterUrl !== undefined) row.model_poster_url = patch.modelPosterUrl ?? null;
    if (patch.modelOrientation !== undefined) row.model_orientation = patch.modelOrientation ?? 'default';

    if (Object.keys(row).length > 0) {
      const { error } = await client.from('listings').update(row).eq('id', id);
      if (error) throw new Error(error.message);
    }
    if (patch.photos !== undefined) {
      await replacePhotos(client, id, patch.photos);
    }
    if (patch.variants !== undefined) {
      await replaceVariants(client, id, patch.variants);
    }
    return layer.getListing(id);
  },

  async deleteListing(id) {
    const { error } = await client.from('listings').delete().eq('id', id);
    if (error) throw new Error(error.message);
    return true;
  },

  async updateVariantStocks(listingId, stocks) {
    const listing = await layer.getListing(listingId);
    if (!listing) return null;
    // パターン id を維持するため、差し替えず在庫列だけを更新する。
    const byId = new Map(stocks.map((s) => [s.variantId, s.stock]));
    const targets = listing.variants.filter((v) => v.id && byId.has(v.id));
    for (const v of targets) {
      const { error } = await client
        .from('listing_variants')
        .update({ stock: byId.get(v.id!)! })
        .eq('id', v.id!)
        .eq('listing_id', listingId);
      if (error) throw new Error(`listing_variants 更新失敗: ${error.message}`);
    }
    const total = listing.variants.reduce(
      (sum, v) => sum + (v.id && byId.has(v.id) ? byId.get(v.id)! : v.stock),
      0
    );
    const { error } = await client.from('listings').update({ stock: total }).eq('id', listingId);
    if (error) throw new Error(error.message);
    return layer.getListing(listingId);
  },

  async toggleFavorite(userId, listingId) {
    const { data, error } = await client
      .from('favorites')
      .select('listing_id')
      .eq('user_id', userId)
      .eq('listing_id', listingId)
      .maybeSingle();
    if (error) throw new Error(error.message);
    if (data) {
      const { error: delErr } = await client
        .from('favorites')
        .delete()
        .eq('user_id', userId)
        .eq('listing_id', listingId);
      if (delErr) throw new Error(delErr.message);
      return false;
    }
    const { error: insErr } = await client
      .from('favorites')
      .insert({ user_id: userId, listing_id: listingId });
    if (insErr) throw new Error(insErr.message);
    return true;
  },

  async getFavoriteIds(userId) {
    const { data, error } = await client
      .from('favorites')
      .select('listing_id')
      .eq('user_id', userId);
    if (error) throw new Error(error.message);
    return (data as { listing_id: string }[]).map((r) => r.listing_id);
  },

  async getFavoriteListings(userId) {
    const ids = await layer.getFavoriteIds(userId);
    if (ids.length === 0) return [];
    const { data, error } = await client
      .from('listings')
      .select(LISTING_SELECT)
      .in('id', ids)
      .eq('status', 'published');
    if (error) throw new Error(error.message);
    const listings = (data as ListingRow[]).map(toListing);
    return attachSellers(client, listings);
  },

  async createPurchaseRequest(input) {
    const { data, error } = await client
      .from('purchase_requests')
      .insert({
        listing_id: input.listingId,
        variant_id: input.variantId ?? null,
        buyer_id: input.buyerId,
        qty: input.qty,
        estimated_total: input.estimatedTotal,
        message: input.message ?? null,
      })
      .select('*')
      .single();
    if (error) throw new Error(error.message);
    const row = data as {
      id: string;
      listing_id: string;
      variant_id: string | null;
      buyer_id: string;
      qty: number;
      estimated_total: number;
      message: string | null;
      status: 'open' | 'closed';
      created_at: string;
    };
    return {
      id: row.id,
      listingId: row.listing_id,
      variantId: row.variant_id ?? undefined,
      buyerId: row.buyer_id,
      qty: row.qty,
      estimatedTotal: row.estimated_total,
      message: row.message ?? undefined,
      status: row.status,
      createdAt: row.created_at,
    } satisfies PurchaseRequest;
  },

  async getBuyerProfile(userId) {
    const { data } = await client
      .from('profiles')
      .select('display_name, company_name, contact_email')
      .eq('id', userId)
      .maybeSingle();
    if (!data) return null;
    const row = data as {
      display_name: string | null;
      company_name: string | null;
      contact_email: string | null;
    };
    return {
      displayName: row.display_name ?? '',
      companyName: row.company_name ?? '',
      contactEmail: row.contact_email ?? '',
    };
  },

  async getAllPlaces() {
    const { data, error } = await client
      .from('places')
      .select('*')
      .order('created_at', { ascending: false });
    if (error) throw new Error(error.message);
    return (data as PlaceRow[]).map(toPlace);
  },

  async createPlace(input) {
    const { data, error } = await client
      .from('places')
      .insert(placeColumns(input))
      .select('*')
      .single();
    if (error) throw new Error(error.message);
    return toPlace(data as PlaceRow);
  },

  async updatePlace(id, input) {
    const { data, error } = await client
      .from('places')
      .update(placeColumns(input))
      .eq('id', id)
      .select('*')
      .maybeSingle();
    if (error) throw new Error(error.message);
    return data ? toPlace(data as PlaceRow) : null;
  },

  async deletePlace(id) {
    const { error } = await client.from('places').delete().eq('id', id);
    if (error) throw new Error(error.message);
    return true;
  },

  async createMaterialInquiry(input) {
    const { data, error } = await client
      .from('material_inquiries')
      .insert({
        name: input.name,
        email: input.email,
        company: input.company ?? null,
        species: input.species ?? null,
        dimensions: input.dimensions ?? null,
        quantity: input.quantity ?? null,
        timing: input.timing ?? null,
        details: input.details ?? null,
        user_id: input.userId ?? null,
      })
      .select('id, created_at')
      .single();
    if (error) throw new Error(error.message);
    const row = data as { id: string; created_at: string };
    return { ...input, id: row.id, createdAt: row.created_at } satisfies MaterialInquiry;
  },
  };
  return layer;
}

/** 写真を一括置換（編集時は既存削除→再挿入）。 */
async function replacePhotos(
  client: SupabaseClient,
  listingId: string,
  photos: ListingPhoto[]
): Promise<void> {
  await client.from('listing_photos').delete().eq('listing_id', listingId);
  if (photos.length === 0) return;
  const rows = photos.map((p, i) => ({
    listing_id: listingId,
    url: p.url,
    is_main: p.isMain,
    sort: i,
  }));
  const { error } = await client.from('listing_photos').insert(rows);
  if (error) throw new Error(`listing_photos 挿入失敗: ${error.message}`);
}

/** ミラー値を listings の snake_case 列へ展開する。null（irregular 等）なら空オブジェクト。 */
function mirrorColumns(
  mirror: ReturnType<typeof mirrorFromVariants>
): Record<string, unknown> {
  if (!mirror) return {};
  return {
    length_mm: mirror.lengthMm,
    width_mm: mirror.widthMm,
    thickness_mm: mirror.thicknessMm,
    stock: mirror.stock,
    price: mirror.price,
    price_unit: mirror.priceUnit,
  };
}

/** バリエーションを一括置換（編集時は既存削除→再挿入）。sort を 0 から振り直す。 */
async function replaceVariants(
  client: SupabaseClient,
  listingId: string,
  variants: ListingVariant[]
): Promise<void> {
  await client.from('listing_variants').delete().eq('listing_id', listingId);
  if (variants.length === 0) return;
  const rows = [...variants]
    .sort((a, b) => a.sort - b.sort)
    .map((v, i) => ({
      listing_id: listingId,
      length_mm: v.lengthMm,
      width_mm: v.widthMm,
      thickness_mm: v.thicknessMm,
      stock: v.stock,
      price: v.price,
      price_unit: v.priceUnit,
      label: v.label ?? null,
      sort: i,
    }));
  const { error } = await client.from('listing_variants').insert(rows);
  if (error) throw new Error(`listing_variants 挿入失敗: ${error.message}`);
}

// 型輸入の未使用警告回避（型のみ参照）。
export type { CreateListingInput, UpdateListingInput, CreatePurchaseRequestInput };
