import type {
  Listing,
  ListingFilter,
  ListingSort,
  ListingVariant,
  ListingWithSeller,
  MaterialInquiry,
  Place,
  PurchaseRequest,
  Seller,
  SellerAccount,
  SellerProfileInput,
} from '@/lib/types';
import { seedListings, seedPlaces, seedSellers } from '@/data/seed';
import { mirrorFromVariants } from '@/lib/format';
import { DataConflictError, type DataLayer } from './types';

// ===== インメモリストア =====
// モジュールスコープでシードから初期化。ミューテーションは dev サーバー生存中のみ保持。

const sellers = new Map<string, Seller>(seedSellers.map((s) => [s.id, s]));
const listings: Listing[] = seedListings.map((l) => ({ ...l, photos: [...l.photos] }));
// userId -> Set<listingId>
const favorites = new Map<string, Set<string>>();
const purchaseRequests: PurchaseRequest[] = [];
// sellerId -> 連絡先メール（Seller 本体には持たせない）
const sellerEmails = new Map<string, string>();
const places: Place[] = seedPlaces.map((p) => ({ ...p }));
const materialInquiries: MaterialInquiry[] = [];

let idCounter = 1000;
function nextId(prefix: string): string {
  idCounter += 1;
  return `${prefix}-${idCounter}`;
}

/** 新規パターンに id を振る（supabase の再挿入と同じく、保存のたびに振り直す）。 */
function withVariantIds(variants: ListingVariant[]): ListingVariant[] {
  return variants.map((v) => ({ ...v, id: nextId('variant') }));
}

function toAccount(seller: Seller): SellerAccount {
  return { ...seller, contactEmail: sellerEmails.get(seller.id) ?? '' };
}

function applySellerInput(id: string, input: SellerProfileInput): Seller {
  const { contactEmail, ...profile } = input;
  sellerEmails.set(id, contactEmail);
  const seller: Seller = { ...profile, id };
  sellers.set(id, seller);
  return seller;
}

function withSeller(listing: Listing): ListingWithSeller {
  const seller = sellers.get(listing.sellerId);
  if (!seller) {
    throw new Error(`seller not found: ${listing.sellerId}`);
  }
  return { ...listing, seller };
}

