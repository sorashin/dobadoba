import type { APIRoute } from 'astro';
import { getData } from '@/lib/server/data';
import { getSession } from '@/lib/server/session';
import { validateInquiryInput } from '@/lib/inquiryInput';
import { postMaterialInquiryToWebhook } from '@/lib/server/materialInquiryWebhook';

export const prerender = false;

function json(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

/** 欲しい材の問い合わせ。ログインなしでも送れる。DB に保存してから GAS へ通知する。 */
export const POST: APIRoute = async ({ request, cookies, locals }) => {
  const env = locals.runtime?.env;

  let payload: Record<string, unknown>;
  try {
    payload = await request.json();
  } catch {
    return json({ error: 'invalid_body' }, 400);
  }

  // 人には見えない項目に入力があるのはボットなので、成功を装って何もしない。
  if (typeof payload.website === 'string' && payload.website !== '') {
    return json({ ok: true }, 200);
  }

  const { input, error } = validateInquiryInput(payload);
  if (!input) return json({ error: 'validation', message: error }, 400);

  const session = await getSession({ locals, cookies, request });
  const inquiry = await getData(env).createMaterialInquiry({
    ...input,
    userId: session.user?.id,
  });
  await postMaterialInquiryToWebhook(inquiry, env);

  return json({ ok: true }, 200);
};
