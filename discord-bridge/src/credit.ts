// Claude API の前払いクレジットの残量（概算）。
//
// 残高そのものを返す API は無いので、
//   残量 = 基準残高（Console の Billing 画面で見た額） + その後の購入額 − その後のコスト
// で計算する。コストは Admin API の cost_report（日単位）から取る。
// 日単位で集計されるため、基準日の当日分のコストは丸ごと引かれる（= 少なめに出る）。

export interface CreditLedger {
  baselineUsd: number;   // 基準にした残高（USD）
  baselineAt: string;    // その時刻（ISO 8601）
  purchases: { usd: number; at: string }[]; // 基準後の購入
}

export interface CreditStatus {
  remainingUsd: number;
  spentUsd: number;
  purchasedUsd: number;
  baselineAt: string;
}

const LEDGER_KEY = 'credit-ledger';

export async function loadLedger(kv: KVNamespace): Promise<CreditLedger | null> {
  const raw = await kv.get(LEDGER_KEY);
  return raw ? (JSON.parse(raw) as CreditLedger) : null;
}

export async function setBaseline(kv: KVNamespace, usd: number, now = new Date()): Promise<CreditLedger> {
  const ledger: CreditLedger = { baselineUsd: usd, baselineAt: now.toISOString(), purchases: [] };
  await kv.put(LEDGER_KEY, JSON.stringify(ledger));
  return ledger;
}

export async function addPurchase(kv: KVNamespace, usd: number, now = new Date()): Promise<CreditLedger> {
  const ledger = await loadLedger(kv);
  if (!ledger) throw new Error('先に「/doba-credit set」で現在の残高を登録してください');
  ledger.purchases.push({ usd, at: now.toISOString() });
  await kv.put(LEDGER_KEY, JSON.stringify(ledger));
  return ledger;
}

/** cost_report の合計（USD）。金額は「セント単位の10進文字列」で返ってくる */
export async function fetchCostUsd(adminKey: string, since: Date, fetchImpl: typeof fetch = fetch): Promise<number> {
  // 日単位のバケットなので、開始は UTC のその日の 0 時にそろえる
  const start = new Date(Date.UTC(since.getUTCFullYear(), since.getUTCMonth(), since.getUTCDate()));
  let page: string | undefined;
  let cents = 0;
  for (let i = 0; i < 50; i++) {
    const params = new URLSearchParams({ starting_at: start.toISOString(), bucket_width: '1d', limit: '31' });
    if (page) params.set('page', page);
    const res = await fetchImpl(`https://api.anthropic.com/v1/organizations/cost_report?${params}`, {
      headers: { 'x-api-key': adminKey, 'anthropic-version': '2023-06-01' },
    });
    if (!res.ok) throw new Error(`cost_report ${res.status}: ${(await res.text()).slice(0, 300)}`);
    const json: any = await res.json();
    for (const bucket of json.data ?? []) {
      for (const r of bucket.results ?? []) {
        if (r.currency && r.currency !== 'USD') continue;
        const v = Number.parseFloat(r.amount);
        if (Number.isFinite(v)) cents += v;
      }
    }
    if (!json.has_more || !json.next_page) break;
    page = json.next_page;
  }
  return cents / 100;
}

export function computeStatus(ledger: CreditLedger, spentUsd: number): CreditStatus {
  const purchasedUsd = ledger.purchases.reduce((a, p) => a + p.usd, 0);
  return {
    remainingUsd: ledger.baselineUsd + purchasedUsd - spentUsd,
    spentUsd,
    purchasedUsd,
    baselineAt: ledger.baselineAt,
  };
}

export function formatStatus(s: CreditStatus, warnUsd: number): string {
  const jst = new Date(s.baselineAt).toLocaleString('ja-JP', { timeZone: 'Asia/Tokyo' });
  const lines = [
    `残り（概算）: **$${s.remainingUsd.toFixed(2)}**`,
    `基準（${jst}）以降の利用: $${s.spentUsd.toFixed(2)}　｜　購入: $${s.purchasedUsd.toFixed(2)}`,
  ];
  if (s.remainingUsd <= warnUsd) {
    lines.push(`⚠️ $${warnUsd} を下回りました。Console の Billing でクレジットを買い足して、「/doba-credit add」で記録してください。`);
  }
  lines.push('正確な残高は Claude Console の Billing 画面で確認してください。');
  return lines.join('\n');
}