function applyFilter(list: Listing[], filter?: ListingFilter): Listing[] {
  const status = filter?.status ?? 'published';
  return list.filter((l) => {
    if (l.status !== status) return false;
    if (filter?.sellerId && l.sellerId !== filter.sellerId) return false;
    if (filter?.sawnOnly && !filter.irregularOnly && l.shape !== 'sawn') return false;
    if (filter?.irregularOnly && !filter.sawnOnly && l.shape !== 'irregular') return false;
    if (filter?.query) {
      const q = filter.query.trim().toLowerCase();
      if (q) {
        const hay = `${l.title} ${l.species}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
    }
    return true;
  });
}

function applySort(list: Listing[], sort?: ListingSort): Listing[] {
  const sorted = [...list];
  if (sort === 'price_asc') {
    sorted.sort((a, b) => a.price - b.price);
  } else {
    // newest（既定）
    sorted.sort((a, b) => new Date(b.postedAt).getTime() - new Date(a.postedAt).getTime());
  }
  return sorted;
}

export const mockDataLayer: DataLayer = {
  async getSellers() {
    return [...sellers.values()];
  },

  async getSeller(id) {
    return sellers.get(id) ?? null;
  },

  async getSellerAccounts() {
    return [...sellers.values()].map(toAccount);
  },

  async getSellerAccount(id) {
    const seller = sellers.get(id);
    return seller ? toAccount(seller) : null;
  },

  async createSeller(input) {
    const email = input.contactEmail.toLowerCase();
    if ([...sellerEmails.values()].some((e) => e.toLowerCase() === email)) {
      throw new DataConflictError('このメールアドレスの事業者は既に登録されています。');
    }
    return toAccount(applySellerInput(nextId('seller'), input));
  },

  async updateSeller(id, input) {
    if (!sellers.has(id)) return null;
    return toAccount(applySellerInput(id, input));
  },

  async getListings(filter, sort) {
    const filtered = applyFilter(listings, filter);
    const sorted = applySort(filtered, sort);
    return sorted.map(withSeller);
  },

  async getListing(id) {
    const found = listings.find((l) => l.id === id);
    return found ? withSeller(found) : null;
  },

  async getSellerListings(sellerId, includeAll = false) {
    const filtered = includeAll
      ? listings.filter((l) => l.sellerId === sellerId)
      : applyFilter(listings, { sellerId, status: 'published' });
    return applySort(filtered, 'newest').map(withSeller);
  },

  async getAllListings() {
    // 全出品者・全ステータス（admin 管理画面用）。
    return applySort([...listings], 'newest').map(withSeller);
  },

  async getRelatedListings(listing, limit = 6) {
    // 同じ出品者の他の材を優先、足りなければ同じ樹種
    const sameSeller = listings.filter(
      (l) => l.id !== listing.id && l.sellerId === listing.sellerId && l.status === 'published'
    );
    const sameSpecies = listings.filter(
      (l) =>
        l.id !== listing.id &&
        l.sellerId !== listing.sellerId &&
        l.species === listing.species &&
        l.status === 'published'
    );
    const combined = [...sameSeller, ...sameSpecies].slice(0, limit);
    return combined.map(withSeller);
  },

  async createListing(input) {
    // sawn は variants からミラー値（先頭寸法・在庫合計・最安価格）を listings 本体へ反映。
    const variants = withVariantIds(input.variants ?? []);
    const mirror = input.shape === 'sawn' ? mirrorFromVariants(variants) : null;
    const listing: Listing = {
      ...input,
      ...(mirror ?? {}),
      id: nextId('listing'),
      photos: [...input.photos],
      variants,
      postedAt: new Date().toISOString(),
    };
    listings.unshift(listing);
    return withSeller(listing);
  },

  async updateListing(id, patch) {
    const idx = listings.findIndex((l) => l.id === id);
    if (idx === -1) return null;
    const existing = listings[idx]!;
    // variants が来たらミラー値も更新する。
    const variants = patch.variants ? withVariantIds(patch.variants) : undefined;
    const mirror = variants ? mirrorFromVariants(variants) : null;
    const updated: Listing = {
      ...existing,
      ...patch,
      ...(mirror ?? {}),
      id: existing.id,
      photos: patch.photos ? [...patch.photos] : existing.photos,
      variants: variants ?? existing.variants,
    };
    listings[idx] = updated;
    return withSeller(updated);
  },

  async deleteListing(id) {
    const idx = listings.findIndex((l) => l.id === id);
    if (idx === -1) return false;
    listings.splice(idx, 1);
    return true;
  },

  async updateVariantStocks(listingId, stocks) {
    const idx = listings.findIndex((l) => l.id === listingId);
    if (idx === -1) return null;
    const existing = listings[idx]!;
    const byId = new Map(stocks.map((s) => [s.variantId, s.stock]));
    const variants = existing.variants.map((v) =>
      v.id && byId.has(v.id) ? { ...v, stock: byId.get(v.id)! } : v
    );
    const updated: Listing = {
      ...existing,
      variants,
      stock: variants.reduce((sum, v) => sum + v.stock, 0),
    };
    listings[idx] = updated;
    return withSeller(updated);
  },

  async toggleFavorite(userId, listingId) {
    let set = favorites.get(userId);
    if (!set) {
      set = new Set<string>();
      favorites.set(userId, set);
    }
    if (set.has(listingId)) {
      set.delete(listingId);
      return false;
    }
    set.add(listingId);
    return true;
  },

  async getFavoriteIds(userId) {
    return [...(favorites.get(userId) ?? new Set<string>())];
  },

  async getFavoriteListings(userId) {
    const ids = favorites.get(userId) ?? new Set<string>();
    return listings
      .filter((l) => ids.has(l.id) && l.status === 'published')
      .map(withSeller);
  },

  async createPurchaseRequest(input) {
    const req: PurchaseRequest = {
      ...input,
      id: nextId('req'),
      status: 'open',
      createdAt: new Date().toISOString(),
    };
    purchaseRequests.push(req);
    return req;
  },

  // mock はプロフィール未管理。フォームはユーザー入力に任せる。
  async getBuyerProfile() {
    return null;
  },

  async getAllPlaces() {
    return [...places];
  },

  async createPlace(input) {
    const place: Place = { ...input, id: nextId('place') };
    places.unshift(place);
    return place;
  },

  async updatePlace(id, input) {
    const idx = places.findIndex((p) => p.id === id);
    if (idx === -1) return null;
    const place: Place = { ...input, id };
    places[idx] = place;
    return place;
  },

  async deletePlace(id) {
    const idx = places.findIndex((p) => p.id === id);
    if (idx === -1) return false;
    places.splice(idx, 1);
    return true;
  },

  async createMaterialInquiry(input) {
    const inquiry: MaterialInquiry = {
      ...input,
      id: nextId('inquiry'),
      createdAt: new Date().toISOString(),
    };
    materialInquiries.push(inquiry);
    return inquiry;
  },
};
