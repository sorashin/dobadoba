// 材木屋の顔になる写真。プロフィールに写真の項目ができるまで、屋号で引き当てる。
// 置き場所は public/images/sellers/。

export interface SellerPhoto {
  src: string;
  /** 横長の枠で切り抜くときに見せたい位置（CSS の object-position） */
  focus?: string;
}

const PHOTOS: { match: RegExp; photo: SellerPhoto }[] = [
  { match: /森の座/, photo: { src: '/images/sellers/morinoza.jpg', focus: '50% 30%' } },
  { match: /盛木材/, photo: { src: '/images/sellers/morimoku.webp', focus: '50% 62%' } },
  { match: /ラーチ\s*アンド\s*パイン|larch/i, photo: { src: '/images/sellers/larch-and-pine.jpg', focus: '50% 36%' } },
];

/** 屋号に合う写真。無ければ undefined（出品の写真などで代える）。 */
export function sellerPhoto(companyName: string): SellerPhoto | undefined {
  return PHOTOS.find((p) => p.match.test(companyName))?.photo;
}
