// 「仲間たち」の地図のピンと、サムネイルの丸いバッジで共通に使う、種類ごとの絵・名前・色。
// 材木屋＝木／お店＝店先／展示・イベント＝旗／つくったもの＝箱。

export type NakamaKind = 'seller' | 'shop' | 'event' | 'work';

const stroke = (d: string) =>
  `<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${d}"/></svg>`;

export const NAKAMA_ICON: Record<NakamaKind, string> = {
  seller:
    '<svg width="18" height="20" viewBox="0 0 18 20" fill="currentColor" aria-hidden="true"><path d="M9 1l5.2 6.6h-2.6l4 5.6H11v5.3H7v-5.3H2.4l4-5.6H3.8Z"/></svg>',
  shop: stroke(
    'M2.4 7l1.3-4.2h10.6L15.6 7M2.4 7a2.1 2.1 0 0 0 4.4 0 2.2 2.2 0 0 0 4.4 0 2.1 2.1 0 0 0 4.4 0M3.7 9.3v6.1h10.6V9.3M7.5 15.4v-3.3h3v3.3',
  ),
  event: stroke('M4.2 16.2V2.4M4.2 3.2h9.9l-2.4 3.2 2.4 3.2H4.2'),
  work: stroke('M9 2.2l6 3.4v6.8l-6 3.4-6-3.4V5.6ZM3 5.6L9 9l6-3.4M9 9v6.8'),
};

export const NAKAMA_LABEL: Record<NakamaKind, string> = {
  seller: '材木屋',
  shop: 'お店',
  event: '展示・イベント',
  work: 'つくったもの',
};

export const NAKAMA_COLOR: Record<NakamaKind, string> = {
  seller: '#a5502c',
  shop: '#1c1b18',
  event: '#5d6b45',
  work: '#8a8272',
};
