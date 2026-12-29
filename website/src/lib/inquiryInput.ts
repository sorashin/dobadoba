// 欲しい材の問い合わせ入力の検証・正規化。フォームと /api/material-inquiry で共有する。

import type { MaterialInquiryInput } from '@/lib/types';
import { isValidEmail } from '@/lib/sellerInput';

/** 1行の項目の上限文字数。 */
const MAX_SHORT = 200;
/** 用途・詳細の上限文字数。 */
export const MAX_INQUIRY_DETAILS = 2000;

function str(v: unknown): string {
  return typeof v === 'string' ? v.trim() : '';
}

export interface InquiryInputResult {
  input?: Omit<MaterialInquiryInput, 'userId'>;
  error?: string;
}

/**
 * 生ペイロードを検証する。氏名とメールは必須。
 * 探している材は、樹種か用途・詳細のどちらかがあれば受け付ける（樹種が決まっていない相談もあるため）。
 */
export function validateInquiryInput(payload: Record<string, unknown>): InquiryInputResult {
  const name = str(payload.name);
  if (!name) return { error: 'お名前を入力してください。' };

  const email = str(payload.email);
  if (!isValidEmail(email)) return { error: 'メールアドレスを正しく入力してください。' };

  const species = str(payload.species);
  const details = str(payload.details);
  if (!species && !details) {
    return { error: '探している樹種、または用途・詳細を入力してください。' };
  }
  if (details.length > MAX_INQUIRY_DETAILS) {
    return { error: `用途・詳細は${MAX_INQUIRY_DETAILS}文字以内で入力してください。` };
  }

  const company = str(payload.company);
  const dimensions = str(payload.dimensions);
  const quantity = str(payload.quantity);
  const timing = str(payload.timing);
  if ([name, email, company, species, dimensions, quantity, timing].some((v) => v.length > MAX_SHORT)) {
    return { error: `各項目は${MAX_SHORT}文字以内で入力してください。` };
  }

  return {
    input: {
      name,
      email,
      company: company || undefined,
      species: species || undefined,
      dimensions: dimensions || undefined,
      quantity: quantity || undefined,
      timing: timing || undefined,
      details: details || undefined,
    },
  };
}
