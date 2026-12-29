// 出品者プロフィール入力の検証・正規化。フォームと /api/sellers で共有する。

import type { SellerProfileInput } from '@/lib/types';

export const SELLER_LIMITS = {
  companyName: 60,
  shortLabel: 4,
  locationLabel: 60,
  bio: 2000,
  catchCopy: 40,
  trade: 20,
  localWood: 2000,
  businessHours: 200,
  url: 300,
} as const;

export const DEFAULT_AVATAR_COLOR = '#6b4a2e';

function str(v: unknown): string {
  return typeof v === 'string' ? v.trim() : '';
}

function coord(v: unknown): number | null {
  const n = typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v) : NaN;
  return Number.isFinite(n) ? n : null;
}

export function isValidEmail(email: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email);
}

export function isHttpUrl(value: string): boolean {
  try {
    const u = new URL(value);
    return u.protocol === 'https:' || u.protocol === 'http:';
  } catch {
    return false;
  }
}

export interface SellerInputResult {
  input?: SellerProfileInput;
  /** 最初のエラーメッセージ（フォーム表示用） */
  error?: string;
}

/** 生ペイロードを検証して SellerProfileInput を組み立てる。 */
export function validateSellerInput(payload: Record<string, unknown>): SellerInputResult {
  const companyName = str(payload.companyName);
  if (!companyName) return { error: '屋号を入力してください。' };
  if (companyName.length > SELLER_LIMITS.companyName) {
    return { error: `屋号は${SELLER_LIMITS.companyName}文字以内で入力してください。` };
  }

  const shortLabel = str(payload.shortLabel) || companyName.slice(0, 2);
  if (shortLabel.length > SELLER_LIMITS.shortLabel) {
    return { error: `アイコンの文字は${SELLER_LIMITS.shortLabel}文字以内で入力してください。` };
  }

  // 色は style 属性へそのまま入るため、#RRGGBB 以外は受け付けない。
  const avatarColor = str(payload.avatarColor) || DEFAULT_AVATAR_COLOR;
  if (!/^#[0-9a-fA-F]{6}$/.test(avatarColor)) {
    return { error: 'アイコンの色が正しくありません。' };
  }

  const locationLabel = str(payload.locationLabel);
  if (!locationLabel) return { error: '所在地を入力してください。' };
  if (locationLabel.length > SELLER_LIMITS.locationLabel) {
    return { error: `所在地は${SELLER_LIMITS.locationLabel}文字以内で入力してください。` };
  }

  const lat = coord(payload.lat);
  const lng = coord(payload.lng);
  if (lat === null || lng === null || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
    return { error: '地図で位置を指定してください。' };
  }

  const bio = str(payload.bio) || undefined;
  if (bio && bio.length > SELLER_LIMITS.bio) {
    return { error: `紹介文は${SELLER_LIMITS.bio}文字以内で入力してください。` };
  }

  // キャッチコピーは改行で行を分けられる（各行の前後の空白は落とす）
  const catchCopy =
    (typeof payload.catchCopy === 'string' ? payload.catchCopy : '')
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean)
      .join('\n') || undefined;
  if (catchCopy && catchCopy.length > SELLER_LIMITS.catchCopy) {
    return { error: `キャッチコピーは${SELLER_LIMITS.catchCopy}文字以内で入力してください。` };
  }
  const trade = str(payload.trade) || undefined;
  if (trade && trade.length > SELLER_LIMITS.trade) {
    return { error: `業種は${SELLER_LIMITS.trade}文字以内で入力してください。` };
  }
  const localWood = str(payload.localWood) || undefined;
  if (localWood && localWood.length > SELLER_LIMITS.localWood) {
    return { error: `地域材への思いは${SELLER_LIMITS.localWood}文字以内で入力してください。` };
  }
  const businessHours = str(payload.businessHours) || undefined;
  if (businessHours && businessHours.length > SELLER_LIMITS.businessHours) {
    return { error: `営業時間は${SELLER_LIMITS.businessHours}文字以内で入力してください。` };
  }

  // リンクは href にそのまま入るので、http/https 以外は受け付けない。
  const urls: Record<'websiteUrl' | 'instagramUrl' | 'facebookUrl', string | undefined> = {
    websiteUrl: undefined,
    instagramUrl: undefined,
    facebookUrl: undefined,
  };
  const urlLabels = { websiteUrl: 'Web サイト', instagramUrl: 'Instagram', facebookUrl: 'Facebook' } as const;
  for (const key of Object.keys(urls) as (keyof typeof urls)[]) {
    const v = str(payload[key]);
    if (!v) continue;
    if (v.length > SELLER_LIMITS.url || !isHttpUrl(v)) {
      return { error: `${urlLabels[key]} の URL は https:// から始まる形で入力してください。` };
    }
    urls[key] = v;
  }

  const contactEmail = str(payload.contactEmail);
  if (!isValidEmail(contactEmail)) {
    return { error: 'メールアドレスを正しく入力してください。' };
  }

  return {
    input: {
      companyName,
      shortLabel,
      avatarColor,
      locationLabel,
      lat,
      lng,
      bio,
      catchCopy,
      trade,
      localWood,
      businessHours,
      ...urls,
      contactEmail,
    },
  };
}
