import type { ListingWithSeller, ModelOrientation, PriceUnit } from './types';
import {
  canSwitchPriceUnit,
  dimsLabel,
  formatPrice,
  mmRangeLabel,
  priceUnitLabel,
  sizeRange,
  timeAgo,
  variantLabel,
  volumePerUnit,
} from './format';

/** スペック表の1行 */
export interface SpecRow {
  k: string;
  v: string;
}

/** 詳細画面のパターン選択チップ1つ分の整形済みデータ。 */
export interface VariantView {
  id: string;
  label: string;
  /** 寸法サブラベル（例: 長2,000×幅180×厚20） */
  dimsLabel: string;
  stock: number;
  stockLine: string;
  price: number;
  priceUnit: PriceUnit;
  priceLabel: string;
  unitLabel: string;
  /** 概算計算用の1枚あたり材積（㎥） */
  volumePerUnit: number;
  /** 立米単価⇄1枚あたりの切り替えが可能か（per_m3 かつ材積あり）。 */
  canSwitchUnit: boolean;
}

/** RequestSheet / MediaViewer 等の island に渡す、整形済みの軽量データ。 */
export interface DetailView {
  id: string;
  title: string;
  species: string;
  shape: 'sawn' | 'irregular';
  isSawn: boolean;
  has3d: boolean;
  modelUrl?: string;
  modelFormat?: 'glb' | 'splat';
  modelOrientation?: ModelOrientation;
  modelPosterUrl?: string;
  stock: number;
  price: number;
  priceUnit: PriceUnit;
  /** 寸法ラベル（sawn: 「長2,000×幅150×厚30mm」、irregular: 空文字） */
  dimensionLabel: string;
  /** 概算計算用の1枚あたり材積（㎥）。sawn 以外は 0 */
  volumePerUnit: number;
  /** 立米単価⇄1枚あたりの切り替えが可能か（per_m3 かつ材積あり）。 */
  canSwitchUnit: boolean;
  priceLabel: string;
  unitLabel: string;
  shapeLabel: string;
  stockLine: string;
  minUnitLabel: string;
  postedLabel: string;
  /** 寸法・在庫・価格パターン（sawn のみ非空）。詳細画面のチップ選択に使う。 */
  variants: VariantView[];
  /** パターンが2件以上あるか（チップUIの出し分け）。 */
  hasMultipleVariants: boolean;
  /** メディアエリアに渡す写真URL列 */
  photos: string[];
  mainPhoto: string;
  seller: {
    id: string;
    companyName: string;
    shortLabel: string;
    avatarColor: string;
    locationLabel: string;
  };
}

/** 詳細ページのスペック表行（値があるもののみ）。 */
export function buildSpecRows(listing: ListingWithSeller): SpecRow[] {
  const rows: SpecRow[] = [
    { k: '樹種', v: listing.species },
    { k: '形状', v: listing.shape === 'sawn' ? '製材済み' : '不定形材（一点物）' },
  ];

  if (listing.shape === 'sawn') {
    const variants = listing.variants;
    if (variants.length > 1) {
      // 複数パターン: 個別寸法は選択チップ側に委ね、ここでは範囲と合計を示す。
      const r = sizeRange(listing);
      if (r) {
        rows.push({ k: '長さ', v: `${mmRangeLabel(r.lengthMin, r.lengthMax)} mm` });
        rows.push({ k: '幅', v: `${mmRangeLabel(r.widthMin, r.widthMax)} mm` });
        rows.push({ k: '厚み', v: `${mmRangeLabel(r.thicknessMin, r.thicknessMax)} mm` });
      }
      const totalStock = variants.reduce((sum, v) => sum + v.stock, 0);
      rows.push({ k: 'パターン数', v: `${variants.length} パターン` });
      rows.push({ k: '在庫合計', v: `${totalStock} 枚` });
    } else {
      if (listing.lengthMm) rows.push({ k: '長さ', v: `${listing.lengthMm.toLocaleString('ja-JP')} mm` });
      if (listing.widthMm) rows.push({ k: '幅', v: `${listing.widthMm.toLocaleString('ja-JP')} mm` });
      if (listing.thicknessMm) rows.push({ k: '厚み', v: `${listing.thicknessMm.toLocaleString('ja-JP')} mm` });
      const vol = volumePerUnit(listing);
      if (vol > 0) rows.push({ k: '材積', v: `約 ${vol.toFixed(4)} ㎥/枚` });
      rows.push({ k: '在庫', v: `${listing.stock} 枚` });
    }
  } else {
    rows.push({ k: 'サイズ', v: '3Dスキャン参照' });
    rows.push({ k: '在庫', v: '1 点' });
  }

  // 質感メタ（値があるもののみ行表示）
  if (listing.moisture) rows.push({ k: '含水率', v: listing.moisture });
  if (listing.dryness) rows.push({ k: '乾燥状態', v: listing.dryness });
  if (listing.heartwood) rows.push({ k: '赤身・白太', v: listing.heartwood });
  if (listing.knots) rows.push({ k: '節の状態', v: listing.knots });

  return rows;
}

