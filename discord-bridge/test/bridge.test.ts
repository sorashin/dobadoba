// 中継 Worker のテスト（Node で実行。fetch はモック）
//   npx tsx --test test/
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { generateKeyPairSync, verify as nodeVerify, sign as nodeSign } from 'node:crypto';

import worker, { buildIssue, type Env } from '../src/index';
import { createAppJwt, pemToPkcs8Der } from '../src/github';
import { verifyDiscordRequest } from '../src/discord';
import { fetchCostUsd, computeStatus, formatStatus } from '../src/credit';

// ---------- 鍵の用意 ----------
const rsa = generateKeyPairSync('rsa', { modulusLength: 2048 });
const rsaPkcs1Pem = rsa.privateKey.export({ type: 'pkcs1', format: 'pem' }).toString();
const rsaPkcs8Pem = rsa.privateKey.export({ type: 'pkcs8', format: 'pem' }).toString();

const ed = generateKeyPairSync('ed25519');
const edPubHex = (ed.publicKey.export({ format: 'der', type: 'spki' }) as Buffer).subarray(-32).toString('hex');
function discordSign(timestamp: string, body: string): string {
  return nodeSign(null, Buffer.from(timestamp + body), ed.privateKey).toString('hex');
}

// ---------- GitHub App の JWT ----------
for (const [label, pem] of [['PKCS#1', rsaPkcs1Pem], ['PKCS#8', rsaPkcs8Pem], ['改行が \\n の文字列', rsaPkcs1Pem.replace(/\n/g, '\\n')]] as const) {
  test(`JWT を ${label} の鍵で署名でき、公開鍵で検証できる`, async () => {
    const now = 1_800_000_000;
    const jwt = await createAppJwt('123456', pem, now);
    const [h, p, s] = jwt.split('.');
    const payload = JSON.parse(Buffer.from(p, 'base64url').toString());
    assert.deepEqual(payload, { iat: now - 60, exp: now + 540, iss: '123456' });
    assert.equal(JSON.parse(Buffer.from(h, 'base64url').toString()).alg, 'RS256');
    const ok = nodeVerify('sha256', Buffer.from(`${h}.${p}`), rsa.publicKey, Buffer.from(s, 'base64url'));
    assert.ok(ok);
  });
}

test('PEM 以外は分かりやすく失敗する', () => {
  assert.throws(() => pemToPkcs8Der('not a pem'), /PEM 形式ではありません/);
});

// ---------- Discord の署名 ----------
test('正しい署名は通し、改ざんは弾く', async () => {
  const ts = '1700000000';
  const body = '{"type":1}';
  const sig = discordSign(ts, body);
  assert.equal(await verifyDiscordRequest(edPubHex, sig, ts, body), true);
  assert.equal(await verifyDiscordRequest(edPubHex, sig, ts, body + ' '), false);
  assert.equal(await verifyDiscordRequest(edPubHex, sig, '1700000001', body), false);
  assert.equal(await verifyDiscordRequest(edPubHex, null, ts, body), false);
  assert.equal(await verifyDiscordRequest(edPubHex, 'zz', ts, body), false);
});

// ---------- Worker 全体 ----------
function memoryKv(): KVNamespace {
  const m = new Map<string, string>();
  return {
    get: async (k: string) => m.get(k) ?? null,
    put: async (k: string, v: string) => void m.set(k, v),
  } as unknown as KVNamespace;
}

function makeEnv(over: Partial<Env> = {}): Env {
  return {
    CREDIT_KV: memoryKv(),
    GITHUB_OWNER: 'sorashin',
    GITHUB_REPO: 'dobadoba',
    ISSUE_LABEL: 'claude',
    ALLOWED_GUILD_ID: 'g1',
    ALLOWED_CHANNEL_IDS: 'c1,c2',
    ALLOWED_ROLE_IDS: 'r-team',
    CREDIT_ADMIN_ROLE_IDS: 'r-admin',
    CREDIT_WARN_USD: '10',
    DISCORD_PUBLIC_KEY: edPubHex,
    DISCORD_APP_ID: 'app1',
    DISCORD_WEBHOOK_URL: 'https://discord.example/webhook',
    GITHUB_APP_ID: '999',
    GITHUB_INSTALLATION_ID: '42',
    GITHUB_APP_PRIVATE_KEY: rsaPkcs1Pem,
    ANTHROPIC_ADMIN_KEY: 'sk-ant-admin01-test',
    ...over,
  };
}

interface Call { url: string; method: string; body: any; headers: Record<string, string> }
function mockFetch(handler: (c: Call) => { status?: number; json?: unknown }) {
  const calls: Call[] = [];
  globalThis.fetch = (async (input: any, init: any = {}) => {
    const c: Call = {
      url: String(input),
      method: init.method ?? 'GET',
      body: init.body ? JSON.parse(init.body) : undefined,
      headers: Object.fromEntries(Object.entries(init.headers ?? {}).map(([k, v]) => [k.toLowerCase(), String(v)])),
    };
    calls.push(c);
    const r = handler(c);
    return new Response(r.json === undefined ? '' : JSON.stringify(r.json), { status: r.status ?? 200 });
  }) as typeof fetch;
  return calls;
}

