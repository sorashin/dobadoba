import type { Listing, ListingVariant, PriceUnit } from './types';

/** 寸法のチップ用ラベル「長2,000×幅180×厚20」を生成（並びは長さ→幅→厚みで統一）。 */
export function dimsLabel(v: Pick<ListingVariant, 'thicknessMm' | 'widthMm' | 'lengthMm'>): string {
  return `長${mmLabel(v.lengthMm)}×幅${mmLabel(v.widthMm)}×厚${mmLabel(v.thicknessMm)}`;
}

/** パターンの表示ラベル。明示ラベルが無ければ寸法から「長2,000×幅180×厚20」を生成。 */
export function variantLabel(v: Pick<ListingVariant, 'label' | 'thicknessMm' | 'widthMm' | 'lengthMm'>): string {
  if (v.label && v.label.trim()) return v.label.trim();
  return dimsLabel(v);
}

/**
 * パターン配列から listings 側のミラー値（先頭寸法・在庫合計・最安価格）を算出する。
 * sawn の create/update で listings 本体へ反映するために使う。空配列なら null を返す。
 */
export function mirrorFromVariants(variants: ListingVariant[]): {
  lengthMm: number;
  widthMm: number;
  thicknessMm: number;
  stock: number;
  price: number;
  priceUnit: PriceUnit;
} | null {
  if (variants.length === 0) return null;
  const sorted = [...variants].sort((a, b) => a.sort - b.sort);
  const head = sorted[0]!;
  const stock = sorted.reduce((sum, v) => sum + (v.stock || 0), 0);
  const cheapest = sorted.reduce((min, v) => (v.price < min.price ? v : min), sorted[0]!);
  return {
    lengthMm: head.lengthMm,
    widthMm: head.widthMm,
    thicknessMm: head.thicknessMm,
    stock,
    price: cheapest.price,
    priceUnit: cheapest.priceUnit,
  };
}

/** 相対表記の出品日（「3日前」「2週間前」「1か月前」） */
export function timeAgo(iso: string, now: Date = new Date()): string {
  const then = new Date(iso).getTime();
  const diffMs = now.getTime() - then;
  const sec = Math.floor(diffMs / 1000);
  const min = Math.floor(sec / 60);
  const hour = Math.floor(min / 60);
  const day = Math.floor(hour / 24);
  const week = Math.floor(day / 7);
  const month = Math.floor(day / 30);
  const year = Math.floor(day / 365);

  if (sec < 60) return 'たった今';
  if (min < 60) return `${min}分前`;
  if (hour < 24) return `${hour}時間前`;
  if (day < 7) return `${day}日前`;
  if (week < 5) return `${week}週間前`;
  if (month < 12) return `${month}か月前`;
  return `${year}年前`;
}

/** 価格を ¥80,000 のように整形 */
export function formatPrice(price: number): string {
  return `¥${price.toLocaleString('ja-JP')}`;
}

/** mm 値を桁区切り整形（「2,000」）。単位「mm」は付けない。 */
export function mmLabel(value: number): string {
  return value.toLocaleString('ja-JP');
}

/** 価格単位の表示（per_m3 → /㎥, per_item → 空文字） */
export function priceUnitLabel(unit: PriceUnit): string {
  return unit === 'per_m3' ? '/㎥' : '';
}

/** 価格表示の単位切り替え。'volume'=立米単価そのまま, 'piece'=1枚あたり。 */
export type PriceDisplayMode = 'volume' | 'piece';

/**
 * 1枚あたりの価格（円）。per_m3 は 立米単価×材積、per_item は単価そのまま。
 * 材積が無い（寸法未設定）場合は元の単価をそのまま返す。
 */
export function pricePerPiece(
  priceUnit: PriceUnit,
  price: number,
  volume: number
): number {
  if (priceUnit !== 'per_m3' || volume <= 0) return price;
  return Math.round(price * volume);
}

/**
 * 価格ラベルと単位ラベルを表示モードに応じて返す。
 * piece かつ per_m3 のときだけ「1枚あたり」に換算し、それ以外は volume と同じ。
 * per_item はどちらのモードでも単価そのまま（切り替え不可）。
 */
export function priceDisplay(
  priceUnit: PriceUnit,
  price: number,
  volume: number,
  mode: PriceDisplayMode
): { priceLabel: string; unitLabel: string } {
  if (mode === 'piece' && priceUnit === 'per_m3' && volume > 0) {
    return { priceLabel: formatPrice(pricePerPiece(priceUnit, price, volume)), unitLabel: '/枚' };
  }
  return { priceLabel: formatPrice(price), unitLabel: priceUnitLabel(priceUnit) };
}

/** per_m3 かつ材積があり、1枚あたり換算に意味がある（切り替え可能）か。 */
export function canSwitchPriceUnit(priceUnit: PriceUnit, volume: number): boolean {
  return priceUnit === 'per_m3' && volume > 0;
}

/** 価格帯の計算元（1パターン分の単価と材積）。 */
export interface PriceOption {
  priceUnit: PriceUnit;
  price: number;
  /** 1枚あたりの材積（㎥）。寸法が無ければ 0 */
  volume: number;
}

/** 在庫のあるパターン。全パターン在庫切れなら全件を返す（表示を空にしないため）。 */
export function availableVariants(variants: ListingVariant[]): ListingVariant[] {
  const inStock = variants.filter((v) => v.stock > 0);
  return inStock.length > 0 ? inStock : variants;
}

