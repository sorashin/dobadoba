// 欲しい材の問い合わせの通知を GAS Web App へ POST する（蓄積と運営宛メールは GAS 側が担う）。

import type { MaterialInquiry } from '@/lib/types';
import { sendToGas } from './cartRequestWebhook';

/**
 * 問い合わせを GAS へ通知する。GAS_WEBHOOK_URL 未設定時はスタブログのみ。
 * 通知に失敗しても問い合わせは DB に保存済みなので、例外は投げない。
 */
export async function postMaterialInquiryToWebhook(
  inquiry: MaterialInquiry,
  env?: Record<string, string | undefined>
): Promise<void> {
  const url = env?.GAS_WEBHOOK_URL;
  if (!url) {
    console.log('[inquiry-webhook:stub] 欲しい材の問い合わせ（GAS_WEBHOOK_URL 未設定）');
    console.log(`  from: ${inquiry.name} <${inquiry.email}>`);
    console.log(`  species: ${inquiry.species ?? '-'} / dimensions: ${inquiry.dimensions ?? '-'}`);
    return;
  }

  const { userId: _userId, ...body } = inquiry;
  await sendToGas(url, env?.GAS_WEBHOOK_TOKEN, { type: 'material_inquiry', ...body }, 'inquiry-webhook');
}