function ctx() {
  const promises: Promise<unknown>[] = [];
  return { c: { waitUntil: (p: Promise<unknown>) => promises.push(p), passThroughOnException() {} } as unknown as ExecutionContext, done: () => Promise.all(promises) };
}

function interaction(over: Record<string, unknown> = {}) {
  return {
    type: 2,
    id: 'i1',
    token: 'tok',
    application_id: 'app1',
    guild_id: 'g1',
    channel_id: 'c1',
    member: { roles: ['r-team'], user: { id: '555', username: 'shintaro', global_name: '慎太郎' } },
    data: { name: 'doba', options: [{ name: '依頼', type: 3, value: 'トップのキャッチコピーを「木を一本ずつ」に変えて\n詳しくは…' }] },
    ...over,
  };
}

async function send(env: Env, payload: unknown, c: ExecutionContext) {
  const body = JSON.stringify(payload);
  const ts = String(Math.floor(Date.now() / 1000));
  const req = new Request('https://bridge.example/', {
    method: 'POST',
    headers: { 'X-Signature-Ed25519': discordSign(ts, body), 'X-Signature-Timestamp': ts },
    body,
  });
  const res = await worker.fetch(req, env, c);
  return { status: res.status, json: res.status === 200 ? await res.json() as any : null };
}

test('PING に PONG を返す', async () => {
  const { c } = ctx();
  const r = await send(makeEnv(), { type: 1 }, c);
  assert.deepEqual(r.json, { type: 1 });
});

test('署名のないリクエストは 401', async () => {
  const { c } = ctx();
  const res = await worker.fetch(new Request('https://bridge.example/', { method: 'POST', body: '{"type":1}' }), makeEnv(), c);
  assert.equal(res.status, 401);
});