/** 出品の価格帯の計算元。パターンがあれば在庫のあるパターンごと、無ければ出品本体の単価。 */
export function priceOptionsOf(
  listing: Pick<Listing, 'variants' | 'priceUnit' | 'price' | 'lengthMm' | 'widthMm' | 'thicknessMm'>
): PriceOption[] {
  if (listing.variants.length > 0) {
    return availableVariants(listing.variants).map((v) => ({
      priceUnit: v.priceUnit,
      price: v.price,
      volume: volumePerUnit(v),
    }));
  }
  return [{ priceUnit: listing.priceUnit, price: listing.price, volume: volumePerUnit(listing) }];
}

/**
 * 表示モードに応じた価格の最小・最大。
 * ㎥単価と本単価が混在すると㎥では比べられないため、'volume' でも1枚あたりで揃える。
 * 寸法が無く1枚あたりに換算できないパターンがあれば単価のまま扱う。
 */
export function priceBounds(
  options: PriceOption[],
  mode: PriceDisplayMode
): { min: number; max: number; basis: 'volume' | 'piece' } {
  const allVolume = options.every((o) => o.priceUnit === 'per_m3');
  const canConvert = options.every((o) => o.priceUnit !== 'per_m3' || o.volume > 0);
  const basis = !canConvert || (mode === 'volume' && allVolume) ? 'volume' : 'piece';
  const amounts = options.map((o) =>
    basis === 'volume' ? o.price : pricePerPiece(o.priceUnit, o.price, o.volume)
  );
  return { min: Math.min(...amounts), max: Math.max(...amounts), basis };
}

/** 価格帯のラベル（「¥160〜¥720」「/枚」）。全パターン同額なら単一の価格で表示する。 */
export function priceRangeDisplay(
  options: PriceOption[],
  mode: PriceDisplayMode
): { priceLabel: string; unitLabel: string } {
  const { min, max, basis } = priceBounds(options, mode);
  const hasVolumePrice = options.some((o) => o.priceUnit === 'per_m3');
  return {
    priceLabel: min === max ? formatPrice(min) : `${formatPrice(min)}〜${formatPrice(max)}`,
    unitLabel: hasVolumePrice ? (basis === 'volume' ? '/㎥' : '/枚') : '',
  };
}

/** 1枚あたりの材積（㎥）。寸法が無ければ 0 */
export function volumePerUnit(listing: {
  lengthMm?: number;
  widthMm?: number;
  thicknessMm?: number;
}): number {
  const { lengthMm, widthMm, thicknessMm } = listing;
  if (!lengthMm || !widthMm || !thicknessMm) return 0;
  return (lengthMm * widthMm * thicknessMm) / 1e9;
}

/**
 * 概算総額のコア計算。per_m3 は 単価×材積×数量、per_item は 単価×数量。
 * Listing / ListingVariant / CartItem いずれもこの1関数に集約する（表示と保存額の一致を担保）。
 */
export function estimateAmount(
  priceUnit: PriceUnit,
  price: number,
  volume: number,
  qty: number
): number {
  return priceUnit === 'per_m3' ? Math.round(price * volume) * qty : price * qty;
}

/** 概算総額（Listing 版）。 */
export function estimateTotal(listing: Listing, qty: number): number {
  return estimateAmount(listing.priceUnit, listing.price, volumePerUnit(listing), qty);
}

/** 概算総額（パターン版）。 */
export function estimateVariantTotal(variant: ListingVariant, qty: number): number {
  return estimateAmount(variant.priceUnit, variant.price, volumePerUnit(variant), qty);
}

/** 出品のサイズ範囲（長さ/幅/厚み それぞれの min/max, mm）。 */
export interface SizeRange {
  lengthMin: number;
  lengthMax: number;
  widthMin: number;
  widthMax: number;
  thicknessMin: number;
  thicknessMax: number;
}

/**
 * 在庫のあるパターンを跨いだサイズ範囲。パターンが空なら本体のミラー値で代替する。
 * 寸法が無い出品（irregular）は null。
 */
export function sizeRange(
  listing: Pick<Listing, 'variants' | 'lengthMm' | 'widthMm' | 'thicknessMm'>
): SizeRange | null {
  const dims =
    listing.variants.length > 0
      ? availableVariants(listing.variants).map((v) => ({
          l: v.lengthMm,
          w: v.widthMm,
          t: v.thicknessMm,
        }))
      : listing.lengthMm && listing.widthMm && listing.thicknessMm
        ? [{ l: listing.lengthMm, w: listing.widthMm, t: listing.thicknessMm }]
        : [];
  if (dims.length === 0) return null;
  const ls = dims.map((d) => d.l);
  const ws = dims.map((d) => d.w);
  const ts = dims.map((d) => d.t);
  return {
    lengthMin: Math.min(...ls),
    lengthMax: Math.max(...ls),
    widthMin: Math.min(...ws),
    widthMax: Math.max(...ws),
    thicknessMin: Math.min(...ts),
    thicknessMax: Math.max(...ts),
  };
}

/** 寸法の範囲ラベル（「1,000〜2,000」）。同値なら単一の値。単位は付けない。 */
export function mmRangeLabel(min: number, max: number): string {
  return min === max ? mmLabel(min) : `${mmLabel(min)}〜${mmLabel(max)}`;
}

/** 寸法のサブラベル（製材済み: 長さ/幅/厚み を範囲で、不定形材: 一点物表記） */
export function dimensionsLabel(listing: Listing): string {
  const r = listing.shape === 'sawn' ? sizeRange(listing) : null;
  if (!r) return '不定形材・一点物';
  return `長さ ${mmRangeLabel(r.lengthMin, r.lengthMax)}｜幅 ${mmRangeLabel(r.widthMin, r.widthMax)}｜厚み ${mmRangeLabel(r.thicknessMin, r.thicknessMax)}`;
}
