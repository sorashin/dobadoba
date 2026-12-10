import type { APIRoute } from 'astro';
import { DataConflictError, getData } from '@/lib/server/data';
import { getSession } from '@/lib/server/session';
import { canEditSellerProfile, isAdmin } from '@/lib/permissions';
import { validateSellerInput } from '@/lib/sellerInput';

export const prerender = false;

function json(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

/** 事業者の追加（運営のみ）。 */
export const POST: APIRoute = async ({ request, cookies, locals }) => {
  const data = getData(locals.runtime?.env);
  const session = await getSession({ locals, cookies, request });
  if (!session.user) return json({ error: 'unauthorized' }, 401);
  if (!isAdmin(session.user)) return json({ error: 'forbidden' }, 403);

  let payload: Record<string, unknown>;
  try {
    payload = await request.json();
  } catch {
    return json({ error: 'invalid_body' }, 400);
  }

  const { input, error } = validateSellerInput(payload);
  if (!input) return json({ error: 'validation', message: error }, 400);

  try {
    const seller = await data.createSeller(input);
    return json({ ok: true, id: seller.id }, 200);
  } catch (e) {
    if (e instanceof DataConflictError) return json({ error: 'conflict', message: e.message }, 409);
    throw e;
  }
};

/** プロフィールの更新（本人 or 運営。権限は canEditSellerProfile に集約）。 */
export const PATCH: APIRoute = async ({ request, cookies, locals }) => {
  const data = getData(locals.runtime?.env);
  const session = await getSession({ locals, cookies, request });
  if (!session.user) return json({ error: 'unauthorized' }, 401);

  let payload: Record<string, unknown>;
  try {
    payload = await request.json();
  } catch {
    return json({ error: 'invalid_body' }, 400);
  }

  const id = typeof payload.id === 'string' ? payload.id : '';
  if (!id) return json({ error: 'id_required' }, 400);
  if (!canEditSellerProfile(session.user, id)) return json({ error: 'forbidden' }, 403);

  const { input, error } = validateSellerInput(payload);
  if (!input) return json({ error: 'validation', message: error }, 400);

  const updated = await data.updateSeller(id, input);
  if (!updated) return json({ error: 'not_found' }, 404);
  return json({ ok: true, id: updated.id }, 200);
};
