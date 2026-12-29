import type { APIRoute } from 'astro';
import { getData } from '@/lib/server/data';
import { getSession } from '@/lib/server/session';
import { isAdmin } from '@/lib/permissions';
import { validatePlaceInput } from '@/lib/places';

export const prerender = false;

function json(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

/** リクエストを運営に限定し、JSON ボディを取り出す。 */
async function adminBody(
  context: Parameters<APIRoute>[0]
): Promise<{ body: Record<string, unknown> } | { response: Response }> {
  const session = await getSession(context);
  if (!session.user) return { response: json({ error: 'unauthorized' }, 401) };
  if (!isAdmin(session.user)) return { response: json({ error: 'forbidden' }, 403) };
  try {
    return { body: await context.request.json() };
  } catch {
    return { response: json({ error: 'invalid_body' }, 400) };
  }
}

/** 場所の追加（運営のみ）。 */
export const POST: APIRoute = async (context) => {
  const auth = await adminBody(context);
  if ('response' in auth) return auth.response;

  const { input, error } = validatePlaceInput(auth.body);
  if (!input) return json({ error: 'validation', message: error }, 400);

  const place = await getData(context.locals.runtime?.env).createPlace(input);
  return json({ ok: true, place }, 200);
};

/** 場所の更新（運営のみ）。 */
export const PATCH: APIRoute = async (context) => {
  const auth = await adminBody(context);
  if ('response' in auth) return auth.response;

  const id = typeof auth.body.id === 'string' ? auth.body.id : '';
  if (!id) return json({ error: 'id_required' }, 400);

  const { input, error } = validatePlaceInput(auth.body);
  if (!input) return json({ error: 'validation', message: error }, 400);

  const place = await getData(context.locals.runtime?.env).updatePlace(id, input);
  if (!place) return json({ error: 'not_found' }, 404);
  return json({ ok: true, place }, 200);
};

/** 場所の削除（運営のみ）。 */
export const DELETE: APIRoute = async (context) => {
  const auth = await adminBody(context);
  if ('response' in auth) return auth.response;

  const id = typeof auth.body.id === 'string' ? auth.body.id : '';
  if (!id) return json({ error: 'id_required' }, 400);

  const ok = await getData(context.locals.runtime?.env).deletePlace(id);
  return json({ ok }, 200);
};
