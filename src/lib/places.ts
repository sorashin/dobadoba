// 地図に載せる場所の種類ラベルと入力の検証。管理画面・地図・/api/places で共有する。

import { isHttpUrl } from './sellerInput';
import type { PlaceInput, PlaceKind } from '@/lib/types';

export const PLACE_KIND_LABELS: Record<PlaceKind, string> = {
  shop: '店舗',
  building: '建物',
  maker: '職人・工房',
  other: 'その他',
};

export const PLACE_KINDS = Object.keys(PLACE_KIND_LABELS) as PlaceKind[];

function str(v: unknown): string {
  return typeof v === 'string' ? v.trim() : '';
}

function coord(v: unknown): number | null {
  const n = typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' ? Number(v) : NaN;
  return Number.isFinite(n) ? n : null;
}

export interface PlaceInputResult {
  input?: PlaceInput;
  error?: string;
}

/** 生ペイロードを検証して PlaceInput を組み立てる。 */
export function validatePlaceInput(payload: Record<string, unknown>): PlaceInputResult {
  const name = str(payload.name);
  if (!name) return { error: '名前を入力してください。' };
  if (name.length > 80) return { error: '名前は80文字以内で入力してください。' };

  const kindRaw = str(payload.kind);
  if (!PLACE_KINDS.includes(kindRaw as PlaceKind)) {
    return { error: '種類を選択してください。' };
  }

  const lat = coord(payload.lat);
  const lng = coord(payload.lng);
  if (lat === null || lng === null || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
    return { error: '地図で位置を指定してください。' };
  }

  const description = str(payload.description) || undefined;
  if (description && description.length > 500) {
    return { error: '説明は500文字以内で入力してください。' };
  }

  const url = str(payload.url) || undefined;
  if (url && !isHttpUrl(url)) {
    return { error: 'Webサイトは http:// または https:// から入力してください。' };
  }

  return {
    input: {
      name,
      kind: kindRaw as PlaceKind,
      description,
      locationLabel: str(payload.locationLabel) || undefined,
      lat,
      lng,
      url,
      published: payload.published !== false,
    },
  };
}
