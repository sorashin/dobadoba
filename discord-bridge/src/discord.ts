// Discord の Interactions（HTTP 方式）まわり

export const InteractionType = { PING: 1, APPLICATION_COMMAND: 2 } as const;
export const ResponseType = { PONG: 1, CHANNEL_MESSAGE: 4, DEFERRED_CHANNEL_MESSAGE: 5 } as const;
export const EPHEMERAL = 1 << 6;

function hexToBytes(hex: string): Uint8Array {
  const clean = hex.trim();
  if (!/^[0-9a-fA-F]*$/.test(clean) || clean.length % 2) throw new Error('hex が不正です');
  const out = new Uint8Array(clean.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(clean.slice(i * 2, i * 2 + 2), 16);
  return out;
}

/** Discord からのリクエストか（Ed25519 署名）を確かめる。偽のリクエストは必ず弾く */
export async function verifyDiscordRequest(
  publicKeyHex: string,
  signatureHex: string | null,
  timestamp: string | null,
  body: string,
): Promise<boolean> {
  if (!signatureHex || !timestamp) return false;
  let sig: Uint8Array;
  let pub: Uint8Array;
  try {
    sig = hexToBytes(signatureHex);
    pub = hexToBytes(publicKeyHex);
  } catch {
    return false;
  }
  const data = new TextEncoder().encode(timestamp + body);
  // Workers は 'Ed25519'（標準名）と 'NODE-ED25519'（旧名）のどちらかに対応している
  for (const alg of [{ name: 'Ed25519' }, { name: 'NODE-ED25519', namedCurve: 'NODE-ED25519' }] as const) {
    try {
      const key = await crypto.subtle.importKey('raw', pub, alg as any, false, ['verify']);
      return await crypto.subtle.verify(alg as any, key, sig, data);
    } catch {
      // 次の名前で試す
    }
  }
  return false;
}

/** 最初の「考え中…」の返事を、あとから書き換える */
export async function editOriginalResponse(appId: string, token: string, content: string, fetchImpl: typeof fetch = fetch) {
  const res = await fetchImpl(`https://discord.com/api/v10/webhooks/${appId}/${token}/messages/@original`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content: content.slice(0, 1900), allowed_mentions: { parse: [] } }),
  });
  if (!res.ok) console.error('Discord の返信の更新に失敗', res.status, await res.text());
}

export async function postWebhook(webhookUrl: string, title: string, description: string, color = 3447003, fetchImpl: typeof fetch = fetch) {
  const res = await fetchImpl(webhookUrl, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ embeds: [{ title, description: description.slice(0, 4000), color }], allowed_mentions: { parse: [] } }),
  });
  if (!res.ok) console.error('Discord Webhook への投稿に失敗', res.status, await res.text());
}

// ---------- interaction の中身を読む ----------
export interface CommandOption {
  name: string;
  type: number;
  value?: string | number | boolean;
  options?: CommandOption[];
}

export interface Interaction {
  type: number;
  id: string;
  token: string;
  application_id: string;
  guild_id?: string;
  channel_id?: string;
  channel?: { id: string; parent_id?: string | null; name?: string };
  member?: { roles: string[]; user: { id: string; username: string; global_name?: string | null } };
  data?: { name: string; options?: CommandOption[] };
}

export function getOption(options: CommandOption[] | undefined, name: string): CommandOption | undefined {
  return options?.find((o) => o.name === name);
}

export function csv(v: string | undefined): string[] {
  return (v ?? '').split(',').map((s) => s.trim()).filter(Boolean);
}
