import type { ListingWithSeller, Seller } from '@/lib/types';
import { toCardView } from '@/lib/listingView';

/** 材木屋さんの紹介に使う要約。出品データから組み立てる（DB にない事実は足さない）。 */
export interface SellerSummary {
  seller: Seller;
  /** 公開中の材の件数 */
  count: number;
  /** 扱っている樹種（出品の新しい順・重複なし） */
  species: string[];
  /** 出品の写真（新しい順・重複なし） */
  photos: string[];
}

/** 材木屋ごとに、公開中の出品をまとめる。件数の多い順。 */
export function summarizeSellers(listings: ListingWithSeller[]): SellerSummary[] {
  const map = new Map<string, SellerSummary>();
  for (const l of listings) {
    let s = map.get(l.seller.id);
    if (!s) {
      s = { seller: l.seller, count: 0, species: [], photos: [] };
      map.set(l.seller.id, s);
    }
    s.count += 1;
    if (l.species && !s.species.includes(l.species)) s.species.push(l.species);
    const photo = toCardView(l).mainPhoto;
    if (photo && !s.photos.includes(photo)) s.photos.push(photo);
  }
  return [...map.values()].sort((a, b) => b.count - a.count);
}
