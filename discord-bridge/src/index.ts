// ============================================================
// ドバドバ Discord 中継（Cloudflare Worker）
//
//   /doba 依頼:<内容>        → GitHub に Issue（ラベル claude）を作る → Claude Code Action が動く
//   /doba-credit show        → Claude API のクレジット残量（概算）を表示
//   /doba-credit set 残高    → Console の Billing で見た現在の残高を基準として登録
//   /doba-credit add 金額    → クレジットを買い足したら記録
//   毎朝 8:00（JST）         → 残量を Discord に投稿
//
// 受け付けるのは、決めたサーバー・チャンネル・ロールからの依頼だけ。
// ============================================================
import {
  verifyDiscordRequest,
  editOriginalResponse,
  postWebhook,
  getOption,
  csv,
  InteractionType,
  ResponseType,
  EPHEMERAL,
  type Interaction,
} from './discord';
import { createIssueWithLabel, type GitHubConfig } from './github';
import { loadLedger, setBaseline, addPurchase, fetchCostUsd, computeStatus, formatStatus } from './credit';

export interface Env {
  CREDIT_KV: KVNamespace;
  // vars（wrangler.toml）
  GITHUB_OWNER: string;
  GITHUB_REPO: string;
  ISSUE_LABEL: string;
  ALLOWED_GUILD_ID: string;
  ALLOWED_CHANNEL_IDS: string;   // カンマ区切り
  ALLOWED_ROLE_IDS: string;      // カンマ区切り。依頼できるロール
  CREDIT_ADMIN_ROLE_IDS: string; // カンマ区切り。残高の登録・購入の記録ができるロール
  CREDIT_WARN_USD: string;
  // secrets（wrangler secret put）
  DISCORD_PUBLIC_KEY: string;
  DISCORD_APP_ID: string;
  DISCORD_WEBHOOK_URL: string;
  GITHUB_APP_ID: string;
  GITHUB_INSTALLATION_ID: string;
  GITHUB_APP_PRIVATE_KEY: string;
  ANTHROPIC_ADMIN_KEY: string;
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

const reply = (content: string, ephemeral = true) =>
  json({ type: ResponseType.CHANNEL_MESSAGE, data: { content, flags: ephemeral ? EPHEMERAL : 0, allowed_mentions: { parse: [] } } });

function githubConfig(env: Env): GitHubConfig {
  return {
    appId: env.GITHUB_APP_ID,
    installationId: env.GITHUB_INSTALLATION_ID,
    privateKeyPem: env.GITHUB_APP_PRIVATE_KEY,
    owner: env.GITHUB_OWNER,
    repo: env.GITHUB_REPO,
  };
}

/** 依頼の文面から Issue のタイトルと本文を作る */
export function buildIssue(request: string, i: Interaction): { title: string; body: string } {
  const firstLine = request.split('\n')[0].trim();
  const title = firstLine.length > 60 ? `${firstLine.slice(0, 60)}…` : firstLine || 'Discord からの依頼';
  const user = i.member?.user;
  const who = user?.global_name || user?.username || '不明';
  const body = [
    request.trim(),
    '',
    '---',
    `Discord から依頼: ${who}`,
    `<!-- discord-user:${user?.id ?? ''} -->`,
  ].join('\n');
  return { title, body };
}

export function isAllowedPlace(i: Interaction, env: Env): boolean {
  if (!i.guild_id || i.guild_id !== env.ALLOWED_GUILD_ID) return false;
  const channels = csv(env.ALLOWED_CHANNEL_IDS);
  if (channels.length === 0) return false;
  // スレッドの中から使ったときは、親チャンネルで判定する
  const ids = [i.channel_id, i.channel?.id, i.channel?.parent_id].filter(Boolean) as string[];
  return ids.some((id) => channels.includes(id));
}

export function hasRole(i: Interaction, roleIdsCsv: string): boolean {
  const allowed = csv(roleIdsCsv);
  return allowed.length > 0 && (i.member?.roles ?? []).some((r) => allowed.includes(r));
}

async function creditStatusText(env: Env): Promise<string> {
  const ledger = await loadLedger(env.CREDIT_KV);
  if (!ledger) return 'まだ残高が登録されていません。Console の Billing で残高を見て「/doba-credit set」で登録してください。';
  const spent = await fetchCostUsd(env.ANTHROPIC_ADMIN_KEY, new Date(ledger.baselineAt));
  return formatStatus(computeStatus(ledger, spent), Number(env.CREDIT_WARN_USD || '10'));
}

async function handleDoba(i: Interaction, env: Env, ctx: ExecutionContext): Promise<Response> {
  if (!hasRole(i, env.ALLOWED_ROLE_IDS)) return reply('この依頼を出せるロールがありません。管理者に確認してください。');
  const request = String(getOption(i.data?.options, '依頼')?.value ?? '').trim();
  if (!request) return reply('依頼の内容を書いてください。');

  const { title, body } = buildIssue(request, i);
  ctx.waitUntil(
    (async () => {
      try {
        const issue = await createIssueWithLabel(githubConfig(env), title, body, env.ISSUE_LABEL || 'claude');
        await editOriginalResponse(
          env.DISCORD_APP_ID,
          i.token,
          `📝 受け付けました → Issue #${issue.number} ${issue.url}\n本番と同期した staging を用意してから Claude が作業します。終わったらこのチャンネルに知らせます。\n※ Issue は公開されています。個人情報やお客さんの名前は書かないでください。`,
        );
      } catch (e) {
        console.error(e);
        await editOriginalResponse(env.DISCORD_APP_ID, i.token, `⚠️ Issue を作れませんでした: ${(e as Error).message}`);
      }
    })(),
  );
  // Discord は3秒以内の返事を求めるので、先に「考え中」を返して後で書き換える
  return json({ type: ResponseType.DEFERRED_CHANNEL_MESSAGE });
}

async function handleCredit(i: Interaction, env: Env, ctx: ExecutionContext): Promise<Response> {
  const sub = i.data?.options?.[0];
  if (!sub) return reply('サブコマンドを選んでください。');

  if (sub.name === 'show') {
    if (!hasRole(i, env.ALLOWED_ROLE_IDS) && !hasRole(i, env.CREDIT_ADMIN_ROLE_IDS)) return reply('このコマンドを使えるロールがありません。');
    ctx.waitUntil(
      creditStatusText(env)
        .catch((e) => `⚠️ 残量を取得できませんでした: ${(e as Error).message}`)
        .then((text) => editOriginalResponse(env.DISCORD_APP_ID, i.token, text)),
    );
    return json({ type: ResponseType.DEFERRED_CHANNEL_MESSAGE, data: { flags: EPHEMERAL } });
  }

  if (!hasRole(i, env.CREDIT_ADMIN_ROLE_IDS)) return reply('残高の登録・購入の記録は、管理者のロールだけができます。');
  const usd = Number(getOption(sub.options, '金額')?.value);
  if (!Number.isFinite(usd) || usd < 0 || usd > 100000) return reply('金額（USD）を正しく入れてください。');

  if (sub.name === 'set') {
    await setBaseline(env.CREDIT_KV, usd);
    return reply(`基準の残高を $${usd.toFixed(2)} で登録しました。これ以降の利用額を差し引いて残量を出します。`);
  }
  if (sub.name === 'add') {
    try {
      await addPurchase(env.CREDIT_KV, usd);
    } catch (e) {
      return reply((e as Error).message);
    }
    return reply(`$${usd.toFixed(2)} の購入を記録しました。`);
  }
  return reply('知らないサブコマンドです。');
}

export default {
  async fetch(request: Request, env: Env, ctx: ExecutionContext): Promise<Response> {
    if (request.method !== 'POST') return new Response('dobadoba discord bridge', { status: 200 });

    const body = await request.text();
    const ok = await verifyDiscordRequest(
      env.DISCORD_PUBLIC_KEY,
      request.headers.get('X-Signature-Ed25519'),
      request.headers.get('X-Signature-Timestamp'),
      body,
    );
    if (!ok) return new Response('invalid request signature', { status: 401 });

    const i = JSON.parse(body) as Interaction;
    if (i.type === InteractionType.PING) return json({ type: ResponseType.PONG });
    if (i.type !== InteractionType.APPLICATION_COMMAND) return reply('対応していない操作です。');

    if (!isAllowedPlace(i, env)) return reply('このチャンネルでは使えません。');

    switch (i.data?.name) {
      case 'doba':
        return handleDoba(i, env, ctx);
      case 'doba-credit':
        return handleCredit(i, env, ctx);
      default:
        return reply('知らないコマンドです。');
    }
  },

  // 毎朝の残量レポート（wrangler.toml の crons）
  async scheduled(_event: ScheduledEvent, env: Env, ctx: ExecutionContext): Promise<void> {
    ctx.waitUntil(
      (async () => {
        try {
          const text = await creditStatusText(env);
          const warn = text.includes('⚠️');
          await postWebhook(env.DISCORD_WEBHOOK_URL, '💳 Claude API クレジット残量', text, warn ? 15844367 : 3447003);
        } catch (e) {
          await postWebhook(env.DISCORD_WEBHOOK_URL, '💳 クレジット残量を取得できませんでした', (e as Error).message, 15158332);
        }
      })(),
    );
  },
};
