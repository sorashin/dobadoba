import { useState } from 'react';
import { MAX_INQUIRY_DETAILS, validateInquiryInput } from '@/lib/inquiryInput';

interface Props {
  /** ログイン中なら氏名・会社名・メールの初期値に使う。 */
  defaults?: { name: string; company: string; email: string } | null;
  /** ほかのページの途中に埋め込むとき（送信後にページ先頭へ戻さず、その場に完了を出す）。 */
  inline?: boolean;
}

const inputClass =
  'w-full box-border h-[52px] rounded-btn border border-border-strong bg-surface px-3.5 text-[16px] text-ink outline-none transition-colors focus:border-ink focus:shadow-[inset_0_0_0_1px_#222222]';
const labelClass = 'mb-1.5 block text-[13px] font-semibold';
const reqMark = <span className="ml-0.5 text-[12px] text-danger">*</span>;

/** サイトに載っていない材を運営に相談するフォーム。ログインなしで送れる。 */
export function WantedForm({ defaults, inline = false }: Props) {
  const [species, setSpecies] = useState('');
  const [dimensions, setDimensions] = useState('');
  const [quantity, setQuantity] = useState('');
  const [timing, setTiming] = useState('');
  const [details, setDetails] = useState('');
  const [name, setName] = useState(defaults?.name ?? '');
  const [company, setCompany] = useState(defaults?.company ?? '');
  const [email, setEmail] = useState(defaults?.email ?? '');
  // ボット対策の隠し項目。人には見えないので、入力があればボットとして扱う。
  const [website, setWebsite] = useState('');

  const [error, setError] = useState('');
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (sending) return;
    const payload = { species, dimensions, quantity, timing, details, name, company, email };
    const check = validateInquiryInput(payload);
    if (!check.input) {
      setError(check.error ?? '入力内容を確認してください。');
      return;
    }

    setSending(true);
    setError('');
    try {
      const res = await fetch('/api/material-inquiry', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...payload, website }),
      });
      const j = (await res.json().catch(() => null)) as { ok?: boolean; message?: string } | null;
      if (!res.ok || !j?.ok) throw new Error(j?.message || '送信に失敗しました。');
      setSent(true);
      if (!inline) window.scrollTo({ top: 0 });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : '送信に失敗しました。時間をおいて再度お試しください。'
      );
    } finally {
      setSending(false);
    }
  }

  if (sent) {
    return (
      <div
        role="status"
        className={`rounded-card border border-hairline bg-surface p-6 text-center ${inline ? '' : 'mt-6'}`}
      >
        <p className="m-0 text-[18px] font-semibold">問い合わせを送信しました</p>
        <p className="mt-2 text-[14px] leading-relaxed text-ink-sub">
          運営が内容を確認のうえ、入力いただいたメールアドレスへご連絡します。
        </p>
        <a
          href={inline ? '#databank' : '/'}
          className="mt-5 flex h-[50px] items-center justify-center rounded-btn border border-ink bg-surface text-[16px] font-semibold text-ink no-underline transition-colors hover:bg-surface-muted"
        >
          {inline ? '材木データバンクを見る' : '在庫一覧へ戻る'}
        </a>
      </div>
    );
  }

  return (
    <form onSubmit={submit} noValidate className={`flex flex-col gap-5 ${inline ? '' : 'mt-6'}`}>
      <h2 className="m-0 text-[16px] font-semibold">探している材</h2>
      <div>
        <label className={labelClass} htmlFor="wanted-species">樹種</label>
        <input
          id="wanted-species"
          type="text"
          value={species}
          onChange={(e) => setSpecies(e.target.value)}
          placeholder="例：クリ、エンジュ"
          className={inputClass}
        />
        <p className="mt-1 text-[12px] text-ink-faint">
          決まっていなければ空欄のまま、下の「用途・詳細」に作りたいものをお書きください。
        </p>
      </div>
      <div>
        <label className={labelClass} htmlFor="wanted-dimensions">寸法（任意）</label>
        <input
          id="wanted-dimensions"
          type="text"
          value={dimensions}
          onChange={(e) => setDimensions(e.target.value)}
          placeholder="例：長さ2,000 × 幅300以上 × 厚み40 前後"
          className={inputClass}
        />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className={labelClass} htmlFor="wanted-quantity">数量（任意）</label>
          <input
            id="wanted-quantity"
            type="text"
            value={quantity}
            onChange={(e) => setQuantity(e.target.value)}
            placeholder="例：10枚"
            className={inputClass}
          />
        </div>
        <div>
          <label className={labelClass} htmlFor="wanted-timing">希望時期（任意）</label>
          <input
            id="wanted-timing"
            type="text"
            value={timing}
            onChange={(e) => setTiming(e.target.value)}
            placeholder="例：来年3月まで"
            className={inputClass}
          />
        </div>
      </div>
      <div>
        <label className={labelClass} htmlFor="wanted-details">用途・詳細（任意）</label>
        <textarea
          id="wanted-details"
          value={details}
          maxLength={MAX_INQUIRY_DETAILS}
          onChange={(e) => setDetails(e.target.value)}
          rows={4}
          placeholder="どのような案件・製作に使いたいか、節や耳の有無など"
          className="w-full box-border resize-y rounded-btn border border-border-strong bg-surface px-3.5 py-3 text-[15px] text-ink outline-none transition-colors focus:border-ink focus:shadow-[inset_0_0_0_1px_#222222]"
        />
      </div>

      <h2 className="m-0 mt-2 text-[16px] font-semibold">ご連絡先</h2>
      <div>
        <label className={labelClass} htmlFor="wanted-name">お名前{reqMark}</label>
        <input
          id="wanted-name"
          type="text"
          autoComplete="name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="山田 太郎"
          className={inputClass}
        />
      </div>
      <div>
        <label className={labelClass} htmlFor="wanted-company">会社名（任意）</label>
        <input
          id="wanted-company"
          type="text"
          autoComplete="organization"
          value={company}
          onChange={(e) => setCompany(e.target.value)}
          placeholder="株式会社〇〇"
          className={inputClass}
        />
      </div>
      <div>
        <label className={labelClass} htmlFor="wanted-email">メールアドレス{reqMark}</label>
        <input
          id="wanted-email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="you@example.com"
          className={inputClass}
        />
      </div>

      {/* ボット対策の隠し項目（画面外に置き、支援技術・タブ移動からも外す） */}
      <div aria-hidden="true" style={{ position: 'absolute', left: '-9999px', height: 0, overflow: 'hidden' }}>
        <label>
          Webサイト
          <input
            type="text"
            tabIndex={-1}
            autoComplete="off"
            value={website}
            onChange={(e) => setWebsite(e.target.value)}
          />
        </label>
      </div>

      {error && <p className="m-0 text-[13px] font-medium text-danger">{error}</p>}

      <button
        type="submit"
        disabled={sending}
        className="h-[52px] w-full rounded-btn bg-primary text-[16px] font-bold text-ink transition-colors hover:bg-primary-active disabled:opacity-60"
      >
        {sending ? '送信中…' : '問い合わせを送信'}
      </button>
    </form>
  );
}
