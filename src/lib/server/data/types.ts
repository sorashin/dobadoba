import type {
  Listing,
  ListingFilter,
  ListingSort,
  ListingWithSeller,
  MaterialInquiry,
  MaterialInquiryInput,
  Place,
  PlaceInput,
  PurchaseRequest,
  Seller,
  SellerAccount,
  SellerProfileInput,
} from '@/lib/types';

/** 新規出品の入力（id / postedAt はストア側で採番） */
export type CreateListingInput = Omit<Listing, 'id' | 'postedAt'>;

/** 出品の部分更新 */
export type UpdateListingInput = Partial<Omit<Listing, 'id' | 'postedAt' | 'sellerId'>>;

/** 購入リクエストの入力（id / status / createdAt はストア側で付与） */
export type CreatePurchaseRequestInput = Omit<
  PurchaseRequest,
  'id' | 'status' | 'createdAt'
>;

/** 購入者情報フォームの初期値に使う、profiles の軽量ビュー。 */
export interface BuyerProfile {
  /** 表示名（氏名の初期値） */
  displayName: string;
  /** 会社名（法人時の初期値。無ければ空） */
  companyName: string;
  /** 連絡先メール（自動返信の宛先初期値。無ければ空） */
  contactEmail: string;
}

/** メールアドレスの重複など、入力を変えれば解決する衝突。API は 409 とメッセージで返す。 */
export class DataConflictError extends Error {}

/** パターンごとの在庫更新。 */
export interface VariantStockInput {
  variantId: string;
  stock: number;
}

/** データ層の共通インターフェース（mock / supabase で実装を切り替え） */
export interface DataLayer {
  getSellers(): Promise<Seller[]>;
  getSeller(id: string): Promise<Seller | null>;
  /** 管理画面用の出品者一覧（連絡先つき）。 */
  getSellerAccounts(): Promise<SellerAccount[]>;
  /** 管理画面用の出品者1件。出品者ロールでなければ null。 */
  getSellerAccount(id: string): Promise<SellerAccount | null>;
  /**
   * 出品者を追加する（運営用）。contactEmail はログイン用アカウントにも使う。
   * 既存アカウントがあれば出品者に切り替える。既に出品者か管理者なら DataConflictError。
   */
  createSeller(input: SellerProfileInput): Promise<SellerAccount>;
  updateSeller(id: string, input: SellerProfileInput): Promise<SellerAccount | null>;

  getListings(filter?: ListingFilter, sort?: ListingSort): Promise<ListingWithSeller[]>;
  getListing(id: string): Promise<ListingWithSeller | null>;
  /** 出品者の出品一覧。includeAll=true で公開停止/売切れも含む（管理画面用）。 */
  getSellerListings(sellerId: string, includeAll?: boolean): Promise<ListingWithSeller[]>;
  /** 全出品者の出品一覧（admin の横断管理画面用）。全ステータスを含む。 */
  getAllListings(): Promise<ListingWithSeller[]>;
  getRelatedListings(listing: Listing, limit?: number): Promise<ListingWithSeller[]>;

  createListing(input: CreateListingInput): Promise<ListingWithSeller>;
  updateListing(id: string, patch: UpdateListingInput): Promise<ListingWithSeller | null>;
  deleteListing(id: string): Promise<boolean>;
  /** パターンの在庫だけを更新する（id は維持）。出品本体の在庫合計も揃える。 */
  updateVariantStocks(
    listingId: string,
    stocks: VariantStockInput[]
  ): Promise<ListingWithSeller | null>;

  toggleFavorite(userId: string, listingId: string): Promise<boolean>;
  getFavoriteIds(userId: string): Promise<string[]>;
  getFavoriteListings(userId: string): Promise<ListingWithSeller[]>;

  createPurchaseRequest(input: CreatePurchaseRequestInput): Promise<PurchaseRequest>;

  /** 購入者情報フォームの初期値（profiles）。無ければ null。 */
  getBuyerProfile(userId: string): Promise<BuyerProfile | null>;

  /** 管理画面用の全件（非公開を含む）。 */
  getAllPlaces(): Promise<Place[]>;
  createPlace(input: PlaceInput): Promise<Place>;
  updatePlace(id: string, input: PlaceInput): Promise<Place | null>;
  deletePlace(id: string): Promise<boolean>;

  createMaterialInquiry(input: MaterialInquiryInput): Promise<MaterialInquiry>;
}
