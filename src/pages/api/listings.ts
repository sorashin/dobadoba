import type { APIRoute } from 'astro';
import { getData } from '@/lib/server/data';
import { getSession } from '@/lib/server/session';
import {
  validateListingPayload,
  buildUpdateInput,
  type ListingFormPayload,
} from '@/lib/listingInput';
import type { UpdateListingInput, VariantStockInput } from '@/lib/server/data';
import type { ListingStatus } from '@/lib/types';
import { canEditListing, canManageListings, isAdmin } from '@/lib/permissions';

export const prerender = false;

function json(body: unknown, status: number): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

const VALID_STATUS: ListingStatus[] = ['published', 'closed', 'sold'];

/** 公開中のまま在庫が0になったら売切れにする。それ以外（再入荷時を含む）は変えない。 */
function statusAfterStockChange(status: ListingStatus, totalStock: number): ListingStatus {
  return status === 'published' && totalStock <= 0 ? 'sold' : status;
}

/** 在庫更新の入力を検証する。不正なら null。 */
function parseStocks(raw: unknown): VariantStockInput[] | null {
  if (!Array.isArray(raw) || raw.length === 0) return null;
  const stocks: VariantStockInput[] = [];
  for (const item of raw) {
    const { variantId, stock } = (item ?? {}) as { variantId?: unknown; stock?: unknown };
    if (typeof variantId !== 'string' || !variantId) return null;
    if (typeof stock !== 'number' || !Number.isInteger(stock) || stock < 0) return null;
    stocks.push({ variantId, stock });
  }
  return stocks;
}

/** 新規出品。seller は自分の名義で、admin は指定した出品者の名義で代理出品する。 */
export const POST: APIRoute = async ({ request, cookies, locals }) => {
  const data = getData(locals.runtime?.env);
  const session = await getSession({ locals, cookies, request });
  if (!session.user) return json({ error: 'unauthorized' }, 401);
  if (!canManageListings(session.user)) return json({ error: 'forbidden' }, 403);

  let payload: ListingFormPayload & { sellerId?: unknown };
  try {
    payload = await request.json();
  } catch {
    return json({ error: 'invalid_body' }, 400);
  }

  // 名義の解決。ペイロードの sellerId を信用するのは admin のときだけ。
  let sellerId = session.user.sellerProfile?.sellerId;
  if (isAdmin(session.user)) {
    const requested = typeof payload.sellerId === 'string' ? payload.sellerId : '';
    const seller = requested ? await data.getSellerAccount(requested) : null;
    if (!seller) {
      return json({ error: 'validation', message: '出品者を選択してください。' }, 400);
    }
    sellerId = seller.id;
  }
  if (!sellerId) return json({ error: 'forbidden' }, 403);

  const result = validateListingPayload(payload, sellerId);
  if (!result.ok || !result.input) {
    return json({ error: 'validation', message: result.error }, 400);
  }
  if (result.input.shape === 'sawn' && result.input.stock < 1) {
    return json({ error: 'validation', message: '在庫を1枚以上入力してください。' }, 400);
  }

  const created = await data.createListing(result.input);
  return json({ ok: true, id: created.id }, 200);
};

/** 出品の更新（自分の出品 or admin。権限は canEditListing に集約）。フルフォーム更新 or ステータスのみ変更。 */
export const PATCH: APIRoute = async ({ request, cookies, locals }) => {
  const data = getData(locals.runtime?.env);
  const session = await getSession({ locals, cookies, request });
  if (!session.user) return json({ error: 'unauthorized' }, 401);

  let body: ListingFormPayload & {
    id?: unknown;
    status?: unknown;
    statusOnly?: unknown;
    stockOnly?: unknown;
    stocks?: unknown;
  };
  try {
    body = await request.json();
  } catch {
    return json({ error: 'invalid_body' }, 400);
  }

  const id = typeof body.id === 'string' ? body.id : '';
  if (!id) return json({ error: 'id_required' }, 400);

  // 取得（getListing は status 問わず引ける）→ 編集権限チェック。
  const existing = await data.getListing(id);
  if (!existing) return json({ error: 'not_found' }, 404);
  if (!canEditListing(session.user, existing)) return json({ error: 'forbidden' }, 403);

  // ステータスのみ変更モード。
  if (body.statusOnly === true) {
    const status = body.status;
    if (typeof status !== 'string' || !VALID_STATUS.includes(status as ListingStatus)) {
      return json({ error: 'invalid_status' }, 400);
    }
    const updated = await data.updateListing(id, { status: status as ListingStatus });
    return json({ ok: true, id, status: updated?.status }, 200);
  }

  // 在庫のみ変更モード（出品管理の一覧更新）。パターン id は維持する。
  if (body.stockOnly === true) {
    const stocks = parseStocks(body.stocks);
    if (!stocks) return json({ error: 'invalid_stocks' }, 400);
    const updated = await data.updateVariantStocks(id, stocks);
    if (!updated) return json({ error: 'not_found' }, 404);
    const status = statusAfterStockChange(existing.status, updated.stock);
    if (status !== updated.status) await data.updateListing(id, { status });
    return json({ ok: true, id, stock: updated.stock, status }, 200);
  }

  // フルフォーム更新。出品者は既存を維持する（admin が他人の出品を編集しても所有者は変わらない）。
  const result = validateListingPayload(body, existing.sellerId);
  if (!result.ok || !result.input) {
    return json({ error: 'validation', message: result.error }, 400);
  }
  const patch: UpdateListingInput = buildUpdateInput(result.input);
  // ステータスはフォームでは変更しない（在庫が0になった場合のみ売切れへ）。
  patch.status = statusAfterStockChange(existing.status, result.input.stock);
  const updated = await data.updateListing(id, patch);
  return json({ ok: true, id: updated?.id }, 200);
};

/** 出品の削除（自分の出品 or admin。権限は canEditListing に集約）。 */
export const DELETE: APIRoute = async ({ request, cookies, locals }) => {
  const data = getData(locals.runtime?.env);
  const session = await getSession({ locals, cookies, request });
  if (!session.user) return json({ error: 'unauthorized' }, 401);

  let body: { id?: unknown };
  try {
    body = await request.json();
  } catch {
    return json({ error: 'invalid_body' }, 400);
  }
  const id = typeof body.id === 'string' ? body.id : '';
  if (!id) return json({ error: 'id_required' }, 400);

  const existing = await data.getListing(id);
  if (!existing) return json({ error: 'not_found' }, 404);
  if (!canEditListing(session.user, existing)) return json({ error: 'forbidden' }, 403);

  const ok = await data.deleteListing(id);
  return json({ ok }, 200);
};
