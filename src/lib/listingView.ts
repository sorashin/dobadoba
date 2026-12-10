import type { ListingWithSeller } from './types';
import {
  canSwitchPriceUnit,
  dimensionsLabel,
  priceOptionsOf,
  priceRangeDisplay,
  sizeRange,
  timeAgo,
  type PriceOption,
  type SizeRange,
} from './format';
import { classifySpecies, type WoodClass } from './species';

/** クライアント island に渡すための、表示用に整形済みの軽量データ。 */
export interface ListingCardView {
  id: string;
  title: string;
  species: string;
  /** 樹種の分類（針葉樹/広葉樹/未分類）。分類フィルタに使う。 */
  woodClass: WoodClass;
  shape: 'sawn' | 'irregular';
  isSawn: boolean;
  /** サイズ範囲（sawn は在庫のあるパターン跨ぎ、irregular は null）。サイズ絞り込みに使う。 */
  sizeRange: SizeRange | null;
  has3d: boolean;
  stock: number;
  /** 価格帯の計算元（パターンごとの単価と材積）。表示モードに応じた価格の算出に使う。 */
  priceOptions: PriceOption[];
  /** 立米単価⇄1枚あたりの切り替えが可能か（いずれかのパターンが per_m3 かつ材積あり）。 */
  canSwitchUnit: boolean;
  /** 価格ラベル（1枚あたり）。切り替えできない静的な表示（関連在庫など）で使う。 */
  priceLabel: string;
  unitLabel: string;
  dimensionsLabel: string;
  minUnitLabel: string;
  postedLabel: string;
  /** 出品日時（ISO）。新着順ソートに使う。 */
  postedAt: string;
  mainPhoto: string;
  seller: {
    id: string;
    companyName: string;
    shortLabel: string;
    avatarColor: string;
    lat: number;
    lng: number;
  };
}

export function toCardView(listing: ListingWithSeller): ListingCardView {
  const isSawn = listing.shape === 'sawn';
  const priceOptions = priceOptionsOf(listing);
  const staticPrice = priceRangeDisplay(priceOptions, 'piece');
  const main = listing.photos.find((p) => p.isMain) ?? listing.photos[0];
  // 3Dモデルがある出品はそのプレビュー画像を1枚目（サムネ）に。無ければ写真1枚目。
  const thumbnail = listing.modelPosterUrl ?? main?.url ?? '';
  return {
    id: listing.id,
    title: listing.title,
    species: listing.species,
    woodClass: classifySpecies(listing.species),
    shape: listing.shape,
    isSawn,
    sizeRange: sizeRange(listing),
    has3d: Boolean(listing.modelUrl),
    stock: listing.stock,
    priceOptions,
    canSwitchUnit: priceOptions.some((o) => canSwitchPriceUnit(o.priceUnit, o.volume)),
    priceLabel: staticPrice.priceLabel,
    unitLabel: staticPrice.unitLabel,
    dimensionsLabel: dimensionsLabel(listing),
    minUnitLabel: listing.minUnitLabel,
    postedLabel: `${timeAgo(listing.postedAt)}出品`,
    postedAt: listing.postedAt,
    mainPhoto: thumbnail,
    seller: {
      id: listing.seller.id,
      companyName: listing.seller.companyName,
      shortLabel: listing.seller.shortLabel,
      avatarColor: listing.seller.avatarColor,
      lat: listing.seller.lat,
      lng: listing.seller.lng,
    },
  };
}