/** 寸法ラベル（sawn かつ寸法あり: 「長2,000×幅150×厚30mm」、それ以外: 空文字）。 */
function dimensionLabel(listing: ListingWithSeller): string {
  if (
    listing.shape === 'sawn' &&
    listing.lengthMm &&
    listing.widthMm &&
    listing.thicknessMm
  ) {
    return `${dimsLabel({
      lengthMm: listing.lengthMm,
      widthMm: listing.widthMm,
      thicknessMm: listing.thicknessMm,
    })}mm`;
  }
  return '';
}

export function toDetailView(listing: ListingWithSeller): DetailView {
  const isSawn = listing.shape === 'sawn';
  const unitLabel = priceUnitLabel(listing.priceUnit);
  const main = listing.photos.find((p) => p.isMain) ?? listing.photos[0];

  // パターン整形（id を持つ＝DB保存済みのみ。sort順）。
  const variantViews: VariantView[] = isSawn
    ? [...listing.variants]
        .filter((v) => v.id)
        .sort((a, b) => a.sort - b.sort)
        .map((v) => {
          const vol = volumePerUnit(v);
          return {
            id: v.id!,
            label: variantLabel(v),
            dimsLabel: dimsLabel(v),
            stock: v.stock,
            stockLine: `在庫 ${v.stock} 枚`,
            price: v.price,
            priceUnit: v.priceUnit,
            priceLabel: formatPrice(v.price),
            unitLabel: priceUnitLabel(v.priceUnit),
            volumePerUnit: vol,
            canSwitchUnit: canSwitchPriceUnit(v.priceUnit, vol),
          };
        })
    : [];

  return {
    id: listing.id,
    title: listing.title,
    species: listing.species,
    shape: listing.shape,
    isSawn,
    has3d: Boolean(listing.modelUrl),
    modelUrl: listing.modelUrl,
    modelFormat: listing.modelFormat,
    modelOrientation: listing.modelOrientation,
    modelPosterUrl: listing.modelPosterUrl,
    stock: listing.stock,
    price: listing.price,
    priceUnit: listing.priceUnit,
    dimensionLabel: dimensionLabel(listing),
    volumePerUnit: volumePerUnit(listing),
    canSwitchUnit: canSwitchPriceUnit(listing.priceUnit, volumePerUnit(listing)),
    priceLabel: formatPrice(listing.price),
    unitLabel,
    shapeLabel: isSawn ? '製材済み' : '不定形材',
    stockLine: isSawn ? `在庫 ${listing.stock} 枚` : '一点物',
    minUnitLabel: listing.minUnitLabel,
    postedLabel: timeAgo(listing.postedAt),
    variants: variantViews,
    hasMultipleVariants: variantViews.length > 1,
    photos: listing.photos.map((p) => p.url),
    mainPhoto: main?.url ?? '',
    seller: {
      id: listing.seller.id,
      companyName: listing.seller.companyName,
      shortLabel: listing.seller.shortLabel,
      avatarColor: listing.seller.avatarColor,
      locationLabel: listing.seller.locationLabel,
    },
  };
}