test('/doba で Issue を作り、ラベルを付け、Discord の返事を書き換える', async () => {
  const calls = mockFetch((call) => {
    if (call.url.endsWith('/app/installations/42/access_tokens')) return { json: { token: 'inst-token' } };
    if (call.url.endsWith('/repos/sorashin/dobadoba/issues')) return { json: { number: 12, html_url: 'https://github.com/sorashin/dobadoba/issues/12' } };
    if (call.url.endsWith('/issues/12/labels')) return { json: [] };
    if (call.url.includes('discord.com/api/v10/webhooks/app1/tok/messages/@original')) return { json: {} };
    return { status: 404, json: { message: 'unexpected ' + call.url } };
  });
  const { c, done } = ctx();
  const r = await send(makeEnv(), interaction(), c);
  assert.equal(r.json.type, 5); // 考え中
  await done();

  const tokenCall = calls.find((x) => x.url.includes('access_tokens'))!;
  assert.match(tokenCall.headers.authorization, /^Bearer ey/);
  assert.deepEqual(tokenCall.body, { repositories: ['dobadoba'], permissions: { issues: 'write' } });

  const issueCall = calls.find((x) => x.url.endsWith('/issues'))!;
  assert.equal(issueCall.headers.authorization, 'Bearer inst-token');
  assert.equal(issueCall.body.title, 'トップのキャッチコピーを「木を一本ずつ」に変えて');
  assert.match(issueCall.body.body, /<!-- discord-user:555 -->/);
  assert.match(issueCall.body.body, /Discord から依頼: 慎太郎/);
  assert.equal(issueCall.body.labels, undefined); // ラベルは別の呼び出しで付ける

  const labelCall = calls.find((x) => x.url.endsWith('/issues/12/labels'))!;
  assert.deepEqual(labelCall.body, { labels: ['claude'] });

  const edit = calls.find((x) => x.url.includes('@original'))!;
  assert.equal(edit.method, 'PATCH');
  assert.match(edit.body.content, /Issue #12/);
});

test('GitHub が失敗したら、その旨を Discord に返す', async () => {
  const calls = mockFetch((call) => {
    if (call.url.includes('access_tokens')) return { status: 401, json: { message: 'Bad credentials' } };
    return { json: {} };
  });
  const { c, done } = ctx();
  await send(makeEnv(), interaction(), c);
  await done();
  const edit = calls.find((x) => x.url.includes('@original'))!;
  assert.match(edit.body.content, /Issue を作れませんでした/);
});

test('許可していないチャンネル・サーバー・ロールは断る（GitHub は呼ばない）', async () => {
  const calls = mockFetch(() => ({ json: {} }));
  for (const over of [{ channel_id: 'other' }, { guild_id: 'other' }, { member: { roles: ['r-guest'], user: { id: '1', username: 'x' } } }]) {
    const { c, done } = ctx();
    const r = await send(makeEnv(), interaction(over), c);
    await done();
    assert.equal(r.json.type, 4);
    assert.equal(r.json.data.flags, 64); // 本人にだけ見える
  }
  assert.equal(calls.length, 0);
});

test('スレッドの中からは、親チャンネルが許可されていれば使える', async () => {
  mockFetch((call) => {
    if (call.url.includes('access_tokens')) return { json: { token: 't' } };
    if (call.url.endsWith('/issues')) return { json: { number: 1, html_url: 'u' } };
    return { json: {} };
  });
  const { c, done } = ctx();
  const r = await send(makeEnv(), interaction({ channel_id: 'thread9', channel: { id: 'thread9', parent_id: 'c2' } }), c);
  await done();
  assert.equal(r.json.type, 5);
});

test('タイトルは60文字で切る', () => {
  const { title } = buildIssue('あ'.repeat(80), interaction() as any);
  assert.equal(title, 'あ'.repeat(60) + '…');
});

// ---------- クレジット ----------
test('cost_report をページをまたいで合計する（セント → ドル）', async () => {
  let page = 0;
  const calls = mockFetch((call) => {
    page++;
    if (page === 1) return { json: { data: [{ results: [{ amount: '1234.5', currency: 'USD' }, { amount: '100', currency: 'USD' }] }], has_more: true, next_page: 'p2' } };
    return { json: { data: [{ results: [{ amount: '65.5', currency: 'USD' }] }], has_more: false, next_page: null } };
  });
  const usd = await fetchCostUsd('k', new Date('2026-12-10T15:30:00Z'));
  assert.equal(usd, 14);
  assert.match(calls[0].url, /starting_at=2026-12-10T00%3A00%3A00.000Z/);
  assert.match(calls[0].url, /bucket_width=1d/);
  assert.equal(calls[0].headers['x-api-key'], 'k');
  assert.match(calls[1].url, /page=p2/);
});

test('残量 = 基準 + 購入 − 利用。下回ったら警告', () => {
  const s = computeStatus({ baselineUsd: 20, baselineAt: '2026-12-01T00:00:00Z', purchases: [{ usd: 5, at: '2026-12-05T00:00:00Z' }] }, 17.5);
  assert.equal(s.remainingUsd, 7.5);
  assert.match(formatStatus(s, 10), /\$7\.50/);
  assert.match(formatStatus(s, 10), /⚠️/);
  assert.doesNotMatch(formatStatus(s, 5), /⚠️/);
});

test('/doba-credit: set と add は管理者だけ。show は残量を返す', async () => {
  const env = makeEnv();
  const credit = (name: string, roles: string[], amount?: number) =>
    interaction({
      member: { roles, user: { id: '1', username: 'x' } },
      data: { name: 'doba-credit', options: [{ name, type: 1, options: amount === undefined ? [] : [{ name: '金額', type: 10, value: amount }] }] },
    });

  let { c } = ctx();
  let r = await send(env, credit('set', ['r-team'], 30), c);
  assert.match(r.json.data.content, /管理者のロールだけ/);

  ({ c } = ctx());
  r = await send(env, credit('add', ['r-admin'], 10), c);
  assert.match(r.json.data.content, /先に「\/doba-credit set」/);

  ({ c } = ctx());
  r = await send(env, credit('set', ['r-admin'], 30), c);
  assert.match(r.json.data.content, /\$30\.00 で登録/);

  ({ c } = ctx());
  r = await send(env, credit('add', ['r-admin'], 10), c);
  assert.match(r.json.data.content, /\$10\.00 の購入を記録/);

  const calls = mockFetch((call) => {
    if (call.url.includes('cost_report')) return { json: { data: [{ results: [{ amount: '250', currency: 'USD' }] }], has_more: false } };
    return { json: {} };
  });
  const t = ctx();
  r = await send(env, credit('show', ['r-team']), t.c);
  assert.equal(r.json.type, 5);
  assert.equal(r.json.data.flags, 64);
  await t.done();
  const edit = calls.find((x) => x.url.includes('@original'))!;
  assert.match(edit.body.content, /\$37\.50/); // 30 + 10 − 2.5
});

test('毎朝の cron は残量を Webhook に投稿する', async () => {
  const env = makeEnv();
  const t0 = ctx();
  await send(env, interaction({ member: { roles: ['r-admin'], user: { id: '1', username: 'x' } }, data: { name: 'doba-credit', options: [{ name: 'set', type: 1, options: [{ name: '金額', type: 10, value: 8 }] }] } }), t0.c);
  const calls = mockFetch((call) => {
    if (call.url.includes('cost_report')) return { json: { data: [], has_more: false } };
    return { json: {} };
  });
  const t = ctx();
  await worker.scheduled({} as ScheduledEvent, env, t.c);
  await t.done();
  const post = calls.find((x) => x.url === 'https://discord.example/webhook')!;
  assert.match(post.body.embeds[0].description, /\$8\.00/);
  assert.equal(post.body.embeds[0].color, 15844367); // $10 を下回っているので黄色
});
